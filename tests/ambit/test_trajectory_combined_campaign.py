import pytest

from src.ambit.study_population import TRAJECTORY_COMBINED_CAMPAIGN, require_paper_blocks


def test_only_the_new_trajectory_series_can_freeze_five_paper_blocks():
    study = {"kind": "paper", "campaign": TRAJECTORY_COMBINED_CAMPAIGN,
             "workflow": "lammps-lj-pair-histogram/v1", "blocks": [{}] * 5}
    require_paper_blocks(study)
    with pytest.raises(ValueError, match="ten"):
        require_paper_blocks(dict(study, campaign="isc-policy-release-v1"))
    with pytest.raises(ValueError, match="five"):
        require_paper_blocks(dict(study, blocks=[{}] * 10))
    with pytest.raises(ValueError, match="ten"):
        require_paper_blocks(dict(study, workflow="heat"))
