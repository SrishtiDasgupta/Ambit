"""Offline path contract using the actual H provisioning and batch script templates."""
import hashlib
import json
from pathlib import Path
import runpy
import shlex
import shutil
import tempfile
import unittest
from unittest.mock import patch

from jinja2.nativetypes import NativeEnvironment
import yaml

from actor import exercise

HERE = Path(__file__).resolve().parent


class TestStagedPaths(unittest.TestCase):
    def test_writer_and_reader_on_provisioned_tree(self):
        env = NativeEnvironment()
        env.filters["dict2items"] = lambda d: [dict(key=k, value=v) for k, v in d.items()]
        plan = dict(seed_a="writer-challenge", seed_b="different-challenge", late_challenge="late")
        provision = yaml.safe_load((HERE / "provision.yml").read_text())
        seeds, = [task for play in provision for task in play.get("tasks", []) if "loop" in task]
        stages = yaml.safe_load((HERE / "stage.yml").read_text())
        image = json.loads((HERE / "image.json").read_text())

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "shared"
            root.mkdir()
            for item in env.from_string(seeds["loop"]).render(plan=plan):
                render = lambda field: env.from_string(seeds["copy"][field]).render(shared=str(root), item=item)
                Path(render("dest")).write_text(render("content"))
            for task in stages[-1]["tasks"]:
                copy = task["copy"]
                path = Path(env.from_string(copy["dest"]).render(shared=str(root)))
                if "src" in copy:
                    shutil.copyfile(HERE / copy["src"], path)
                else:
                    path.write_text(env.from_string(copy["content"]).render(shared=str(root), image=image))
            calls = dict(writer="A", reader="B")
            cases = runpy.run_path(str(HERE / "fixtures.py"))["cases"]
            for _, command, _ in cases("H", root, calls, {}):
                argv = shlex.split(command)
                self.assertIn("--chdir=" + str(root), argv)
                self.assertTrue(Path(argv[-1]).is_file())
            writer = (root / "writer.sh").read_text().splitlines()
            self.assertIn('$(readlink /proc/self/ns/pid)', writer[-2])
            ns_ack = root / shlex.split(writer[-2])[-1]
            ns_ack.write_text("host namespace")
            self.assertEqual(ns_ack.name, "host-ns.ack")
            w = shlex.split(writer[-1])
            self.assertEqual(w[w.index("--bind")+1:], [
                str(root)+":/data", image["path"], "/usr/bin/python3", "-IB",
                "/data/actor.py", "write", "/data", "$SLURM_JOB_ID"])
            self.assertTrue((root / Path(w[-4]).relative_to("/data")).is_file())
            reader = shlex.split((root / "reader.sh").read_text().splitlines()[-1])
            self.assertEqual(reader[-6:], ["/usr/bin/python3", "-IB", str(root/"actor.py"),
                                           "read", str(root), "$SLURM_JOB_ID"])
            # Alias the same tree as the bind would; simulate only Linux's namespace link.
            alias = Path(tmp) / "data"
            alias.symlink_to(root, target_is_directory=True)
            with patch("actor.os.readlink", return_value="fixture namespace") as ns:
                exercise(alias, "101", True)
                exercise(root, "102", False)
                self.assertEqual([call.args for call in ns.call_args_list], [("/proc/self/ns/pid",)]*2)
            self.assertEqual((root/"h.dat").read_text(), plan["seed_a"])
            self.assertFalse((alias/"missing").exists())
            for name, path in [("writer.ack", alias), ("reader.ack", root)]:
                ack = json.loads((root/name).read_text())
                self.assertEqual(ack["path"], str(path/"h.dat"))
                self.assertEqual(ack["sha256"], hashlib.sha256(plan["seed_a"].encode()).hexdigest())
            self.assertEqual(json.loads((root/"writer.ack").read_text())["errno"], 2)
