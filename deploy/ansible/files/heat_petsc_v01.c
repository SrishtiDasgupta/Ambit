/* Manufactured steady heat problem for the fixed 65/129-point screen. */
#include <petscdm.h>
#include <petscdmda.h>
#include <petscksp.h>
#include <stdlib.h>

#include "field_io.h"

static PetscReal Forcing(PetscReal x, PetscReal y)
{
  const PetscReal px = PETSC_PI * x, py = PETSC_PI * y;
  const PetscReal sx = PetscSinReal(px), sy = PetscSinReal(py);

  return PetscExpReal(x + y) * (2 * (PETSC_PI * PETSC_PI - 1) * sx * sy
                               - 2 * PETSC_PI * (PetscCosReal(px) * sy + sx * PetscCosReal(py)));
}

static PetscErrorCode Assemble(DM da, PetscInt n, Mat A, Vec rhs)
{
  DMDALocalInfo info;
  PetscScalar **b;
  PetscBool symmetric;
  const PetscReal scale = (PetscReal)(n - 1) * (n - 1);

  PetscFunctionBeginUser;
  PetscCall(DMDAGetLocalInfo(da, &info));
  PetscCall(DMDAVecGetArray(da, rhs, &b));
  for (PetscInt j = info.ys; j < info.ys + info.ym; j++) {
    for (PetscInt i = info.xs; i < info.xs + info.xm; i++) {
      MatStencil row = {.i = i, .j = j};
      MatStencil columns[5] = {row};
      PetscScalar values[5] = {1.0};
      PetscInt count = 1;

      b[j][i] = 0;
      if (i > 0 && i < n - 1 && j > 0 && j < n - 1) {
        const MatStencil neighbor[4] = {{.i = i - 1, .j = j}, {.i = i + 1, .j = j},
                                        {.i = i, .j = j - 1}, {.i = i, .j = j + 1}};
        values[0] = 4 * scale;
        for (PetscInt k = 0; k < 4; k++) {
          const MatStencil p = neighbor[k];

          if (p.i > 0 && p.i < n - 1 && p.j > 0 && p.j < n - 1) {
            columns[count] = p;
            values[count++] = -scale;
          }
        }
        b[j][i] = Forcing((PetscReal)i / (n - 1), (PetscReal)j / (n - 1));
      }
      PetscCall(MatSetValuesStencil(A, 1, &row, count, columns, values, INSERT_VALUES));
    }
  }
  PetscCall(DMDAVecRestoreArray(da, rhs, &b));
  PetscCall(MatAssemblyBegin(A, MAT_FINAL_ASSEMBLY));
  PetscCall(MatAssemblyEnd(A, MAT_FINAL_ASSEMBLY));
  PetscCall(MatIsSymmetric(A, 0, &symmetric));
  PetscCheck(symmetric, PetscObjectComm((PetscObject)A), PETSC_ERR_PLIB, "Heat stencil lost symmetry");
  PetscCall(MatSetOption(A, MAT_SYMMETRIC, PETSC_TRUE));
  PetscCall(MatSetOption(A, MAT_SPD, PETSC_TRUE));
  PetscFunctionReturn(PETSC_SUCCESS);
}

static PetscErrorCode Residual(Mat A, Vec u, Vec rhs, Vec scratch, PetscReal rhs_norm, PetscReal *relative)
{
  PetscReal norm;

  PetscFunctionBeginUser;
  PetscCall(MatMult(A, u, scratch));
  PetscCall(VecAXPY(scratch, -1, rhs));
  PetscCall(VecNorm(scratch, NORM_2, &norm));
  *relative = norm / rhs_norm;
  PetscFunctionReturn(PETSC_SUCCESS);
}

static PetscErrorCode PhaseTime(MPI_Comm comm, PetscLogDouble *value)
{
  PetscFunctionBeginUser;
  PetscCallMPI(MPI_Barrier(comm));
  PetscCall(PetscTime(value));
  PetscFunctionReturn(PETSC_SUCCESS);
}

