# LAMMPS module correction after multi-step round 1

Loading the LAMMPS module now exports `SLURM_MPI_TYPE=pmi2`. Slurm still has a site-wide default of PMIx. The module takes effect in shells that load it and jobs that inherit the setting. Calling an absolute launcher path in a shell that never loaded the module can still select PMIx.

The control cleared any inherited MPI type, loaded the module inside a batch job, and executed `srun lmp -in control.in`. Slurm job 16944 completed one LAMMPS integration step with two ranks across nodes 1 and 2, exit 0. The comparison and both profile hashes are in the release lock. The module file and site profile were verified on login and nodes 1–4. [Control output](live-control.log) · [Release](release.json)

Round 2 uses the saved order GR4J then LAMMPS and the frozen reader. Only those two slots are released. Preserve multi-lammps-01 under its earlier profile and repeat that logical slot after round 3. The repeat is additional to the scheduled trials. GR4J round 1 counts as a failed agent trial.
