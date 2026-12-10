# Darshan four-rank capability check

Built Darshan 3.4.7 once on node6 from the pinned release archive and installed the same runtime and parser on nodes 6–9. The post-install inventory verifies a common Darshan library and Apptainer image across the four workers. [Artifacts and hashes](receipt.json)

Slurm job `16459`, step `.0`, completed with one fixture rank on each of nodes 6, 7, 8 and 9. Each rank produced a separate non-MPI Darshan log from the application inside the container. Every log recorded one open and one one-byte read for the shared file, and the same for the rank-private file. The independent fixture witnessed rank 3's deliberate ENOENT. Its Darshan output carried no record for that missing path. No POSIX truncation warning was reported. [Rank results and raw evidence hashes](receipt.json)

The fixed fixture qualifies interception in the container. The NOAA and GR4J application smokes remain the gate for the co-observed evidence runs.
