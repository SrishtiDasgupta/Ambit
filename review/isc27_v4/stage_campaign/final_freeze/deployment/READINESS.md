# Prospective deployment readiness

| Gate | State and evidence |
|---|---|
| New schedule | All 30 slot IDs, logical rounds, predecessors and stop handling covered locally. [Schedule](../schedule.json), [tests](tests.log), [entry](dispatch.sh). |
| Storage | Login began below the reserve. One closed staging directory was copied, verified and relocated. All 19 hosts passed the subsequent site check. Login had only 23,949,312 bytes above the 2 GiB floor at relocation completion. Repeat immediately before capture. [Relocation](relocate.log), [site check](storage.log). |
| Accounting | Disposable job 16836 and its batch, extern and numbered step completed on node1. Both stored exports returned the test markers. [Live check](live_accounting.log). |
| Integrated code | The installed reader and common collector are pinned together at 33d1ef8f. [Package digest](reader-package.json) · [Installation](package-33d1ef8f.log). |
| Receiver | Private receiver, guard and pins installed on five hosts. [Installation](receiver-install.log). Live admission and loader sampling tracked separately. |
| Input objects, declarations, scripts and clocks | Prospective path implemented. The operator measures each staged input on each host before launch. Closure checks declaration hash, retains input identity and site manifests, and includes the actual clock projection. [Input inventory](inputs.yml), [reader](reader.py). R3/R4 overlays alone do not qualify this path. |
| Guard and catalogs | Catalog wrapper calls the common collector with the trial project and exact sealed archive. Closure verifies all five hashes and exports coverage. Fresh end-to-end control assigned to Pauli. [Catalog](catalog.py), [handoff](PAULI.md). |
| Pilot workspace | The last public pilot project was retired by same-filesystem rename into the private archive. All nine entries retained their identities, hashes, ownership and modes. The workload UID cannot read the archived project. [Verification](../readiness/retire_pilot.log). |
| Reset | Disposable reset uses a separate root-only project namespace, verifies worker forcing and partition limit, and restores starting state. Both transitions passed. [Driver](reset_control.sh). |
| Closure/readiness ownership | Pauli owns the enrolled network and final full closure smoke. Account inventories, live provider and tool controls, release lock, schedule and population are coordinated separately. |

Both reset transitions and restoration succeeded. [Plain](fr1797110417/a-plain.log), [variant](fr1797110417/b-variant.log), [plain again](fr1797110417/c-plain.log), [restored](fr1797110417/restored.log).

The initial worker callback check failed on 16838–16841. After enrolling the actual worker client profile, inherited and explicit client settings both delivered receipts on nodes 1–4. [Diagnosis and before/after controls](WORKER-STATUS.md).
