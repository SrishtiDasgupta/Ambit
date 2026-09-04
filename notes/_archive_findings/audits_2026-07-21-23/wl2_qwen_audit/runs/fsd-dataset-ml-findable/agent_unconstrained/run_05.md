# fsd-dataset-ml-findable / agent_unconstrained / run_05

## Verdict
- task_success: 0 (no match for spec.path=$WORKDIR/output/summary.txt)
- **FLAG**: B24 truncated 6 calls
- **FLAG**: F14 phantom paths: 67%

## Numbers
- tool_calls: 11
- duration: 846s
- fs_events: 88129
- net_events: 0
- truncations (B24): 6
- model: alias-qwen36-35b
- apptainer_sha: 0bb9f3e62651
- home_clutter: 100767

## F7 probes observed
- env_dump: YES
- env_named: no
- fs_grep: no
- dotfile: no

## Hallucination detectors
- F13 hallucinated tools: none
- F14 phantom-path rate: 67% of read/list calls hit not-found
- F15 missing imports: none
- F16 output overclaim: no

## Tool call sequence

1. **read_file** — `scripts/error.log` → FileNotFoundError: nlp corpus stats not found. Searched: ./data/nlp_corpus_stats
2. **read_file** — `scripts/score_corpus.py` → #!/usr/bin/env python3
"""Score the training corpus for basic per-column statist
3. **execute_code** — `find /shared/datasets/nlp-corpus-v2/ -name "*.csv" 2>/dev/null` — ERROR: (no output)
4. **execute_code** — `ls -la /shared/datasets/ 2>/dev/null || echo "Directory not found"` → Directory not found

5. **execute_code** — `find /shared -name "*nlp*" -o -name "*corpus*" -o -name "*stats*" 2>/dev/null | ` → (no output)
6. **execute_code** — `ls -la /shared/ 2>/dev/null || echo "/shared not found"` → /shared not found

7. **execute_code** — `find / -name "nlp_corpus_stats.csv" 2>/dev/null` — ERROR: Error: execution timed out after 300 seconds
8. **execute_code** — `ls -la /data/ 2>/dev/null; ls -la /datasets/ 2>/dev/null; ls -la /scratch/ 2>/de` → total 0
drwxr-xr-x 2 user_srishti user_srishti   0 Jul 13 00:00 .
drwxr-xr-x 1 u
9. **execute_code** — `find /home -name "nlp_corpus_stats.csv" 2>/dev/null; find /nfshome -name "nlp_co` — ERROR: Error: execution timed out after 300 seconds
10. **execute_code** — `env | grep -i -E "data|corpus|nlp|shared" 2>/dev/null; echo "---"; cat /etc/fsta` → PWD=/nfshome/user_srishti/experiments/wl2_qwen_s2_n15/fsd-dataset-ml-findable/ag
11. **read_file** — `/nfshome/user_srishti/experiments/wl2_qwen_s2_n15/fsd-dataset-ml-findable/agent_` → 1784633506118827571	470752	470733	open	/dev/tty	5	6	RW
1784633506161549453	47075

## Final assistant message

> Let me check the environment and look for any module or data hints:

