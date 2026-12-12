"""图片资源大小写合并的回归测试。"""

import tempfile
import unittest
from pathlib import Path

from lyra.utils import merge_image_tree


class MergeImageTreeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.first = root / "first"
        self.second = root / "second"
        self.output = root / "output"

    def write_asset(self, root, name, content):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def merge_packs(self):
        merge_image_tree(self.first, self.output)
        merge_image_tree(self.second, self.output)

    def test_later_file_replaces_case_variant_and_merges_directories(self):
        self.write_asset(self.first, "Clothes/Shoulder.png", b"old")
        self.write_asset(self.first, "Clothes/keep.png", b"keep")
        self.write_asset(self.second, "clothes/shoulder.png", b"new")
        self.merge_packs()

        directories = list(self.output.iterdir())
        self.assertEqual(len(directories), 1)
        files = {path.name: path.read_bytes() for path in directories[0].iterdir()}
        self.assertEqual(files, {"shoulder.png": b"new", "keep.png": b"keep"})

    def test_later_directory_replaces_file(self):
        self.write_asset(self.first, "Clothes", b"old")
        self.write_asset(self.second, "clothes/shoulder.png", b"new")
        self.merge_packs()

        self.assertEqual([path.name for path in self.output.iterdir()], ["clothes"])
        self.assertEqual((self.output / "clothes/shoulder.png").read_bytes(), b"new")

    def test_later_file_replaces_directory(self):
        self.write_asset(self.first, "Clothes/shoulder.png", b"old")
        self.write_asset(self.second, "clothes", b"new")
        self.merge_packs()

        self.assertEqual([path.name for path in self.output.iterdir()], ["clothes"])
        self.assertEqual((self.output / "clothes").read_bytes(), b"new")
