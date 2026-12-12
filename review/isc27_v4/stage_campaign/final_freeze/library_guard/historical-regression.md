# Historical compatibility at ccc6ccb3

The integrated reader reproduced the predecessor report byte for byte. Across the 25 frozen scenarios, AMBIT scored 130 correct, zero wrong and 30 unknown. All ten historical S3c continuations remained unknown under the strict Q3 rule. [Per-case results](historical-regression.json)

The frozen driver ran in separate Git source exports of the integrated commit, its immediate parent 78503552, and the previous campaign freeze 580813aa. Each run used the same locally retained archives. The driver’s original stdout matched both predecessor runs and the committed readiness report. [Byte counts and SHA-256 digests](historical-byte-comparison.json)

A wrapper also collected every view row returned by the historical adapters. It selected question, unit, view, label, value and outcome wherever emitted, then serialized the rows in stable order. All 800 main-scenario rows and all 1,200 S3c rows matched both predecessor runs byte for byte in this representation. Evidence paths and intermediate timestamps are outside this comparison. [Rows](historical-projections.json.gz) · [Wrapper](historical-projections.py)

The focused reader, ownership, prefix, E1 and process-tree suites passed all 80 tests from the integrated source export. An initial test export omitted the tracked Round 1 process-model fixture. Restoring it from the same commit allowed the affected test to execute. The historical replay and focused tests ran offline. [Test invocation and output](integrated-focused-tests.log)
