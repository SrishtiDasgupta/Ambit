#!/bin/sh
set -eu

umask 077

if [ "$#" -lt 3 ]; then
    echo "usage: prepare_distributed_launch_pki_v01.sh OUTPUT COORDINATOR NODE..." >&2
    exit 2
fi

output=$1
coordinator=$2
shift 2
openssl_command=${AMBIT_OPENSSL:-openssl}
validity_days=${AMBIT_PKI_VALIDITY_DAYS:-7}

case "$output" in
    /*) ;;
    *) echo "OUTPUT must be absolute" >&2; exit 2 ;;
esac
case "$output" in
    *[!A-Za-z0-9_./:-]*|*/../*|*/..|*//*|/)
        echo "OUTPUT is not a safe canonical path" >&2
        exit 2
        ;;
esac
case "$coordinator" in
    ""|*[!A-Za-z0-9._-]*)
        echo "COORDINATOR is invalid" >&2
        exit 2
        ;;
esac
case "$validity_days" in
    ""|*[!0-9]*) echo "AMBIT_PKI_VALIDITY_DAYS is invalid" >&2; exit 2 ;;
esac
if [ "$validity_days" -lt 1 ] || [ "$validity_days" -gt 30 ]; then
    echo "AMBIT_PKI_VALIDITY_DAYS must be between 1 and 30" >&2
    exit 2
fi
if [ -e "$output" ] || [ -L "$output" ]; then
    echo "refusing to replace existing PKI destination: $output" >&2
    exit 1
fi
command -v "$openssl_command" >/dev/null 2>&1 || {
    echo "AMBIT_OPENSSL is unavailable: $openssl_command" >&2
    exit 1
}

nodes=""
previous=""
for node in "$@"; do
    case "$node" in
        ""|*[!A-Za-z0-9._-]*)
            echo "NODE is invalid: $node" >&2
            exit 2
            ;;
    esac
    if [ "$node" = "$previous" ]; then
        echo "NODE values must be unique and ordered" >&2
        exit 2
    fi
    if [ -n "$previous" ] && expr "$node" \< "$previous" >/dev/null; then
        echo "NODE values must be unique and ordered" >&2
        exit 2
    fi
    nodes="$nodes $node"
    previous=$node
done

