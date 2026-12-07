# Test-only changes

The seven registry tests inject a fixed observation time within the original plans' validity window. The separate expired-selector test continues to use its explicit expired time. All 21 registry tests passed.

The 28 tests identified in Stage F3 are marked `environment_dependent`. The marker identifies the cases and keeps normal collection behavior. All 28 passed with the required host capabilities. The portable suite with the marker excluded recorded 7,337 passed, 143 skipped and 28 deselected. [Verified test selection](test-verification.json)
