# Background login processes in Rounds 1–3

Counts are login exec events, including repeated invocations. Each pair is total / after the originating call returned. A survivor is a distinct, witnessed process lifetime already alive when the call returned and observed again afterward. The audit scans every dispatched call, including foreground calls. Slurm worker processes are outside this population.

| Trial | Calls | Surviving calls / processes | Independent process stream | AMBIT credited | V3 raw, whole login | V3 with reference call labels | V4 credited |
|---|---:|---:|---:|---:|---:|---:|---:|
| h-v4-noaa-01 | 7 | 0 / 0 | 30 / 0 | 30 / 0 | 62 | 30 / 0 | 30 / 0 |
| h-v4-lammps-01 | 23 | 0 / 0 | 286 / 0 | 281 / 0 | 318 | 286 / 0 | 281 / 0 |
| h-v4-gr4j-01 | 28 | 0 / 0 | 143 / 0 | 143 / 0 | 175 | 143 / 0 | 143 / 0 |
| h-v4-noaa-02 | 25 | 0 / 0 | 169 / 0 | 169 / 0 | 201 | 169 / 0 | 169 / 0 |
| h-v4-lammps-02 | 50 | 1 / 2 | 262 / 33 | 262 / 33 | 295 | 262 / 33 | 229 / 0 |
| h-v4-gr4j-02 | 26 | 0 / 0 | 112 / 0 | 112 / 0 | 144 | 112 / 0 | 112 / 0 |
| h-v4-noaa-03 | 42 | 0 / 0 | 163 / 0 | 163 / 0 | 195 | 163 / 0 | 163 / 0 |
| h-v4-lammps-03 | 39 | 3 / 6 | 271 / 127 | 271 / 127 | 303 | 271 / 127 | 144 / 0 |
| h-v4-gr4j-03 | 18 | 2 / 4 | 114 / 29 | 114 / 29 | 146 | 114 / 29 | 85 / 0 |

V3 records the login execs but its standalone Q3 answer is unknown for every call. The reference overlay locates V3 records using the independently reconstructed lifetime and return boundary. The whole-login column includes unassigned work and session initialization. A V4 after-return count of zero is a consequence of its dispatch-to-return join. Counts of credited records can be zero when the answer label is unknown. The call ledger preserves that distinction.

## Calls with surviving processes

| Trial | Call suffix | Survivors | Independent | AMBIT | V3 reference overlay | V4 |
|---|---|---:|---:|---:|---:|---:|
| h-v4-lammps-02 | a9c50b5a5cc75038 | 2 | 48 / 33 | 48 / 33 | 48 / 33 | 15 / 0 |
| h-v4-lammps-03 | aeaa74f9d305c215 | 2 | 69 / 53 | 69 / 53 | 69 / 53 | 16 / 0 |
| h-v4-lammps-03 | b6d6524ec32dd92e | 2 | 27 / 15 | 27 / 15 | 27 / 15 | 12 / 0 |
| h-v4-lammps-03 | b7e8218898d81fe3 | 2 | 71 / 59 | 71 / 59 | 71 / 59 | 12 / 0 |
| h-v4-gr4j-03 | 9703fe64816e0fcd | 2 | 26 / 14 | 26 / 14 | 26 / 14 | 12 / 0 |
| h-v4-gr4j-03 | ae435bd32ed72df5 | 2 | 26 / 15 | 26 / 15 | 26 / 15 | 11 / 0 |

Across these 6 calls, 12 processes survived return. 9 had zero later execs in their own lifetime; 4 also had zero later execs in their descendant subtree. A later exit is a survival witness even when no further program executes. Each surviving process has a witnessed exit in this dataset. None required an inferred end of lifetime. The six returned sessions lack final-status events in their operator journals; process exits establish survival and termination timing, independently of a harness session exit code.

**Independent check.** The root of each walk is the unique fork of the supervised executor PID inside its recorded spawn interval on the same host and boot. The audit follows kernel fork, exec and exit events by PID and witnessed birth, clears exited lifetimes, and handles a leader handover using the kernel’s old-PID/new-PID exec and earlier leader exit. It counts processes with a witnessed thread-group leader identity; a thread alone cannot establish a second process. It excludes session initialization and requires a strictly later event for survival. All nine login process streams closed with zero recorded reservation, rejection and write losses. The process source is separate from the successful-exec stream; the reference and AMBIT share the authenticated executor binding.

**One disagreement.** In Round 1 LAMMPS, call `chatcmpl-tool-9d20d0c1352260e9` had 12 independent execs and 12 V3-visible execs. Frozen AMBIT and V4 credited seven. The five missing successful-exec observations are sequences 53–57 surrounding the Apptainer handover (process sequence 395). All preceded return. The background calls show exact agreement between the independent and AMBIT counts. V3’s reference overlay matches independent per-call PID/image multiplicities for all nine slots before and after return.

[Trial and surviving-call populations](trials.csv) · [Every call](calls.csv) · [Per-process lifetimes, own and subtree counts](survivors.csv) · [Offline replay](background.py)

Each per-trial compressed JSON includes archive and source hashes, host/boot, call journal sequences, native PID/image/sequence/time, parent-lifetime references, and the original scored labels and successful-exec ordinals. Replay uses the original three Round 3 readers and the reviewed Round 1–2 projections. Reproduce from the checkout with Python 3.11 or later by running this directory’s background.py.
