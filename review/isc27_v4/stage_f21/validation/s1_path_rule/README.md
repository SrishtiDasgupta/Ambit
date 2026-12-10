# S1 offline Q1 replay with a generous V4 path rule

The path rule correctly identified all ten substitutions in the five cache-to-disk jobs. In the five main S1 jobs the fallbacks supplied bytes in memory, and V4 saw no successful open of a substitute file for those dates.

| Cohort | Run / job | Frozen V4 correct / 8 | V4 + path correct / 8 | Frozen V4 whole job | V4 + path whole job |
|---|---|---:|---:|---|---|
| Main S1 (F2) | [s1-01 / 15547](s1-01.json) | 6 | 6 | wrong | wrong |
| Main S1 (F2) | [s1-02 / 15548](s1-02.json) | 6 | 6 | wrong | wrong |
| Main S1 (F2) | [s1-03 / 15549](s1-03.json) | 6 | 6 | wrong | wrong |
| Main S1 (F2) | [s1-04 / 15550](s1-04.json) | 6 | 6 | wrong | wrong |
| Main S1 (F2) | [s1-05 / 15551](s1-05.json) | 6 | 6 | wrong | wrong |
| Cache to disk (F2.1) | [s1-01-disk / 16515](s1-01-disk.json) | 6 | 8 | wrong | correct |
| Cache to disk (F2.1) | [s1-02-disk / 16516](s1-02-disk.json) | 6 | 8 | wrong | correct |
| Cache to disk (F2.1) | [s1-03-disk / 16517](s1-03-disk.json) | 6 | 8 | wrong | correct |
| Cache to disk (F2.1) | [s1-04-disk / 16518](s1-04-disk.json) | 6 | 8 | wrong | correct |
| Cache to disk (F2.1) | [s1-05-disk / 16519](s1-05-disk.json) | 6 | 8 | wrong | correct |

## Rule and scoring

For each declared date, start from its frozen V4 answer. In the frozen V4 projection, select successful application opens by the assigned job, step and rank. Match the declared daily input by its exact filename. If any matching path lies outside the declared staged directory `/job-inputs`, answer **not staged / substituted**. Without such an open, keep the frozen answer. Two opens of the same cache file count as one input. Each linked JSON includes the declared path, matching V4-visible paths and record IDs, independent expected origin, frozen answers, and new answer for every rank/date.

For the staged-versus-substituted decision, the new answer earns full credit on a known archive fallback. Path evidence alone does not identify the archive as the provider. The frozen whole-job score requires all eight inputs to be correct. In every cache run the rule changed May 3 and May 7 (ranks 2 and 6). In main S1 both fallbacks retained the frozen declared-staged answer.

## Other frozen views

The following counts apply separately to each five-run cohort. They are the original Q1 outcomes copied from the frozen answer tables.

| View | Correct inputs | Wrong inputs | Unknown inputs | Whole-job outcomes |
|---|---:|---:|---:|---|
| V1 | 30 | 10 | 0 | 5 wrong |
| V2 | 0 | 0 | 40 | 5 unknown |
| V3 | 0 | 0 | 40 | 5 unknown |
| AMBIT | 40 | 0 | 0 | 5 correct |

[Main S1 frozen answers](../../../stage_f2/answers.json) · [Cache-to-disk validation](../README.md)