int main(int argc, char **argv)
{
  MPI_Comm comm;
  PetscMPIInt ranks;
  PetscInt grid = 0, seed_grid = 0, iterations;
  PetscBool warm, guess_nonzero, has_limit, is_cg, is_gamg;
  PetscReal target = 0, rhs_norm, initial_residual, true_residual;
  char seed[PETSC_MAX_PATH_LEN];
  const char *job, *step;
  DM da;
  Mat A;
  Vec solution, rhs, scratch;
  KSP ksp;
  PC pc;
  KSPNormType norm_type;
  KSPConvergedReason reason;
  PetscLogDouble t0, t1, assembly_s, setup_s, solver_s, init_s, load_s = 0, interp_s = 0, output_s;
  FILE *metadata;

  PetscFunctionBeginUser;
  PetscCall(PetscInitialize(&argc, &argv, NULL, NULL));
  comm = PETSC_COMM_WORLD;
  PetscCallMPI(MPI_Comm_size(comm, &ranks));
  job = getenv("SLURM_JOB_ID");
  step = getenv("SLURM_STEP_ID");
  PetscCheck(ranks == 8 && job && step, comm, PETSC_ERR_ARG_WRONG, "Expected eight ranks and Slurm job and step IDs");
  PetscCall(PetscOptionsGetInt(NULL, NULL, "-ambit_grid", &grid, NULL));
  PetscCall(PetscOptionsGetString(NULL, NULL, "-ambit_seed", seed, sizeof(seed), &warm));
  PetscCall(PetscOptionsGetInt(NULL, NULL, "-ambit_seed_grid", &seed_grid, NULL));
  PetscCall(PetscOptionsGetReal(NULL, NULL, "-ambit_residual_relative", &target, &has_limit));
  PetscCheck((grid == 65 || grid == 129) && (warm ? grid == 129 && seed_grid == 65 : seed_grid == 0),
             comm, PETSC_ERR_ARG_WRONG, "Unexpected fixed grid or restart assignment");
  PetscCheck(has_limit && target == 1e-9, comm, PETSC_ERR_ARG_WRONG, "Unexpected true residual target");

  PetscCall(PhaseTime(comm, &t0));
  PetscCall(DMDACreate2d(comm, DM_BOUNDARY_NONE, DM_BOUNDARY_NONE, DMDA_STENCIL_STAR, grid, grid,
                        PETSC_DECIDE, PETSC_DECIDE, 1, 1, NULL, NULL, &da));
  PetscCall(DMSetUp(da));
  PetscCall(DMDASetUniformCoordinates(da, 0, 1, 0, 1, 0, 0));
  PetscCall(DMCreateMatrix(da, &A));
  PetscCall(DMCreateGlobalVector(da, &solution));
  PetscCall(VecDuplicate(solution, &rhs));
  PetscCall(VecDuplicate(solution, &scratch));
  PetscCall(Assemble(da, grid, A, rhs));
  PetscCall(VecNorm(rhs, NORM_2, &rhs_norm));
  PetscCall(PhaseTime(comm, &t1));
  assembly_s = t1 - t0;

  PetscCall(PhaseTime(comm, &t0));
  if (warm) PetscCall(LoadGuess(da, solution, seed_grid, seed, &load_s, &interp_s));
  else PetscCall(VecSet(solution, 0));
  PetscCall(PhaseTime(comm, &t1));
  init_s = t1 - t0;
  PetscCall(SaveNatural(da, solution, "/work/initial.petsc"));
  PetscCall(Residual(A, solution, rhs, scratch, rhs_norm, &initial_residual));

  PetscCall(PhaseTime(comm, &t0));
  PetscCall(KSPCreate(comm, &ksp));
  PetscCall(KSPSetOperators(ksp, A, A));
  PetscCall(KSPSetFromOptions(ksp));
  PetscCall(KSPSetTolerances(ksp, 0, target * rhs_norm, PETSC_CURRENT, PETSC_CURRENT));
  PetscCall(KSPSetInitialGuessNonzero(ksp, warm));
  PetscCall(KSPGetInitialGuessNonzero(ksp, &guess_nonzero));
  PetscCall(KSPGetPC(ksp, &pc));
  PetscCall(KSPGetNormType(ksp, &norm_type));
  PetscCall(PetscObjectTypeCompare((PetscObject)ksp, KSPCG, &is_cg));
  PetscCall(PetscObjectTypeCompare((PetscObject)pc, PCGAMG, &is_gamg));
  PetscCheck(is_cg && is_gamg && norm_type == KSP_NORM_UNPRECONDITIONED && guess_nonzero == warm,
             comm, PETSC_ERR_ARG_WRONG, "Requested solver or initial guess differs from the fixed comparison");
  PetscCall(KSPSetUp(ksp));
  PetscCall(PhaseTime(comm, &t1));
  setup_s = t1 - t0;

  PetscCall(PhaseTime(comm, &t0));
  PetscCall(KSPSolve(ksp, rhs, solution));
  PetscCall(PhaseTime(comm, &t1));
  solver_s = t1 - t0;
  PetscCall(KSPGetIterationNumber(ksp, &iterations));
  PetscCall(KSPGetConvergedReason(ksp, &reason));
  PetscCall(Residual(A, solution, rhs, scratch, rhs_norm, &true_residual));
  PetscCall(KSPView(ksp, PETSC_VIEWER_STDOUT_WORLD));

  PetscCall(PhaseTime(comm, &t0));
  PetscCall(SaveNatural(da, solution, "/work/solution.petsc"));
  PetscCall(PhaseTime(comm, &t1));
  output_s = t1 - t0;
  PetscCall(PetscFOpen(comm, "/work/solver.json", "w", &metadata));
  PetscCall(PetscFPrintf(comm, metadata,
                        "{\"job\":\"%s\",\"step\":\"%s\",\"grid\":%" PetscInt_FMT ",\"ranks\":%d,"
                        "\"ordering\":\"x-fast-natural\",\"scalar\":\"float64\",\"source_grid\":%" PetscInt_FMT ","
                        "\"initialization\":\"%s\",\"initial_guess_nonzero\":%s,"
                        "\"ksp\":\"cg\",\"pc\":\"gamg\",\"norm\":\"unpreconditioned\",\"iterations\":%" PetscInt_FMT ","
                        "\"reason_code\":%d,\"reason\":\"%s\",\"rhs_norm\":%.17g,\"absolute_stop\":%.17g,"
                        "\"initial_relative_residual\":%.17g,\"true_relative_residual\":%.17g,"
                        "\"assembly_seconds\":%.9g,\"setup_seconds\":%.9g,\"solver_seconds\":%.9g,"
                        "\"initialization_seconds\":%.9g,\"seed_load_seconds\":%.9g,\"interpolation_seconds\":%.9g,"
                        "\"solution_write_seconds\":%.9g}\n",
                        job, step, grid, (int)ranks, seed_grid, warm ? "staged-warm" : "zero", guess_nonzero ? "true" : "false",
                        iterations, (int)reason, KSPConvergedReasons[reason], (double)rhs_norm, (double)(target * rhs_norm),
                        (double)initial_residual, (double)true_residual, (double)assembly_s, (double)setup_s, (double)solver_s,
                        (double)init_s, (double)load_s, (double)interp_s, (double)output_s));
  PetscCall(PetscFClose(comm, metadata));
  PetscCall(KSPDestroy(&ksp));
  PetscCall(VecDestroy(&scratch));
  PetscCall(VecDestroy(&rhs));
  PetscCall(VecDestroy(&solution));
  PetscCall(MatDestroy(&A));
  PetscCall(DMDestroy(&da));
  PetscCall(PetscFinalize());
  return 0;
}
