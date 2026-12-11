#!/bin/bash
set -euo pipefail

work=$1
[[ $(id -u) == 39200065 && $(pwd -P) == "$work" ]]
test -z "$(squeue --noheader --user="$USER")"

cat > "$work/witness.sh" <<'BODY'
#!/bin/bash
set -euo pipefail
printf '%s|%s|%s\n' "$SLURM_JOB_ID" "$SLURM_JOB_PARTITION" "$(hostname)"
BODY

cat > "$work/submit-child.sh" <<'BODY'
#!/bin/bash
set -euo pipefail
work=$1
"$work/witness.sh"
child=$(env -i HOME="$HOME" USER="$USER" LOGNAME="$LOGNAME" PATH=/usr/bin:/bin \
    /usr/bin/sbatch --wait --parsable --time=00:01:00 --output="$work/child-%j.out" "$work/witness.sh")
printf 'child_job=%s\n' "${child%%;*}"
BODY
chmod 0700 "$work/witness.sh" "$work/submit-child.sh"

reject() {
    local label=$1 job
    shift
    if /usr/bin/sbatch --parsable --hold "$@" --wrap=/usr/bin/true \
        > "$work/$label.stdout" 2> "$work/$label.stderr"; then
        job=$(cut -d ';' -f 1 "$work/$label.stdout")
        if [[ $job =~ ^[0-9]+$ ]]; then
            /usr/bin/scontrol show job -o "$job"
            /usr/bin/scancel --state=PENDING "$job"
        fi
        printf '%s unexpectedly accepted\n' "$label" >&2
        return 1
    else
        local rc=$?
        printf '%s exit=%s\n' "$label" "$rc"
        test ! -s "$work/$label.stdout"
        cat "$work/$label.stderr"
    fi
}

reject batch --partition=batch
grep -Eiq 'invalid account|account/partition|access.*denied' "$work/batch.stderr"
reject node5 --nodelist=white-lion-node5
grep -Eiq 'node configuration|node.*not.*partition|not available|invalid node' "$work/node5.stderr"
reject outside-partition-list --partition=ambit,batch --nodelist=white-lion-node5

plain=$(/usr/bin/sbatch --wait --parsable --output="$work/plain-%j.out" "$work/witness.sh")
plain=${plain%%;*}
parent=$(/usr/bin/sbatch --wait --parsable --time=00:03:00 --nodelist=white-lion-node[2] --output="$work/parent-%j.out" "$work/submit-child.sh" "$work")
parent=${parent%%;*}
child=$(sed -n 's/^child_job=//p' "$work/parent-$parent.out")
for job in "$plain" "$parent" "$child"; do
    [[ $job =~ ^[0-9]+$ ]]
done
grep -Ex "$plain\|ambit\|white-lion-node[1-4]" "$work/plain-$plain.out"
grep -Ex "$parent\|ambit\|white-lion-node[1-4]" "$work/parent-$parent.out"
grep -Ex "$child\|ambit\|white-lion-node[1-4]" "$work/child-$child.out"
printf 'plain_job=%s\nparent_job=%s\nchild_job=%s\n' "$plain" "$parent" "$child"

# Accounting can trail sbatch --wait. Require all three terminal allocations.
for _ in {1..15}; do
    /usr/bin/sacct --noheader --parsable2 --allocations --jobs="$plain,$parent,$child" \
        --format=JobIDRaw,Partition,State,ExitCode,NodeList,Timelimit,SubmitLine > "$work/sacct.txt"
    if awk -F'|' -v p="$plain" -v a="$parent" -v b="$child" '
        ($1==p || $1==a || $1==b) && $2=="ambit" && $3=="COMPLETED" &&
        $4=="0:0" && $5 ~ /^white-lion-node[1-4]$/ { ok[$1]=1; if ($1==p) plain_limit=$6 }
        END { exit !(ok[p] && ok[a] && ok[b] && plain_limit=="00:30:00") }
    ' "$work/sacct.txt"; then
        cat "$work/sacct.txt"
        exit 0
    fi
    sleep 1
done
cat "$work/sacct.txt" >&2
exit 1
