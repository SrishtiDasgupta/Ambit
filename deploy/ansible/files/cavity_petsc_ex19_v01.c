/* Carry PETSc's ex19 solution between jobs in distributed natural order.
 * The differential equations and the cold initial guess are upstream ex19.
 */
#define main AmbitUpstreamMain
#include "ex19.c"
#undef main

#include <stdlib.h>

static PetscErrorCode Viewer(MPI_Comm comm, const char *path, PetscFileMode mode, PetscViewer *viewer)
{
  PetscFunctionBeginUser;
  PetscCall(PetscViewerCreate(comm, viewer));
  PetscCall(PetscViewerSetType(*viewer, PETSCVIEWERBINARY));
  PetscCall(PetscViewerFileSetMode(*viewer, mode));
  PetscCall(PetscViewerBinarySetUseMPIIO(*viewer, PETSC_TRUE));
  PetscCall(PetscViewerBinarySetSkipInfo(*viewer, PETSC_TRUE));
  PetscCall(PetscViewerFileSetName(*viewer, path));
  PetscFunctionReturn(PETSC_SUCCESS);
}

static PetscErrorCode SaveNatural(DM da, Vec field, const char *path)
{
  Vec         natural;
  PetscViewer viewer;
  MPI_Comm    comm = PetscObjectComm((PetscObject)da);

  PetscFunctionBeginUser;
  PetscCall(DMDACreateNaturalVector(da, &natural));
  PetscCall(DMDAGlobalToNaturalBegin(da, field, INSERT_VALUES, natural));
  PetscCall(DMDAGlobalToNaturalEnd(da, field, INSERT_VALUES, natural));
  PetscCall(Viewer(comm, path, FILE_MODE_WRITE, &viewer));
  PetscCall(VecView(natural, viewer));
  PetscCall(PetscViewerDestroy(&viewer));
  PetscCall(VecDestroy(&natural));
  PetscFunctionReturn(PETSC_SUCCESS);
}

static PetscErrorCode LoadGuess(DM fine, Vec field, PetscInt grid, const char *path)
{
  MPI_Comm    comm = PetscObjectComm((PetscObject)fine);
  DM          coarse;
  Vec         natural, global;
  PetscViewer viewer;
  Mat         interpolate;
  PetscInt    nx, ny;

  PetscFunctionBeginUser;
  PetscCall(DMCoarsen(fine, comm, &coarse));
  PetscCall(DMDAGetInfo(coarse, NULL, &nx, &ny, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL));
  PetscCheck(nx == grid && ny == grid, comm, PETSC_ERR_ARG_SIZ, "Warm input grid must be the adjacent coarser grid");
  PetscCall(DMDACreateNaturalVector(coarse, &natural));
  PetscCall(Viewer(comm, path, FILE_MODE_READ, &viewer));
  PetscCall(VecLoad(natural, viewer));
  PetscCall(PetscViewerDestroy(&viewer));
  PetscCall(DMCreateGlobalVector(coarse, &global));
  PetscCall(DMDANaturalToGlobalBegin(coarse, natural, INSERT_VALUES, global));
  PetscCall(DMDANaturalToGlobalEnd(coarse, natural, INSERT_VALUES, global));
  PetscCall(DMCreateInterpolation(coarse, fine, &interpolate, NULL));
  PetscCall(MatInterpolate(interpolate, global, field));
  PetscCall(MatDestroy(&interpolate));
  PetscCall(VecDestroy(&global));
  PetscCall(VecDestroy(&natural));
  PetscCall(DMDestroy(&coarse));
  PetscFunctionReturn(PETSC_SUCCESS);
}

