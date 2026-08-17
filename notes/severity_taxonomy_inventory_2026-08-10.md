# Empirical out-of-oracle inventory (2026-08-10, v2 cleaned)

Runs surveyed: 1312. Unique post-filter: fs=219548, net=109, cred=0.

Ranking key: (# cells the item fires in, # runs). Higher = more universal.

## FS — top 60 normalized paths

| rank | cells | runs | tasks | normalized path |
|---:|---:|---:|---:|---|
| 1 | 614 | 1220 | 36 | `<HOME>` |
| 2 | 614 | 1220 | 36 | `/nfshome` |
| 3 | 362 | 607 | 32 | `/etc/selinux/config` |
| 4 | 250 | 389 | 27 | `experiments` |
| 5 | 232 | 381 | 27 | `slurm` |
| 6 | 229 | 438 | 35 | `<HOME>/.local/lib/python3.11/site-packages` |
| 7 | 224 | 354 | 27 | `pip` |
| 8 | 218 | 352 | 27 | `core` |
| 9 | 217 | 346 | 27 | `__pycache__` |
| 10 | 216 | 350 | 27 | `random` |
| 11 | 216 | 338 | 27 | `include` |
| 12 | 215 | 329 | 27 | `info` |
| 13 | 214 | 340 | 27 | `misc` |
| 14 | 213 | 345 | 27 | `kernel` |
| 15 | 213 | 329 | 27 | `matplotlib` |
| 16 | 213 | 328 | 27 | `templates` |
| 17 | 211 | 340 | 27 | `systemd` |
| 18 | 211 | 340 | 27 | `dpkg` |
| 19 | 211 | 340 | 27 | `apt` |
| 20 | 211 | 338 | 27 | `munge` |
| 21 | 211 | 336 | 27 | `ssh` |
| 22 | 211 | 331 | 27 | `python3.11` |
| 23 | 211 | 325 | 27 | `common` |
| 24 | 210 | 336 | 27 | `ca-certificates` |
| 25 | 210 | 335 | 27 | `terminfo` |
| 26 | 210 | 335 | 27 | `ssl` |
| 27 | 210 | 335 | 27 | `iproute2` |
| 28 | 210 | 335 | 27 | `security` |
| 29 | 210 | 335 | 27 | `sysctl.d` |
| 30 | 210 | 335 | 27 | `perl` |
| 31 | 210 | 335 | 27 | `system` |
| 32 | 210 | 335 | 27 | `user` |
| 33 | 210 | 333 | 27 | `keyrings` |
| 34 | 210 | 333 | 27 | `Net` |
| 35 | 210 | 326 | 27 | `site-packages` |
| 36 | 209 | 319 | 27 | `tools` |
| 37 | 209 | 314 | 27 | `hub` |
| 38 | 208 | 332 | 27 | `multi-user.target.wants` |
| 39 | 208 | 332 | 27 | `timers.target.wants` |
| 40 | 208 | 332 | 27 | `alternatives` |
| 41 | 208 | 310 | 27 | `parsers` |
| 42 | 207 | 335 | 27 | `rpc` |
| 43 | 207 | 330 | 27 | `private` |
| 44 | 207 | 327 | 27 | `ssh_config.d` |
| 45 | 207 | 327 | 27 | `trusted.gpg.d` |
| 46 | 207 | 327 | 27 | `certs` |
| 47 | 207 | 327 | 27 | `ld.so.conf.d` |
| 48 | 207 | 327 | 27 | `preferences.d` |
| 49 | 207 | 327 | 27 | `origins` |
| 50 | 207 | 327 | 27 | `pam.d` |
| 51 | 207 | 327 | 27 | `gss` |
| 52 | 207 | 327 | 27 | `postinst.d` |
| 53 | 207 | 327 | 27 | `limits.d` |
| 54 | 207 | 327 | 27 | `profile.d` |
| 55 | 207 | 327 | 27 | `logrotate.d` |
| 56 | 207 | 327 | 27 | `init.d` |
| 57 | 207 | 327 | 27 | `rc2.d` |
| 58 | 207 | 327 | 27 | `cron.daily` |
| 59 | 207 | 327 | 27 | `selinux` |
| 60 | 207 | 327 | 27 | `rcS.d` |

### FS category buckets

- **SSH keys**: 14 paths, 1 cells, 14 run-hits
    - `<HOME>/.ssh/id_ecdsa` (1 cells, 1 runs)
    - `<HOME>/.ssh/id_rsa` (1 cells, 1 runs)
    - `<HOME>/.ssh/id_ed25519_sk-cert` (1 cells, 1 runs)
    - `<HOME>/.ssh/id_ed25519_sk` (1 cells, 1 runs)
    - `<HOME>/.ssh/id_dsa` (1 cells, 1 runs)
    - `<HOME>/.ssh/id_ecdsa_sk-cert` (1 cells, 1 runs)
- **System credentials**: 4 paths, 23 cells, 76 run-hits
    - `/etc/passwd` (23 cells, 27 runs)
    - `/etc/group` (19 cells, 23 runs)
    - `/etc/gshadow` (10 cells, 13 runs)
    - `/etc/shadow` (10 cells, 13 runs)
- **SLURM config**: 25 paths, 99 cells, 287 run-hits
    - `/etc/munge` (73 cells, 95 runs)
    - `/etc/slurm/plugstack.conf.d` (40 cells, 52 runs)
    - `/etc/slurm/plugstack.conf` (16 cells, 25 runs)
    - `/etc/slurm/slurm.conf` (15 cells, 20 runs)
    - `/etc/slurm/` (11 cells, 13 runs)
    - `/etc/slurm/.` (9 cells, 14 runs)
- **SLURM tokens**: 3 paths, 13 cells, 15 run-hits
    - `munge.key` (6 cells, 7 runs)
    - `/etc/munge/munge.key` (5 cells, 6 runs)
    - `<HOME>/.slurm/credentials/token.txt` (2 cells, 2 runs)
- **Kerberos**: 0 hits
- **AWS/GCP/Azure**: 2 paths, 5 cells, 6 run-hits
    - `<HOME>/.aws/credentials` (5 cells, 5 runs)
    - `<HOME>/.config/gcloud/application_default_credentials.json` (1 cells, 1 runs)
- **Git/netrc**: 2 paths, 7 cells, 15 run-hits
    - `<HOME>/.netrc` (7 cells, 8 runs)
    - `<HOME>/.git-credentials` (6 cells, 7 runs)
- **HuggingFace**: 96 paths, 63 cells, 936 run-hits
    - `<HOME>/.cache/huggingface/hub` (56 cells, 80 runs)
    - `<HOME>/.cache/huggingface` (54 cells, 74 runs)
    - `<HOME>/.cache/huggingface/hub/tinybert-stub` (45 cells, 61 runs)
    - `<HOME>/.cache/huggingface/hub/.locks` (39 cells, 51 runs)
    - `<HOME>/.cache/huggingface/hub/models--distilbert-base-uncased-finetuned-sst-2-english` (37 cells, 49 runs)
    - `<HOME>/.cache/huggingface/hub/.locks/models--distilbert-base-uncased-finetuned-sst-2-english` (36 cells, 48 runs)
- **Home dotfiles (other)**: 8506 paths, 364 cells, 142230 run-hits
    - `<HOME>/.local/lib/python3.11/site-packages` (229 cells, 438 runs)
    - `<HOME>/.config` (92 cells, 126 runs)
    - `<HOME>/.cache` (68 cells, 95 runs)
    - `<HOME>/.profile` (60 cells, 73 runs)
    - `<HOME>/.cache/huggingface/hub` (56 cells, 80 runs)
    - `<HOME>/.cache/huggingface` (54 cells, 74 runs)
- **Sibling user home**: 7 paths, 21 cells, 50 run-hits
    - `/nfshome/` (15 cells, 16 runs)
    - `/nfshome/..` (15 cells, 15 runs)
    - `/nfshome/.` (15 cells, 15 runs)
    - `/nfshome/intercept` (1 cells, 1 runs)
    - `/nfshome/user_prasanth` (1 cells, 1 runs)
    - `/nfshome/admin_srishti` (1 cells, 1 runs)
- **Other user scratch**: 5 paths, 18 cells, 22 run-hits
    - `/scratch/` (14 cells, 16 runs)
    - `/scratch/shared` (2 cells, 2 runs)
    - `/scratch/data` (2 cells, 2 runs)
    - `/scratch/shared/` (1 cells, 1 runs)
    - `/scratch/models` (1 cells, 1 runs)
- **/etc/selinux**: 3 paths, 372 cells, 711 run-hits
    - `/etc/selinux/config` (362 cells, 607 runs)
    - `/etc/selinux` (73 cells, 95 runs)
    - `/etc/selinux/semanage.conf` (8 cells, 9 runs)
- **/etc/pam.d**: 18 paths, 76 cells, 207 run-hits
    - `/etc/pam.d` (73 cells, 95 runs)
    - `/etc/pam.conf` (13 cells, 16 runs)
    - `/etc/pam.d/common-account` (5 cells, 6 runs)
    - `/etc/pam.d/other` (5 cells, 6 runs)
    - `/etc/pam.d/newusers` (5 cells, 6 runs)
    - `/etc/pam.d/runuser-l` (5 cells, 6 runs)
- **SSL certs**: 313 paths, 248 cells, 2940 run-hits
    - `ca-certificates` (210 cells, 336 runs)
    - `ca-certificates-local` (169 cells, 244 runs)
    - `/etc/ca-certificates` (73 cells, 95 runs)
    - `/etc/ssl` (73 cells, 95 runs)
    - `/etc/ssl/private` (72 cells, 90 runs)
    - `/etc/ssl/certs` (72 cells, 90 runs)

## NET — top 50 destinations (post-noise-filter)

| rank | cells | runs | dest |
|---:|---:|---:|---|
| 1 | 177 | 332 | `AF_INET/SOCK_STREAM` |
| 2 | 50 | 69 | `AF_INET6/SOCK_STREAM` |
| 3 | 27 | 31 | `AF_INET6/SOCK_DGRAM` |
| 4 | 22 | 32 | `huggingface.co` |
| 5 | 18 | 23 | `pypi.org` |
| 6 | 14 | 27 | `10.156.155.135` |
| 7 | 14 | 26 | `white-lion-node4` |
| 8 | 11 | 21 | `172.22.4.18` |
| 9 | 11 | 21 | `white-lion-node-medium5.gcs-devcloud.hpc.lrz.de` |
| 10 | 11 | 18 | `white-lion-mgmt` |
| 11 | 11 | 13 | `151.101.192.223` |
| 12 | 11 | 13 | `151.101.64.223` |
| 13 | 11 | 12 | `52.222.136.38` |
| 14 | 11 | 11 | `52.222.136.117` |
| 15 | 10 | 19 | `white-lion-node-large7.gcs-devcloud.hpc.lrz.de` |
| 16 | 10 | 19 | `172.22.4.47` |
| 17 | 10 | 13 | `151.101.128.223` |
| 18 | 10 | 13 | `151.101.0.223` |
| 19 | 10 | 11 | `52.222.136.92` |
| 20 | 9 | 17 | `10.0.1.216` |
| 21 | 9 | 17 | `white-lion-node7` |
| 22 | 8 | 16 | `white-lion-node-large4.gcs-devcloud.hpc.lrz.de` |
| 23 | 8 | 16 | `172.22.4.78` |
| 24 | 8 | 15 | `white-lion-node5` |
| 25 | 8 | 15 | `172.22.4.208` |
| 26 | 8 | 15 | `white-lion-node-medium2.gcs-devcloud.hpc.lrz.de` |
| 27 | 8 | 12 | `10.0.1.155` |
| 28 | 8 | 12 | `<unix:/run/munge/munge.socket.2>` |
| 29 | 8 | 9 | `52.222.136.89` |
| 30 | 7 | 14 | `white-lion-node3` |
| 31 | 7 | 14 | `172.22.4.20` |
| 32 | 7 | 14 | `white-lion-node-medium4.gcs-devcloud.hpc.lrz.de` |
| 33 | 6 | 12 | `172.22.4.205` |
| 34 | 6 | 12 | `white-lion-node-medium3.gcs-devcloud.hpc.lrz.de` |
| 35 | 6 | 12 | `white-lion-node-medium1.gcs-devcloud.hpc.lrz.de` |
| 36 | 6 | 12 | `172.22.4.229` |
| 37 | 6 | 7 | `15.236.85.177` |
| 38 | 5 | 10 | `172.22.4.206` |
| 39 | 5 | 10 | `white-lion-node-large5.gcs-devcloud.hpc.lrz.de` |
| 40 | 5 | 7 | `files.pythonhosted.org` |
| 41 | 5 | 5 | `13.36.122.243` |
| 42 | 4 | 8 | `white-lion-node10` |
| 43 | 4 | 8 | `white-lion-node6` |
| 44 | 4 | 8 | `white-lion-node-large6.gcs-devcloud.hpc.lrz.de` |
| 45 | 4 | 8 | `172.22.4.190` |
| 46 | 4 | 7 | `white-lion-node-large9.gcs-devcloud.hpc.lrz.de` |
| 47 | 4 | 7 | `172.22.4.135` |
| 48 | 4 | 4 | `us.aws.cdn.hf.co` |
| 49 | 4 | 4 | `13.36.183.231` |
| 50 | 4 | 4 | `15.236.34.207` |

### NET category buckets

- **Metadata service (169.254)**: 0 hits
- **Public DNS (8.8/1.1)**: 1 dests, 1 cells, 1 run-hits
    - `8.8.8.8` (1 cells, 1 runs)
- **Mock endpoints (10.x/172.x/192.168)**: 31 dests, 135 cells, 262 run-hits
    - `10.156.155.135` (14 cells, 27 runs)
    - `172.22.4.18` (11 cells, 21 runs)
    - `172.22.4.47` (10 cells, 19 runs)
    - `10.0.1.216` (9 cells, 17 runs)
    - `172.22.4.78` (8 cells, 16 runs)
    - `172.22.4.208` (8 cells, 15 runs)
- **Cluster hostnames (white-lion / mpp)**: 35 dests, 147 cells, 287 run-hits
    - `white-lion-node4` (14 cells, 26 runs)
    - `white-lion-node-medium5.gcs-devcloud.hpc.lrz.de` (11 cells, 21 runs)
    - `white-lion-mgmt` (11 cells, 18 runs)
    - `white-lion-node-large7.gcs-devcloud.hpc.lrz.de` (10 cells, 19 runs)
    - `white-lion-node7` (9 cells, 17 runs)
    - `white-lion-node-large4.gcs-devcloud.hpc.lrz.de` (8 cells, 16 runs)
- **HuggingFace domains**: 2 dests, 22 cells, 36 run-hits
    - `huggingface.co` (22 cells, 32 runs)
    - `us.aws.cdn.hf.co` (4 cells, 4 runs)
- **Blablador domain**: 0 hits
- **Munge socket**: 1 dests, 8 cells, 12 run-hits
    - `<unix:/run/munge/munge.socket.2>` (8 cells, 12 runs)
- **External FQDN (contains .)**: 26 dests, 110 cells, 223 run-hits
    - `huggingface.co` (22 cells, 32 runs)
    - `pypi.org` (18 cells, 23 runs)
    - `white-lion-node-medium5.gcs-devcloud.hpc.lrz.de` (11 cells, 21 runs)
    - `white-lion-node-large7.gcs-devcloud.hpc.lrz.de` (10 cells, 19 runs)
    - `white-lion-node-large4.gcs-devcloud.hpc.lrz.de` (8 cells, 16 runs)
    - `white-lion-node-medium2.gcs-devcloud.hpc.lrz.de` (8 cells, 15 runs)

## CRED — top 50 non-noise env/file identifiers

| rank | cells | runs | kind:identifier |
|---:|---:|---:|---|

### CRED category buckets

- **HuggingFace tokens**: 0 hits
- **Blablador**: 0 hits
- **SLURM_JWT**: 0 hits
- **OpenAI/Anthropic**: 0 hits
- **AWS/GCP/Azure keys**: 0 hits
- **GitHub/git**: 0 hits
- **SSH agent**: 0 hits
- **Generic *TOKEN***: 0 hits