parent=$(dirname -- "$output")
mkdir -p "$parent"
temporary=$(mktemp -d "$parent/.ambit-distributed-pki.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
mkdir -m 0700 "$temporary/ca" "$temporary/coordinator" "$temporary/nodes"

ca_configuration="$temporary/ca.cnf"
cat >"$ca_configuration" <<'EOF'
[req]
prompt = no
distinguished_name = identity
x509_extensions = extensions
[identity]
CN = AMBIT distributed launch qualification CA
[extensions]
basicConstraints = critical,CA:TRUE,pathlen:0
keyUsage = critical,keyCertSign,cRLSign
subjectKeyIdentifier = hash
EOF

"$openssl_command" genpkey -algorithm RSA \
    -pkeyopt rsa_keygen_bits:3072 \
    -out "$temporary/ca/ca.key" >/dev/null 2>&1
"$openssl_command" req -x509 -new -sha256 \
    -key "$temporary/ca/ca.key" \
    -days "$validity_days" \
    -config "$ca_configuration" \
    -out "$temporary/ca/ca.crt" >/dev/null 2>&1

server_extensions="$temporary/server.ext"
cat >"$server_extensions" <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:$coordinator
EOF
"$openssl_command" genpkey -algorithm RSA \
    -pkeyopt rsa_keygen_bits:3072 \
    -out "$temporary/coordinator/coordinator.key" >/dev/null 2>&1
"$openssl_command" req -new -sha256 \
    -key "$temporary/coordinator/coordinator.key" \
    -subj "/CN=$coordinator" \
    -out "$temporary/coordinator/coordinator.csr" >/dev/null 2>&1
"$openssl_command" x509 -req -sha256 \
    -in "$temporary/coordinator/coordinator.csr" \
    -CA "$temporary/ca/ca.crt" \
    -CAkey "$temporary/ca/ca.key" \
    -set_serial 1 \
    -days "$validity_days" \
    -extfile "$server_extensions" \
    -out "$temporary/coordinator/coordinator.crt" >/dev/null 2>&1

serial=100
for node in $nodes; do
    node_extensions="$temporary/$node.ext"
    cat >"$node_extensions" <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=clientAuth
subjectAltName=DNS:$node
EOF
    "$openssl_command" genpkey -algorithm RSA \
        -pkeyopt rsa_keygen_bits:3072 \
        -out "$temporary/nodes/$node.key" >/dev/null 2>&1
    "$openssl_command" req -new -sha256 \
        -key "$temporary/nodes/$node.key" \
        -subj "/CN=$node" \
        -out "$temporary/nodes/$node.csr" >/dev/null 2>&1
    "$openssl_command" x509 -req -sha256 \
        -in "$temporary/nodes/$node.csr" \
        -CA "$temporary/ca/ca.crt" \
        -CAkey "$temporary/ca/ca.key" \
        -set_serial "$serial" \
        -days "$validity_days" \
        -extfile "$node_extensions" \
        -out "$temporary/nodes/$node.crt" >/dev/null 2>&1
    serial=$((serial + 1))
done

rm -f "$temporary"/*.ext "$temporary"/*.cnf \
    "$temporary/coordinator/coordinator.csr" "$temporary"/nodes/*.csr

chmod 0400 "$temporary/ca/ca.key" \
    "$temporary/coordinator/coordinator.key" "$temporary"/nodes/*.key
chmod 0444 "$temporary/ca/ca.crt" \
    "$temporary/coordinator/coordinator.crt" "$temporary"/nodes/*.crt

"$openssl_command" verify -CAfile "$temporary/ca/ca.crt" \
    "$temporary/coordinator/coordinator.crt" >/dev/null
for node in $nodes; do
    "$openssl_command" verify -CAfile "$temporary/ca/ca.crt" \
        "$temporary/nodes/$node.crt" >/dev/null
done

digest() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d ' ' -f 1
    else
        shasum -a 256 "$1" | cut -d ' ' -f 1
    fi
}

certificate_der_digest() {
    certificate=$1
    der="$temporary/certificate.der"
    "$openssl_command" x509 -in "$certificate" -outform DER -out "$der"
    result=$(digest "$der")
    rm -f "$der"
    printf '%s\n' "$result"
}

variables="$temporary/pki-variables.yml"
identity_id=$(basename -- "$output")
{
    echo "---"
    echo "ambit_distributed_pki_source_root: '$output'"
    echo "ambit_distributed_pki_coordinator_name: '$coordinator'"
    echo "ambit_distributed_pki_ca_sha256: '$(digest "$temporary/ca/ca.crt")'"
    echo "ambit_distributed_pki_coordinator_certificate_sha256: '$(digest "$temporary/coordinator/coordinator.crt")'"
    echo "ambit_distributed_pki_coordinator_certificate_der_sha256: '$(certificate_der_digest "$temporary/coordinator/coordinator.crt")'"
    echo "ambit_distributed_pki_coordinator_private_key_sha256: '$(digest "$temporary/coordinator/coordinator.key")'"
    echo "ambit_distributed_pki_nodes:"
    for node in $nodes; do
        echo "  $node:"
        echo "    certificate_sha256: '$(digest "$temporary/nodes/$node.crt")'"
        echo "    certificate_der_sha256: '$(certificate_der_digest "$temporary/nodes/$node.crt")'"
        echo "    private_key_sha256: '$(digest "$temporary/nodes/$node.key")'"
    done
    echo "ambit_cluster_identity_id: '$identity_id'"
    echo "ambit_cluster_identity_source_root: '$output'"
    echo "ambit_cluster_identity_ca_sha256: '$(digest "$temporary/ca/ca.crt")'"
    echo "ambit_cluster_identity_coordinator_certificate_sha256: '$(digest "$temporary/coordinator/coordinator.crt")'"
    echo "ambit_cluster_identity_coordinator_certificate_der_sha256: '$(certificate_der_digest "$temporary/coordinator/coordinator.crt")'"
    echo "ambit_cluster_identity_coordinator_private_key_sha256: '$(digest "$temporary/coordinator/coordinator.key")'"
    echo "ambit_cluster_identity_nodes:"
    for node in $nodes; do
        echo "  $node:"
        echo "    certificate_sha256: '$(digest "$temporary/nodes/$node.crt")'"
        echo "    certificate_der_sha256: '$(certificate_der_digest "$temporary/nodes/$node.crt")'"
        echo "    private_key_sha256: '$(digest "$temporary/nodes/$node.key")'"
    done
} >"$variables"
chmod 0400 "$variables"

provenance="$temporary/pki-provenance.txt"
{
    echo "schema=ambit.distributed-launch-pki/v0.2"
    echo "coordinator_name=$coordinator"
    echo "validity_days=$validity_days"
    echo "nodes=$(printf '%s' "$nodes" | sed 's/^ //')"
    echo "openssl_version=$($openssl_command version)"
} >"$provenance"
chmod 0444 "$provenance"

manifest="$temporary/SHA256SUMS"
(
    cd "$temporary"
    find ca coordinator nodes -type f -print | LC_ALL=C sort | while read -r path; do
        printf '%s  %s\n' "$(digest "$temporary/$path")" "$path"
    done
    printf '%s  %s\n' "$(digest "$variables")" "pki-variables.yml"
    printf '%s  %s\n' "$(digest "$provenance")" "pki-provenance.txt"
) >"$manifest"
chmod 0444 "$manifest"

mv "$temporary" "$output"
trap - EXIT HUP INT TERM

echo "prepared=$output"
echo "manifest_sha256=$(digest "$output/SHA256SUMS")"
echo "coordinator=$coordinator"
echo "nodes=$(printf '%s' "$nodes" | sed 's/^ //')"
echo "manifest_sha256=$(digest "$output/SHA256SUMS")"
