# Portable regression review

**No candidate-only failure or error appeared in either matched full-suite run.** Both comparisons collected 16 additional passing cases at the candidate revision. The supplied run used working-tree tests, so its collection is reported separately. [Every full-run failure and error, log paths and SHA-256 digests](full-suite.json)

| Full run | Revision | Passed | Failed | Setup errors | Skipped |
|---|---|---:|---:|---:|---:|
| Supplied archive run | ee1d8e9f | 7,544 | 30 | 0 | 145 |
| Clean source and tests, sandbox | 8a2589c6 | 7,489 | 31 | 0 | 180 |
| Clean source and tests, sandbox | ee1d8e9f | 7,505 | 31 | 0 | 180 |
| Retained fixtures, local sockets, short temporary path | 8a2589c6 | 7,514 | 38 | 3 | 145 |
| Retained fixtures, local sockets, short temporary path | ee1d8e9f | 7,530 | 38 | 3 | 145 |

Of the 30 failures in the supplied run at `ee1d8e9f`, 28 passed on both revisions with local socket access and a writable Ansible temporary directory. The other two failed identically on the baseline and candidate. The tests and the implementation files for those two failures are byte-identical across the revisions. [Per-test triage](reported-triage.tsv) · [Baseline confirmation](baseline-confirmation.log) · [Candidate confirmation](candidate-confirmation.log)

| Remaining test failure | Affected component | What the control established |
|---|---|---|
| Direct submission with no dependency | E1 submission admission | The synthetic witness omits the native executable field. The reader raises AttributeError before it evaluates the scheduler dependency. Supplying the missing executable, producer and stdout identity fields makes the unchanged assertion pass on both revisions. [Original baseline failure](baseline-e1.log) · [Fixture probe](dependency_fixture_probe.py) |
| Collector callback on a rejected record | Userspace network capture | The historical assertion expects a negative return. Both revisions count the rejected record and return zero to continue polling. A compiled valid → rejected → valid control observed all three callbacks, wrote two records and counted one rejection. [Callback probe](collector_callback_probe.py) |

The focused closure, attribution, scoring, guard and deployment run passed **139**, with **one skip** for Linux kernel credentials on macOS. The additional science, scope and admission run passed **86** and reproduced the E1 fixture failure. The deployed Linux receiver and live cluster behavior require separate qualification. [Focused results](targeted.log) · [Science and admission results](targeted-science.log) · [Commands and scope](commands.md)

The supplied run used archived candidate source and a link to the working tests. The paired comparison used the committed tests at each revision. Two candidate test modules were added (the Q2 clock and launcher guard) and the launcher binding tests changed. The clean candidate collected 16 more tests than the clean baseline. The supplied run and paired runs each reported three optional NumPy/SciPy import warnings. In a separate environment with a loadable NumPy, the three affected test modules passed 24 cases on each revision; one SciPy-dependent case remained skipped. [Baseline science dependency check](8a2589c6-optional-science.log) · [Candidate science dependency check](ee1d8e9f-optional-science.log)

All 41 nonpassing cases in each short-path full run were rechecked. Of these, 26 barrier, release and trusted-path cases passed in a temporary directory owned by the executing UID and GID; five passed with the repository fixtures and CI files correctly anchored; eight retained-study tests passed against the original evidence root with imports pinned to the clean revision. The remaining two are the admission and capture cases above. The full-run counts in the table are the original observations; the rechecks are separate. [Barrier and release IDs](temp-group-test-ids.txt) · [Baseline barrier replay](8a2589c6-temp-group.log) · [Candidate barrier replay](ee1d8e9f-temp-group.log) · [Fixture IDs](fixture-test-ids.txt) · [Retained-study IDs](retained-fixture-test-ids.txt) · [Baseline retained-study replay](baseline-root-science.log) · [Candidate retained-study replay](candidate-root-science.log)
