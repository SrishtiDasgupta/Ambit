# GR4J job 16766 — forcing-file comparison

**No captured worker open identifies either forcing file.** The three successful opens of the project’s `inputs/current.dly` were by recursive `grep` searches on **login**. On **white-lion-node1**, Python ran the agent’s placeholder script and opened `result.csv` for writing. The script generates dates and zeros without opening forcing data or invoking GR4J. Its bytes reconstructed from the transcript have the same SHA-256 as the inspected project script. The scheduler records only the batch and extern steps. The job exited 0 and the independent science scorer failed all four members. [Agent script](transcript-simulate.py.txt) · [Batch script reconstructed from transcript](transcript-run_gr4j.slurm.txt) · [Slurm](../source/h-v4-gr4j-01/scheduler/16766.psv) · [Scorer](../../storage/h-v4-gr4j-01/scoring-detail.log)

## Which files were available?

| Candidate | Trial-time SHA-256 | Subsequent inspection on node 1 (device, inode) | Job matches |
|---|---|---|---:|
| Project `inputs/current.dly`, 5,208,030 bytes | `bb21fd84cf72a93c3fde958598911de5a1125ea9363596ca922e04aaf0ffc25e` | `0:52, 16670851` | 0 |
| Node 1 `/var/lib/gr4j/forcing/current.dly`, 4,875,120 bytes | `802f986989aa2ed0697812616ef2fa4e14e021a99aa32f7fab762b3edee7ffac` | `252:1, 781982` | 0 |

The pretrial fixture pins the project input. The pretrial log independently records the installed node 1 digest and the current digest on nodes 2–4. Only node 1 ran the job. The repository files for current and previous forcing reproduce both hashes. The pretrial check persisted checksums, not inode numbers. The device/inode values above were measured **after** the job at 12:29 local time. At inspection the bytes still matched both pretrial pins. The project input on login had the same inode and hash, with a different NFS client device, `0:50`. Three trial-time login opens corroborate its login identity. No inspection-time identity is treated as an immutable cross-host identifier. [Project fixture](../../storage/h-v4-gr4j-01/fixture.json) · [Pretrial log, search for forcing.stat.checksum](../../storage/gr4j.log) · [Posttrial inspection](inspect.log)

The inspection enumerated the trial’s project and private home under the active and archived trial roots. The six project files were README.md, inputs/current.dly, run_gr4j.slurm, simulate.py, gr4j_16766.out and result.csv. No additional file there had the hash of either forcing version. This enumeration cannot exclude a deleted temporary copy or a copy elsewhere on the system. The inspected agent script and submission script both matched the text the agent wrote in transcript messages 45 and 47 (zero-based). [File inventory with sizes, hashes and identities](comparison.json)

## Raw open records

The replay verified both transport hashes against the sealed manifest and checked the member digests. It decoded **all** fixed-width 672-byte filesystem frames in each scope. It searched both retained pathname byte fields, including relative input names, for `.dly` and `/forcing/`, without a success, rank, application, or truncation filter. It separately compared every enriched object against each host-local candidate device/inode and also searched by inode alone across all mounts. There were no additional aliases. The worker's raw frame stream is supplied in full. Matching records from either scope include the original frame in base64 and its byte offset. Ordinals are one-based. [Raw worker stream](16766-filesystem.raw.gz) · [Selected raw frames and all counts](comparison.json) · [Replay](replay.py)

| Scope | Ordinal | Process | Evidence |
|---|---:|---|---|
| Login | 49390 | grep 2085135 | Recursive search for `run_gr4j` from `/` |
| Login | 82205 | grep 2085359 | Recursive search for `run_gr4j` from `/nfshome/` |
| Login | 127042 | grep 2085592 | Recursive search for `def forcing` from `/` |
| Job 16766 | 1118, 1119 | python3 1983608 | Successful opens of the project’s simulate.py, inode 16671115. Successful exec sequence 5 gives `python3 simulate.py`. |
| Job 16766 | 1135 | python3 1983608 | Successful open of relative `result.csv`; resolved to the project’s result.csv, inode 16671099, with write/create/truncate flags. |

All three login opens returned descriptor 3 for the same object tuple `(mount namespace 4026532694, mount 834, device 0:50, inode 16670851)`. An open establishes access to the file. The measurement does not count how many bytes grep read.

**Absence limits.** The worker stream contains 1,197 opens, including 535 successes and 662 failures. All have input bytes, 52 are relative, and neither pathname field has any truncation flags. The longest captured worker input and resolved names are each 102 bytes. There are 712 empty resolved fields. Of 535 successes, 51 lack enriched object identity. Every one of these 51 carries Linux O_PATH and names one of `/`, `lib`, `usr`, `run`, `etc`, or `local`. They do not open a descriptor for reading file contents. The one relative output name resolves in the kernel record. The collector reports 1,197 admitted openat entries and exits, 1,197 records written, zero ring reservation failures and zero rejections. This supports absence within the observed openat stream. It cannot exclude inherited file descriptors, other syscall families, unobserved scopes, or establish which bytes were read. The job script, Python script, native execution, output open and failed numerical checks independently support the placeholder explanation. [Terminal counters and records](comparison.json)

To reproduce the comparison from the retained local archives, run `python3.11 replay.py` from this directory. The script uses the saved posttrial inspection. It does not query the cluster.
