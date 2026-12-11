set -eu
host=$1
shift
dest=/nfshome/ambit-preserved-campaign-site-spool-20261211/$host
minimum=2483027968
free() {
    df -P -B1 /var/lib/ambit | awk 'NR==2 {print $4}'
}
umask 077
before=$(free)
printf 'before_bytes=%s target_bytes=%s\n' "$before" "$minimum"
for leaf in "$@"; do
    test "$(free)" -lt "$minimum" || break
    case "$leaf" in
      isc-hermes-login-burst-run-*|isc-campaign-shell-*|isc-f22-cli-qualification-*|pilot-b208-*|scope-ambit-worker-profiles-*|ambit-worker-profiles-isc-*|arm-b208-*) ;;
      obs-replay-worker-profiles-isc-s3r1-r2) test "$host" = white-lion-node7 ;;
      *) exit 64 ;;
    esac
    case "$leaf" in *[!a-zA-Z0-9._-]*|*..*) exit 64 ;; esac
    base=/var/tmp
    if [[ "$leaf" = obs-replay-worker-profiles-isc-s3r1-r2 ]]; then
        base=/var/lib/ambit/observer-sessions
        test -f "$base/$leaf/capture-terminal.json"
    fi
    src=$base/$leaf
    test "$(stat -c %d /var/tmp)" = "$(stat -c %d /var/lib/ambit)"
    test "$(stat -c %d /nfshome)" != "$(stat -c %d /var/tmp)"
    test -d "$src" || continue
    test ! -L "$src"
    test ! -e /run/ambit-slurm-observer/owner.json
    test ! -e /run/ambit-slurm-observer/s
    test -z "$(squeue -h -t RUNNING,CONFIGURING,COMPLETING -o '%i')"
    if lsof -t +D "$src"; then continue; else test "$?" -eq 1; fi
    mkdir -p "$dest"
    archive="$dest/$leaf.tar.gz"
    test ! -e "$archive"
    tar --create --gzip --acls --xattrs --numeric-owner --one-file-system --file="$archive" -C "$base" -- "$leaf"
    tar --compare --gzip --acls --xattrs --numeric-owner --file="$archive" -C "$base"
    sha256sum "$archive" > "$archive.sha256"
    sync -f "$dest"
    sha256sum -c "$archive.sha256"
    if lsof -t +D "$src"; then exit 66; else test "$?" -eq 1; fi
    if findmnt --noheadings --raw -o TARGET | awk -v root="$src" '$0==root || index($0,root"/")==1 {found=1} END{exit !found}'; then
        exit 65
    fi
    rm -r --one-file-system -- "$src"
    cat "$archive.sha256"
done
printf 'after_bytes=%s\n' "$(free)"
test "$(free)" -ge "$minimum"
