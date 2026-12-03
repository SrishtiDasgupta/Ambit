# Reproduce the frozen evaluation

Use Python 3.11 and run from the root of a clean checkout of this snapshot. Source freeze commit `d0d92d0bd08f24379b4cbe9e1beec89127266a28` contains the exact reader, adapters and manuscript sources. The review tag also contains the files referenced below. These are offline read/replay commands.

## 1. Check the Git evidence

```sh
git clone --branch isc27-evidence-snapshot-2026-12-04 git@github.com:SrishtiDasgupta/Ambit.git ambit-isc-review
cd ambit-isc-review
snap=review/isc27_evidence_snapshot
(cd "$snap" && shasum -a 256 -c SHA256SUMS)
python3.11 -B "$snap/verify.py"
python3.11 -B "$snap/read_trial.py" RM204 --preparations
python3.11 -B "$snap/read_trial.py" RM217 --preparations
python3.11 -B "$snap/read_trial.py" E331 > /tmp/ambit-E331-review.json
```

On Linux, `sha256sum -c SHA256SUMS` is equivalent. The lookup also accepts the full trial ID from the CSV. Pending assignments return their status. Gzip files contain ordinary JSON or newline-delimited JSON as indicated by the filename. For example, `gzip -dc "$snap/exports/accounting/receipt.json.gz"` prints the input and implementation pins. See the [file map](README.md#where-to-look). Working copies of the figures and the generated tables can be inspected with Git access alone.

## 2. Obtain and verify the custody archive

The custodian keeps a verified, access-restricted, off-cluster copy at `review/isc27_restricted_custody/isc27-evidence-snapshot-20261204.tar.gz`. The original packaging copy also remains under `temp/isc27-review-custody-20261204/`. Ask the repository owner for that exact file using the [receipt](CUSTODY_RECEIPT.json) and transfer it through an approved institutional channel. The bundle contains restricted host/process observations and agent journals. It is not in ordinary Git and has no independent public download URL. Supply its local path as `bundle` below. Use a fresh private checkout since it extracts the original relative paths under `temp/`.

```sh
bundle=/absolute/path/to/isc27-evidence-snapshot-20261204.tar.gz
expected=02e4e1bdbb5de429d14d4f9e53d50bcdf02d1ee4405c61c0d40f8af57505deeb
printf '%s  %s\n' "$expected" "$bundle" | shasum -a 256 -c -
umask 077
tar -xzf "$bundle"
python3.11 -B "$snap/check_custody.py" .
```

The archive is 628,561,047 bytes, with 8,779 member paths and 5,058 distinct contents. Equal files are stored using archive-internal hardlinks. The [artifact inventory](ARTIFACT_MANIFEST.csv) has 8,868 rows. Of these, 8,779 label members of this archive, seven small attachments are supplied directly in Git, one identifies the original portable test log with private addresses, and 81 describe three original archives/receipts at each of 27 White Lion block locations. For the latter, request the named path and digest from an authorized site custodian. The 27 `site-trials.tar.gz` have no off-cluster file or recorded byte size in the reviewed inventory. The receipts, and corresponding trial contents used for analysis, travel separately in the portable archive. Legacy NOAA block 01 also has a separately documented site location in the [collection record](../../docs/ambit/93_noaa_paper_block_01_collection.md). Site retrieval is not required for the replay below.

`trial_ids` uses a pipe between full assignment IDs. A blank trial list denotes a shared release, configuration or calibration. For one of its rows use the edition's campaign lock, the release receipt or the source path/ID in the trial record to resolve membership. `git_export` points to a lossless compressed copy, with the SHA-256 referring to its **uncompressed** source bytes. The independent audit reports additionally produced for this handoff are covered by `SHA256SUMS`.

## 3. Replay and compare the results

Use a previously unused destination. The named source receipt binds the December reader and its original inputs. Python 3.11 was used for the clean restore. If required in a new environment, the project's Python dependencies are declared in the repository's `pyproject.toml`.

```sh
python3.11 -B -m src.ambit.study_rq_analysis replay temp/reviewer-fresh
python3.11 -B -m scripts.check_isc_rq_analysis_v01 temp/reviewer-fresh > /tmp/ambit-independent-audit.json
python3.11 -B -m docs.ambit.audit_primary_policy_math > /tmp/ambit-historical-policy.json
for product in rq1.json rq2.json rq3.json receipt.json; do
    gzip -dc "$snap/exports/accounting/$product.gz" | cmp - "temp/reviewer-fresh/$product" || exit 1
done
gzip -dc "$snap/exports/checks/independent-audit.json.gz" | cmp - /tmp/ambit-independent-audit.json
gzip -dc "$snap/exports/checks/historical-policy-audit.json.gz" | cmp - /tmp/ambit-historical-policy.json
python3.11 -B "$snap/check_verdicts.py" > /tmp/ambit-checker-review.json
cmp "$snap/exports/checks/checker-reconciliation.json" /tmp/ambit-checker-review.json
python3.11 -B "$snap/check_inputs.py" > /tmp/ambit-starting-conditions.json
cmp "$snap/exports/checks/scientific-starting-conditions.json" /tmp/ambit-starting-conditions.json
python3.11 -B "$snap/verify.py" --noaa-job-witnesses > /tmp/ambit-noaa-witnesses.json
cmp "$snap/exports/checks/noaa-job-witnesses.json" /tmp/ambit-noaa-witnesses.json
```

Expected accounting summary: 100 assignments, 100 comparison rows, one sealed revised GR4J block and 65 decision visits. The separate historical math audit uses the original ensemble. A byte match verifies the exported result of the specified reader. Source-level checking additionally uses the checker reconciliation, selected native-record recounts and the trial links. It does not imply complete capture.

## 4. Tests and existing figures

```sh
python3.11 -m pytest -q -rs tests/ambit/test_study_rq_analysis.py tests/ambit/test_study_rq1.py tests/ambit/test_study_policy_evidence.py tests/ambit/test_study_propagation.py tests/ambit/test_study_obligation_propagation.py tests/ambit/test_isc_propagation_release.py tests/ambit/test_ensemble_archive_paper.py tests/ambit/test_study_heat_iterations.py
```

In a disposable checkout with Matplotlib installed, these commands regenerate the original stage plots in `output/pdf`. The inputs are the historical RQ1 publication in `output/isc27-rq1-v1`. Its GR4J figure has E251–E270. The current archive-enabled GR4J values are in the December JSON. Rendering can change PDF creation metadata with the renderer or date.

```sh
for figure in noaa_profile_dotplot heat_profile_dotplot lammps_profile_dotplot gr4j_profile_dotplot; do
    python3.11 -B -m "docs.ambit.figures.$figure" || exit 1
done
```

The [4 December derivation audit](../../docs/ambit/ISC_RQ_DERIVATION_AUDIT.md) and [validation release](../../docs/ambit/ISC_OBSERVER_OVERHEAD_FOLLOWUP_RELEASE.md) give the original per-release replay commands. The [packaging code](freeze.py) indexes release products and creates compressed copies. The [custody packer](pack_custody.py) verifies individual source digests before archiving. Neither serves as an alternative to the versioned accounting reader.

## Material outside ordinary Git

The native archives, transcripts and source packages remain in restricted custody because of their size and operational content. The full-suite log published in Git masks private fixture addresses. Its original digest and source path are recorded in the inventory. A verified copy is also preserved alongside the native archive as `review/isc27_restricted_custody/isc-rq-accounting-release-portable.log`. The loose working tree also contains duplicate build/cache trees, old intermediary PDFs, build logs, an extracted third-party Flowcept source distribution, publisher/preprint PDFs and a provider model catalogue. They remain locally as found. The relevant investigation notes, citation data, qualification results, canonical figure outputs and manuscript sources are versioned. No raw evidence was deleted and no historic experiment was relabeled.
