# Observed application headroom

The sealed sources contain 76 scientific and staging jobs in 10 campaigns. Each peak is the greatest count in one 100 ms bin multiplied by ten. The capacity ratio uses the busiest observed compute host for that job. Native boot time sets the per-host bin edges. The JSON also gives an estimated job-wide peak using host UTC offsets. Cross-host clock alignment was not qualified to a fraction of a bin.

| Node1 shared profile | Opens/s | Successful execs/s | Connects/s |
|---|---:|---:|---:|
| DEFAULT | 191,464 | 2,555 | 27,685 |
| FULL | 211,966 | 2,776 | 26,732 |

Open rates come from the Stage E grid. Exec and connect references are the highest achieved rates of 101,000 successful workload operations over the entire timed cell in an accepted P3b microbenchmark with clean delivery. These are conservative reference rates. They cover fork/exec/wait and successful loopback TCP connect respectively. The application numerators cover all successful execs and connect results, including local UNIX sockets. The references do not establish saturation or a universal mixed-operation capacity.

| Campaign | Slurm job | Case | Peak opens/s | Execs/s | Connects/s | Fractions of DEFAULT, open / exec / connect | Fractions of FULL | Delivery |
|---|---:|---|---:|---:|---:|---|---|---|
| isc-s1 | 15215 | qualification (scientific job) | 7820 | 100 | 380 | 0.041 / 0.039 / 0.014 | 0.037 / 0.036 / 0.014 | partial |
| isc-s1 | 15216 | s1-01 (scientific job) | 7740 | 100 | 380 | 0.040 / 0.039 / 0.014 | 0.037 / 0.036 / 0.014 | partial |
| isc-s1 | 15217 | s1-02 (scientific job) | 8180 | 100 | 440 | 0.043 / 0.039 / 0.016 | 0.039 / 0.036 / 0.016 | partial |
| isc-s1 | 15218 | s1-03 (scientific job) | 7670 | 100 | 380 | 0.040 / 0.039 / 0.014 | 0.036 / 0.036 / 0.014 | partial |
| isc-s1 | 15219 | s1-04 (scientific job) | 7230 | 80 | 330 | 0.038 / 0.031 / 0.012 | 0.034 / 0.029 / 0.012 | partial |
| isc-s1 | 15220 | s1-05 (scientific job) | 7170 | 100 | 350 | 0.037 / 0.039 / 0.013 | 0.034 / 0.036 / 0.013 | partial |
| isc-s2 | 15221 | s2-01 (staging) | 1470 | 20 | 40 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2 | 15222 | s2-01 (members_job) | 3820 | 50 | 170 | 0.020 / 0.020 / 0.006 | 0.018 / 0.018 / 0.006 | partial |
| isc-s2 | 15223 | s2-02 (staging) | 1480 | 20 | 30 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2 | 15224 | s2-02 (members_job) | 3860 | 50 | 170 | 0.020 / 0.020 / 0.006 | 0.018 / 0.018 / 0.006 | partial |
| isc-s2 | 15225 | s2-03 (staging) | 1480 | 20 | 30 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2 | 15226 | s2-03 (members_job) | 3880 | 50 | 190 | 0.020 / 0.020 / 0.007 | 0.018 / 0.018 / 0.007 | partial |
| isc-s2 | 15227 | s2-04 (staging) | 1510 | 20 | 30 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2 | 15228 | s2-04 (members_job) | 3930 | 50 | 190 | 0.021 / 0.020 / 0.007 | 0.019 / 0.018 / 0.007 | partial |
| isc-s2 | 15229 | s2-05 (staging) | 1510 | 20 | 30 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2 | 15230 | s2-05 (members_job) | 4530 | 50 | 220 | 0.024 / 0.020 / 0.008 | 0.021 / 0.018 / 0.008 | partial |
| isc-s2b | 15236 | s2b-01 (staging) | 1480 | 20 | 40 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2b | 15237 | s2b-01 (members_job) | 3870 | 50 | 200 | 0.020 / 0.020 / 0.007 | 0.018 / 0.018 / 0.007 | partial |
| isc-s2b | 15238 | s2b-02 (staging) | 1500 | 20 | 30 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2b | 15239 | s2b-02 (members_job) | 3880 | 50 | 190 | 0.020 / 0.020 / 0.007 | 0.018 / 0.018 / 0.007 | partial |
| isc-s2b | 15240 | s2b-03 (staging) | 1500 | 20 | 30 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2b | 15241 | s2b-03 (members_job) | 4360 | 60 | 220 | 0.023 / 0.023 / 0.008 | 0.021 / 0.022 / 0.008 | partial |
| isc-s2b | 15242 | s2b-04 (staging) | 1490 | 20 | 30 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2b | 15243 | s2b-04 (members_job) | 4080 | 50 | 220 | 0.021 / 0.020 / 0.008 | 0.019 / 0.018 / 0.008 | partial |
| isc-s2b | 15244 | s2b-05 (staging) | 1510 | 20 | 30 | 0.008 / 0.008 / 0.001 | 0.007 / 0.007 / 0.001 | partial |
| isc-s2b | 15245 | s2b-05 (members_job) | 3920 | 50 | 190 | 0.020 / 0.020 / 0.007 | 0.018 / 0.018 / 0.007 | partial |
| isc-s3r1 | 15251 | s3-01 (parent) | 7520 | 180 | 260 | 0.039 / 0.070 / 0.009 | 0.035 / 0.065 / 0.010 | partial |
| isc-s3r1 | 15252 | s3-01 (child) | 7020 | 130 | 220 | 0.037 / 0.051 / 0.008 | 0.033 / 0.047 / 0.008 | partial |
| isc-s3r1 | 15253 | s3-02 (parent) | 8120 | 120 | 350 | 0.042 / 0.047 / 0.013 | 0.038 / 0.043 / 0.013 | partial |
| isc-s3r1 | 15254 | s3-02 (child) | 11120 | 190 | 350 | 0.058 / 0.074 / 0.013 | 0.052 / 0.068 / 0.013 | partial |
| isc-s3r1 | 15255 | s3-03 (parent) | 5920 | 110 | 220 | 0.031 / 0.043 / 0.008 | 0.028 / 0.040 / 0.008 | partial |
| isc-s3r1 | 15256 | s3-03 (child) | 8980 | 130 | 210 | 0.047 / 0.051 / 0.008 | 0.042 / 0.047 / 0.008 | partial |
| isc-s3r1 | 15257 | s3-04 (parent) | 5880 | 110 | 220 | 0.031 / 0.043 / 0.008 | 0.028 / 0.040 / 0.008 | partial |
| isc-s3r1 | 15258 | s3-04 (child) | 9310 | 130 | 250 | 0.049 / 0.051 / 0.009 | 0.044 / 0.047 / 0.009 | partial |
| isc-s3r1 | 15259 | s3-05 (parent) | 7110 | 110 | 190 | 0.037 / 0.043 / 0.007 | 0.034 / 0.040 / 0.007 | partial |
| isc-s3r1 | 15260 | s3-05 (child) | 10260 | 200 | 390 | 0.054 / 0.078 / 0.014 | 0.048 / 0.072 / 0.015 | partial |
| isc-s3-e1 | 15266 | s3-01 (parent) | 11080 | 100 | 340 | 0.058 / 0.039 / 0.012 | 0.052 / 0.036 / 0.013 | closed |
| isc-s3-e1 | 15267 | s3-01 (child) | 7160 | 140 | 250 | 0.037 / 0.055 / 0.009 | 0.034 / 0.050 / 0.009 | closed |
| isc-s3-e1 | 15268 | s3-02 (parent) | 9870 | 130 | 350 | 0.052 / 0.051 / 0.013 | 0.047 / 0.047 / 0.013 | closed |
| isc-s3-e1 | 15269 | s3-02 (child) | 10760 | 150 | 250 | 0.056 / 0.059 / 0.009 | 0.051 / 0.054 / 0.009 | closed |
| isc-s3-e1 | 15270 | s3-03 (parent) | 6130 | 110 | 190 | 0.032 / 0.043 / 0.007 | 0.029 / 0.040 / 0.007 | closed |
| isc-s3-e1 | 15271 | s3-03 (child) | 6200 | 150 | 250 | 0.032 / 0.059 / 0.009 | 0.029 / 0.054 / 0.009 | closed |
| isc-s3-e1 | 15272 | s3-04 (parent) | 10150 | 110 | 220 | 0.053 / 0.043 / 0.008 | 0.048 / 0.040 / 0.008 | closed |
| isc-s3-e1 | 15273 | s3-04 (child) | 7100 | 140 | 250 | 0.037 / 0.055 / 0.009 | 0.033 / 0.050 / 0.009 | closed |
| isc-s3-e1 | 15274 | s3-05 (parent) | 6350 | 130 | 190 | 0.033 / 0.051 / 0.007 | 0.030 / 0.047 / 0.007 | closed |
| isc-s3-e1 | 15275 | s3-05 (child) | 6140 | 120 | 220 | 0.032 / 0.047 / 0.008 | 0.029 / 0.043 / 0.008 | closed |
| isc-s4 | 15231 | s4-01 (scientific job) | 7100 | 100 | 380 | 0.037 / 0.039 / 0.014 | 0.033 / 0.036 / 0.014 | closed |
| isc-s4 | 15232 | s4-02 (scientific job) | 7530 | 90 | 370 | 0.039 / 0.035 / 0.013 | 0.036 / 0.032 / 0.014 | closed |
| isc-s4 | 15233 | s4-03 (scientific job) | 7430 | 80 | 380 | 0.039 / 0.031 / 0.014 | 0.035 / 0.029 / 0.014 | closed |
| isc-s4 | 15234 | s4-04 (scientific job) | 7160 | 70 | 380 | 0.037 / 0.027 / 0.014 | 0.034 / 0.025 / 0.014 | closed |
| isc-s4 | 15235 | s4-05 (scientific job) | 7720 | 80 | 410 | 0.040 / 0.031 / 0.015 | 0.036 / 0.029 / 0.015 | closed |
| noaa-rf913 | 15149 | worker-fetch (fixed control) | 6650 | 70 | 340 | 0.035 / 0.027 / 0.012 | 0.031 / 0.025 / 0.013 | partial |
| noaa-rf913 | 15150 | login-fetch (fixed control) | 6930 | 100 | 380 | 0.036 / 0.039 / 0.014 | 0.033 / 0.036 / 0.014 | partial |
| noaa-rf914 | 15151 | worker-fetch (fixed control) | 7240 | 90 | 390 | 0.038 / 0.035 / 0.014 | 0.034 / 0.032 / 0.015 | partial |
| noaa-rf914 | 15152 | login-fetch (fixed control) | 6680 | 80 | 320 | 0.035 / 0.031 / 0.012 | 0.032 / 0.029 / 0.012 | partial |
| traj-t001 | 14894 | a-inline (fixed control) | 5910 | 120 | 210 | 0.031 / 0.047 / 0.008 | 0.028 / 0.043 / 0.008 | closed |
| traj-t001 | 14895 | a-deferred (fixed control) | 10400 | 140 | 250 | 0.054 / 0.055 / 0.009 | 0.049 / 0.050 / 0.009 | closed |
| traj-t001 | 14896 | a-deferred (fixed control) | 5900 | 110 | 220 | 0.031 / 0.043 / 0.008 | 0.028 / 0.040 / 0.008 | closed |
| traj-t001 | 14897 | b-deferred (fixed control) | 6390 | 120 | 250 | 0.033 / 0.047 / 0.009 | 0.030 / 0.043 / 0.009 | closed |
| traj-t001 | 14898 | b-deferred (fixed control) | 6870 | 100 | 200 | 0.036 / 0.039 / 0.007 | 0.032 / 0.036 / 0.007 | closed |
| traj-t001 | 14899 | c-deferred (fixed control) | 6180 | 110 | 190 | 0.032 / 0.043 / 0.007 | 0.029 / 0.040 / 0.007 | closed |
| traj-t001 | 14900 | c-deferred (fixed control) | 6530 | 100 | 220 | 0.034 / 0.039 / 0.008 | 0.031 / 0.036 / 0.008 | closed |
| traj-t001 | 14901 | d-deferred (fixed control) | 6200 | 160 | 250 | 0.032 / 0.063 / 0.009 | 0.029 / 0.058 / 0.009 | closed |
| traj-t001 | 14902 | d-deferred (fixed control) | 5890 | 110 | 200 | 0.031 / 0.043 / 0.007 | 0.028 / 0.040 / 0.007 | closed |
| ens-e912 | 15157 | a-grouped (fixed control) | 2950 | 30 | 170 | 0.015 / 0.012 / 0.006 | 0.014 / 0.011 / 0.006 | closed |
| ens-e912 | 15158 | a-split (fixed control) | 3620 | 40 | 170 | 0.019 / 0.016 / 0.006 | 0.017 / 0.014 / 0.006 | closed |
| ens-e912 | 15159 | a-split (fixed control) | 3160 | 50 | 140 | 0.017 / 0.020 / 0.005 | 0.015 / 0.018 / 0.005 | closed |
| ens-e912 | 15160 | b-grouped (fixed control) | 3360 | 40 | 160 | 0.018 / 0.016 / 0.006 | 0.016 / 0.014 / 0.006 | closed |
| ens-e912 | 15161 | c-staged (fixed control) | 3060 | 50 | 130 | 0.016 / 0.020 / 0.005 | 0.014 / 0.018 / 0.005 | closed |
| ens-e912 | 15162 | d-staged (fixed control) | 3310 | 40 | 160 | 0.017 / 0.016 / 0.006 | 0.016 / 0.014 / 0.006 | closed |
| ens-e912 | 15163 | a-staged (fixed control) | 3280 | 40 | 160 | 0.017 / 0.016 / 0.006 | 0.015 / 0.014 / 0.006 | closed |
| ens-e912 | 15164 | b-staged (fixed control) | 4180 | 50 | 180 | 0.022 / 0.020 / 0.007 | 0.020 / 0.018 / 0.007 | closed |
| ens-e912 | 15165 | a-archive (fixed control) | 3190 | 50 | 170 | 0.017 / 0.020 / 0.006 | 0.015 / 0.018 / 0.006 | closed |
| ens-e912 | 15166 | b-archive (fixed control) | 3280 | 40 | 160 | 0.017 / 0.016 / 0.006 | 0.015 / 0.014 / 0.006 | closed |
| ens-e912 | 15167 | c-archive (fixed control) | 3310 | 40 | 160 | 0.017 / 0.016 / 0.006 | 0.016 / 0.014 / 0.006 | closed |
| ens-e912 | 15168 | d-archive (fixed control) | 3330 | 40 | 160 | 0.017 / 0.016 / 0.006 | 0.016 / 0.014 / 0.006 | closed |

SPANK rank-entry records anchor native process lifetimes, including rank wrappers, container startup and descendants. Login orchestration and work outside those lifetimes have separate attribution. Counts on hosts with missing delivery terminals remain observed lower bounds. Empty channels with complete source evidence can support a measured zero. The per-host compressed JSON preserves all nonempty bins, membership, operation counts and source digests.

S3 includes both the Stage C and Stage D five-chain series. Its earlier pre-submission diagnostic had no application job. Fixed scientific controls include RF913, RF914, T001 and E912 with all their submitted fixed routes and retained failures.
