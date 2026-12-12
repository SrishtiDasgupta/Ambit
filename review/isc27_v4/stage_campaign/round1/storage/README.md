# Round 1 login storage recovery

Twelve closed AMBIT qualification staging directories were copied from login to a private, root-owned directory on shared storage. Each copy was compared with its source using rsync checksum, ownership, permissions, hard-link, ACL and extended-attribute checks before the old directory was replaced with a link to the verified copy. The files remain reachable by the operator at the original paths. The archive is /nfshome/ambit-closed-login-staging-20261212. The source selection required a completed qualification report, idle campaign queue and idle observer.

Available login space increased from 2,081,710,080 to 2,563,735,552 bytes. The next scheduled preflight checked the full 19-host inventory before claiming the preserved plain NOAA slot. A storage gate failure now ends the preflight on all hosts so later worker setup cannot run without the login fixture. [Inventory](inventory.log), [verified relocations](relocate.log), [archiver](relocate.py).
