from src.ambit.study_heat_ablation import answers, score


def test_scores_false_and_unresolved_separately_and_gives_ordinary_jobs_credit():
    known = {("jobs", "a", "14839"): "COMPLETED", ("seed", "14839", 0): 47,
             ("seed", "14839", 1): 47, ("seed", "14839", 2): 47}
    observed = answers([
        dict(operation="accept", outcome="success", trial="a", job="14839", scheduler_state="COMPLETED"),
        dict(operation="seed-open", outcome="success", job="14839", rank=0, target={"inode": 47}),
        dict(operation="seed-open", outcome="success", job="14839", rank=0, target={"inode": 47}),
        dict(operation="seed-open", outcome="success", job="14839", rank=1, target={"inode": 52}),
    ])
    assert score(known, observed) == {
        "jobs": {"known": 1, "correct": 1, "false": 0, "unresolved": 0, "unsupported": 0},
        "seed": {"known": 3, "correct": 1, "false": 1, "unresolved": 1, "unsupported": 0},
    }