int main(int argc, char **argv)
{
  MPI_Comm            comm;
  PetscMPIInt         rank, ranks, sum;
  PetscInt            grid = 0, seed_grid = 0, its, linear_its;
  PetscBool           warm, preflight, explicit_lid;
  char                seed[PETSC_MAX_PATH_LEN];
  const char         *job, *step;
  AppCtx              user = {0};
  DM                  da;
  SNES                snes;
  SNESConvergedReason reason;
  Vec                 field, residual;
  PetscReal           initial_norm, final_norm;
  PetscLogDouble      t0, t1, initialization_s, solver_s, output_s;
  FILE               *metadata;

  PetscFunctionBeginUser;
  PetscCall(PetscInitialize(&argc, &argv, NULL, help));
  comm = PETSC_COMM_WORLD;
  PetscCallMPI(MPI_Comm_rank(comm, &rank));
  PetscCallMPI(MPI_Comm_size(comm, &ranks));
  PetscCall(PetscOptionsHasName(NULL, NULL, "-ambit_preflight", &preflight));
  PetscCheck(ranks == 8, comm, PETSC_ERR_ARG_SIZ, "Expected eight MPI ranks in this allocation");
  if (preflight) {
    PetscCallMPI(MPI_Allreduce(&rank, &sum, 1, MPI_INT, MPI_SUM, comm));
    PetscCheck(sum == 28, comm, PETSC_ERR_PLIB, "MPI preflight sum disagrees with rank count");
    PetscCall(PetscPrintf(comm, "AMBIT_MPI_PREFLIGHT ranks=8 rank_sum=28\n"));
    PetscCall(PetscFinalize());
    return 0;
  }
  job  = getenv("SLURM_JOB_ID");
  step = getenv("SLURM_STEP_ID");
  PetscCheck(job && step, comm, PETSC_ERR_ARG_WRONG, "Missing Slurm job or step identity");
  PetscCall(PetscOptionsGetInt(NULL, NULL, "-ambit_grid", &grid, NULL));
  PetscCall(PetscOptionsGetString(NULL, NULL, "-ambit_seed", seed, sizeof(seed), &warm));
  PetscCall(PetscOptionsGetInt(NULL, NULL, "-ambit_seed_grid", &seed_grid, NULL));
  PetscCheck(grid >= 17 && grid <= 513 && ((grid - 1) & (grid - 2)) == 0, comm, PETSC_ERR_ARG_SIZ, "Invalid fixed grid");
  PetscCheck(warm ? (grid == 2 * seed_grid - 1) : seed_grid == 0, comm, PETSC_ERR_ARG_SIZ, "Invalid warm start arguments");
  PetscCall(PetscOptionsGetReal(NULL, NULL, "-lidvelocity", &user.lidvelocity, &explicit_lid));
  PetscCall(PetscOptionsGetReal(NULL, NULL, "-grashof", &user.grashof, NULL));
  PetscCall(PetscOptionsGetReal(NULL, NULL, "-prandtl", &user.prandtl, NULL));
  PetscCheck(explicit_lid && user.lidvelocity == 400.0 && user.grashof == 0.0 && user.prandtl == 1.0,
             comm, PETSC_ERR_ARG_WRONG, "Unexpected physical parameters");

  PetscCall(DMDACreate2d(comm, DM_BOUNDARY_NONE, DM_BOUNDARY_NONE, DMDA_STENCIL_STAR, grid, grid,
                        PETSC_DECIDE, PETSC_DECIDE, 4, 1, NULL, NULL, &da));
  PetscCall(DMSetUp(da));
  PetscCall(DMDASetUniformCoordinates(da, 0, 1, 0, 1, 0, 0));
  PetscCall(DMSetApplicationContext(da, &user));
  PetscCall(DMDASNESSetFunctionLocal(da, INSERT_VALUES, (DMDASNESFunctionFn *)FormFunctionLocal, &user));
  PetscCall(SNESCreate(comm, &snes));
  PetscCall(SNESSetDM(snes, da));
  PetscCall(SNESSetNGS(snes, NonlinearGS, &user));
  PetscCall(SNESSetFromOptions(snes));
  PetscCall(DMCreateGlobalVector(da, &field));
  PetscCall(VecDuplicate(field, &residual));

  PetscCallMPI(MPI_Barrier(comm));
  PetscCall(PetscTime(&t0));
  if (warm) PetscCall(LoadGuess(da, field, seed_grid, seed));
  else PetscCall(FormInitialGuess(&user, da, field));
  PetscCallMPI(MPI_Barrier(comm));
  PetscCall(PetscTime(&t1));
  initialization_s = t1 - t0;
  PetscCall(SaveNatural(da, field, "/work/initial.petsc"));
  PetscCall(SNESComputeFunction(snes, field, residual));
  PetscCall(VecNorm(residual, NORM_2, &initial_norm));

  PetscCallMPI(MPI_Barrier(comm));
  PetscCall(PetscTime(&t0));
  PetscCall(SNESSolve(snes, NULL, field));
  PetscCallMPI(MPI_Barrier(comm));
  PetscCall(PetscTime(&t1));
  solver_s = t1 - t0;
  PetscCall(SNESGetIterationNumber(snes, &its));
  PetscCall(SNESGetLinearSolveIterations(snes, &linear_its));
  PetscCall(SNESGetConvergedReason(snes, &reason));
  PetscCall(SNESComputeFunction(snes, field, residual));
  PetscCall(VecNorm(residual, NORM_2, &final_norm));

  PetscCall(PetscTime(&t0));
  PetscCall(SaveNatural(da, field, "/work/solution.petsc"));
  PetscCallMPI(MPI_Barrier(comm));
  PetscCall(PetscTime(&t1));
  output_s = t1 - t0;
  PetscCall(PetscFOpen(comm, "/work/solver.json", "w", &metadata));
  PetscCall(PetscFPrintf(comm, metadata,
                        "{\"job\":\"%s\",\"step\":\"%s\",\"grid\":%" PetscInt_FMT ",\"ranks\":%d,"
                        "\"ordering\":\"x-fast-cell-interleaved\",\"scalar\":\"float64\","
                        "\"fields\":[\"u\",\"v\",\"omega\",\"temperature\"],"
                        "\"lid\":400,\"grashof\":0,\"prandtl\":1,\"source_grid\":%" PetscInt_FMT ","
                        "\"initialization\":\"%s\",\"nonlinear_iterations\":%" PetscInt_FMT ","
                        "\"linear_iterations\":%" PetscInt_FMT ",\"reason_code\":%d,\"reason\":\"%s\","
                        "\"residual_l2\":%.17g,\"initial_residual_l2\":%.17g,\"initialization_seconds\":%.9g,"
                        "\"solver_seconds\":%.9g,\"output_seconds\":%.9g}\n",
                        job, step, grid, (int)ranks, seed_grid, warm ? "warm" : "cold", its, linear_its, (int)reason,
                        SNESConvergedReasons[reason], (double)final_norm, (double)initial_norm, (double)initialization_s,
                        (double)solver_s, (double)output_s));
  PetscCall(PetscFClose(comm, metadata));
  PetscCall(VecDestroy(&residual));
  PetscCall(VecDestroy(&field));
  PetscCall(SNESDestroy(&snes));
  PetscCall(DMDestroy(&da));
  PetscCall(PetscFinalize());
  return 0;
}
