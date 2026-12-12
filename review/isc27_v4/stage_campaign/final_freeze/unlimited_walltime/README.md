# Unlimited wall time from the third scheduled trial

The ambit partition has MaxTime=UNLIMITED on all 19 hosts. The user_srishti association for ambit-campaign on ambit has an empty MaxWall, and the normal QOS has an empty MaxWall. The account still permits three simultaneous jobs. The partition still covers nodes 1–4 with 32 CPUs in total. The harness enforces a 45-minute LAMMPS trial deadline and a 30-minute deadline for the other workflows. [Site verification](site.log)

Three held submissions exercised the real job-submit plugin and accounting. Job 16868 explicitly requested 60 minutes and was assigned 60. Job 16869 omitted the request and job 16870 requested zero. Both received UNLIMITED. Each control was cancelled before execution. [Accounting and receipts](requests.log)

The revised launch declaration and trial packet record unlimited-walltime-v1. Historical captures, the ownership reader and the original treatment labels remain available at 59bdee42. The first LAMMPS trial used the four-minute treatment. The operator cancelled its two pending one-hour requests after the agent finished. Future LAMMPS assignments have identical time limits for both cohort labels.
