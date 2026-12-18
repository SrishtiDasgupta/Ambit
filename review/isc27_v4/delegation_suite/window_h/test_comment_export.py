import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from run import reconciled_comments


class CommentExport(unittest.TestCase):
    def test_controller_only_comment_preserves_empty_accounting_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            token = 'a' * 48
            (root/'comments.json').write_text('{"12": ""}')
            tag = root/'V5-comment'
            tag.mkdir()
            (tag/'issued.json').write_text(json.dumps({token: 'call-A'}))
            (tag/'observations.jsonl').write_bytes(b'')
            with tarfile.open(root/'white-lion-node1-evidence.tar.gz', 'w:gz') as arc:
                data = f'JobId=12 JobName=job\n   Comment=ambit-tag={token}\n'.encode()
                member = tarfile.TarInfo('job-12/scontrol.txt')
                member.size = len(data)
                arc.addfile(member, io.BytesIO(data))
            records = reconciled_comments(root, root)
            self.assertEqual([(r['subject'], r['token']) for r in records], [('12', token)])
            self.assertEqual((tag/'observations.jsonl').read_bytes(), b'')
