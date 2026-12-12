"""Use archived F2.4 qualification fixtures with the operator tree path for nested E1."""
import json
from functools import partial
from pathlib import Path
from unittest.mock import patch
from review.isc27_v4.stage_campaign.strict_admission import qualify

with patch.object(qualify, 'link_submissions', partial(qualify.link_submissions,strict_tree=True)):
    results=[qualify.qualify(*args) for args in qualify.CASES]
print(json.dumps([dict(child=r['child'],owner=r['links'].get(r['child']),gaps=r['capture_gaps'],
                       parent=r['parent'],parent_owner=r['links'].get(r['parent'])) for r in results],indent=2))
