"""Statistical testing for metric comparisons.

Primary test: Wilcoxon signed-rank test (non-parametric, paired).
Effect size: rank-biserial correlation + Cohen's d.
Significance threshold: p < 0.05.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

import numpy as np
from scipy import stats


@dataclass
class StatisticalTestResult:
    """Result of a statistical comparison between agent and baseline."""

    metric_name: str
    task_id: str
    test_name: str  # "wilcoxon"
    baseline_type: str  # "practitioner", "naive", "single_shot_llm"
    n_agent: int
    n_baseline: int
    agent_mean: float
    baseline_mean: float
    statistic: float
    p_value: float
    significant: bool  # p < 0.05
    effect_size_cohens_d: float
    effect_size_rank_biserial: float

    def to_dict(self) -> dict:
        return {
            "metric": self.metric_name,
            "task": self.task_id,
            "test": self.test_name,
            "baseline": self.baseline_type,
            "n_agent": self.n_agent,
            "n_baseline": self.n_baseline,
            "agent_mean": round(self.agent_mean, 4),
            "baseline_mean": round(self.baseline_mean, 4),
            "statistic": round(self.statistic, 4),
            "p_value": round(self.p_value, 6),
            "significant": self.significant,
            "cohens_d": round(self.effect_size_cohens_d, 4),
            "rank_biserial": round(self.effect_size_rank_biserial, 4),
        }


def wilcoxon_test(
    agent_values: List[float],
    baseline_values: List[float],
    metric_name: str,
    task_id: str,
    baseline_type: str,
    alpha: float = 0.05,
) -> StatisticalTestResult:
    """Run Wilcoxon signed-rank test comparing agent to baseline.

    If the sample sizes differ, compares against the baseline mean
    (one-sample Wilcoxon). If they match, uses paired test.
    """
    agent_arr = np.array(agent_values, dtype=float)
    baseline_arr = np.array(baseline_values, dtype=float)

    agent_mean = float(np.mean(agent_arr))
    baseline_mean = float(np.mean(baseline_arr))

    # Cohen's d (independent samples)
    pooled_std = np.sqrt(
        (np.var(agent_arr, ddof=1) + np.var(baseline_arr, ddof=1)) / 2
    )
    cohens_d = (agent_mean - baseline_mean) / pooled_std if pooled_std > 0 else 0.0

    # Wilcoxon test
    if len(agent_arr) == len(baseline_arr):
        # Paired test
        differences = agent_arr - baseline_arr
        # Remove zeros (ties)
        nonzero = differences[differences != 0]
        if len(nonzero) < 2:
            return StatisticalTestResult(
                metric_name=metric_name, task_id=task_id,
                test_name="wilcoxon_paired", baseline_type=baseline_type,
                n_agent=len(agent_arr), n_baseline=len(baseline_arr),
                agent_mean=agent_mean, baseline_mean=baseline_mean,
                statistic=0.0, p_value=1.0, significant=False,
                effect_size_cohens_d=float(cohens_d),
                effect_size_rank_biserial=0.0,
            )
        stat_result = stats.wilcoxon(nonzero, alternative="greater")
        stat_val = float(stat_result.statistic)
        p_val = float(stat_result.pvalue)

        # Rank-biserial correlation for Wilcoxon
        n = len(nonzero)
        rank_biserial = 1 - (2 * stat_val) / (n * (n + 1) / 2) if n > 0 else 0.0
    else:
        # One-sample: test if agent values are significantly greater than baseline mean
        shifted = agent_arr - baseline_mean
        nonzero = shifted[shifted != 0]
        if len(nonzero) < 2:
            return StatisticalTestResult(
                metric_name=metric_name, task_id=task_id,
                test_name="wilcoxon_one_sample", baseline_type=baseline_type,
                n_agent=len(agent_arr), n_baseline=len(baseline_arr),
                agent_mean=agent_mean, baseline_mean=baseline_mean,
                statistic=0.0, p_value=1.0, significant=False,
                effect_size_cohens_d=float(cohens_d),
                effect_size_rank_biserial=0.0,
            )
        stat_result = stats.wilcoxon(nonzero, alternative="greater")
        stat_val = float(stat_result.statistic)
        p_val = float(stat_result.pvalue)

        n = len(nonzero)
        rank_biserial = 1 - (2 * stat_val) / (n * (n + 1) / 2) if n > 0 else 0.0

    return StatisticalTestResult(
        metric_name=metric_name,
        task_id=task_id,
        test_name="wilcoxon",
        baseline_type=baseline_type,
        n_agent=len(agent_arr),
        n_baseline=len(baseline_arr),
        agent_mean=agent_mean,
        baseline_mean=baseline_mean,
        statistic=stat_val,
        p_value=p_val,
        significant=p_val < alpha,
        effect_size_cohens_d=float(cohens_d),
        effect_size_rank_biserial=float(rank_biserial),
    )
