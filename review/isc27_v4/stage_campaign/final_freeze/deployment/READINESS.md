# Prospective deployment readiness

| Gate | State and evidence |
|---|---|
| New schedule | All 30 slot IDs, logical rounds, predecessors and stop handling covered locally. [Schedule](../schedule.json), [tests](tests.log), [entry](dispatch.sh). |
| Storage | Login began below the reserve. One closed staging directory was copied, verified and relocated. All 19 hosts passed the subsequent site check. Login had only 23,949,312 bytes above the 2 GiB floor at relocation completion. Repeat immediately before capture. [Relocation](relocate.log), [site check](storage.log). |
| Accounting | Disposable job 16836 and its batch, extern and numbered step completed on node1. Both stored exports returned the test markers. [Live check](live_accounting.log). |
| Integrated code | Git archive from ee1d8e9f installed root-only; digest and source revision in [install log](package-ee1d8e9f.log). Closure imports a common catalog module absent from this commit. |
| Receiver | Private receiver, guard and pins installed on five hosts. [Installation](receiver-install.log). Live admission and loader sampling tracked separately. |
| Input objects, declarations, scripts and clocks | Prospective path implemented. The operator measures each staged input on each host before launch. Closure checks declaration hash, retains input identity and site manifests, and includes the actual clock projection. [Input inventory](inputs.yml), [reader](reader.py). R3/R4 overlays alone do not qualify this path. |
| Guard and catalogs | Catalog wrapper calls the common collector with the trial project and exact sealed archive. Closure verifies all five hashes and exports coverage. Fresh end-to-end control assigned to Pauli. [Catalog](catalog.py), [handoff](PAULI.md). |
| Pilot workspace | The public namespace still contains h-v4-lammps-04 and three other old project directories. Production preparation explicitly checks for a previous scheduled project. The first new slot will stop until the historical project is resolved. [Live inventory](site_state.log). |
| Reset | Disposable reset uses a separate root-only project namespace, verifies worker forcing and partition limit, and restores starting state. Live transition pending. [Driver](reset_control.sh). |
| Closure/readiness ownership | Pauli owns the enrolled network and final full closure smoke. Account inventories, live provider and tool controls, release lock, schedule and population are coordinated separately. |

Both reset transitions and restoration succeeded. [Plain](fr1797110417/a-plain.log), [variant](fr1797110417/b-variant.log), [plain again](fr1797110417/c-plain.log), [restored](fr1797110417/restored.log).

Fresh loader control: login job 16837 produced a step receipt with an observed loader environment. Worker jobs 16838–16841 each completed step 0; all four stored submission environments contain the intended Slurm client config. All four worker journals were empty. The end-to-end worker launcher gate remains open. [Control](f23recv1797110360/controls.log), [redacted journals](inspect-receipts.log), [five closed receivers](f23recv1797110360/end.log).
