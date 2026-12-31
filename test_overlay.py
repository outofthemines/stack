"""Exercise the planner on a tiny local fixture. No external checkout needed."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import overlay


class OverlayTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / overlay.PREFIX / "layers"
        self.folder.mkdir(parents=True)
        self.rev = overlay.REVISION
        self.tree = b""
        for i in range(10):
            data = f"n = {i}\n".encode()
            name = f"layer_{i}.py"
            (self.folder / name).write_bytes(data)
            sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            self.tree += f"100644 blob {sha}\tpatches/vllm/layers/{name}\0".encode()

    def plan(self, **kwargs):
        with patch("overlay.git", side_effect=[b"\n", self.rev.encode(), self.tree]):
            return overlay.overlay(self.root, **kwargs)

    def test_only_pinned_files(self):
        (self.folder / "extra.py").write_bytes(b"")
        plan = self.plan()
        self.assertEqual(len(plan["mounts"]), 10)
        self.assertTrue(all(m.endswith(".py,readonly") for m in plan["mounts"]))
        self.assertTrue(all("extra.py" not in m for m in plan["mounts"]))
        self.assertEqual(plan["environment"]["VLLM_USE_RUST_FRONTEND"], "0")
        self.assertEqual(self.plan(vision=False)["environment"]["VLLM_USE_RUST_FRONTEND"], "1")

    def test_wrong_revision(self):
        self.rev = "0" * 40
        with self.assertRaisesRegex(ValueError, "revision"):
            self.plan()

    def test_modified_patch(self):
        (self.folder / "layer_0.py").write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "differs"):
            self.plan()

    def test_incomplete(self):
        self.tree = self.tree.split(b"\0")[0]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.plan()

    def test_reject_link_and_traversal(self):
        for bad in (self.tree.replace(b"100644", b"120000"),
                    self.tree.replace(b"/layers/", b"/../")):
            self.tree = bad
            with self.assertRaisesRegex(ValueError, "path or type"):
                self.plan()
