"""使用临时项目运行，不要求安装游戏，也不更改当前 Mod。"""

import hashlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from zipfile import ZipFile

import mod


def png(width, height, size=0):
    """在临时目录内生成 PNG 格式测试数据，不向示例添加图片文件。"""

    def chunk(name, data):
        return (
            struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    start = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
    pixels = zlib.compress(bytes((1 + 4 * width) * height))
    tail = chunk(b"IDAT", pixels) + chunk(b"IEND", b"")
    if size:
        start += chunk(b"tEXt", b"Note\0".ljust(size - len(start) - len(tail) - 12, b"a"))
    return start + tail


class TemplateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "files" / "mods" / "hello_bpb"
        self.source.mkdir(parents=True)
        self.manifest = self.root / "mod.json"
        self.meta = {
            "schema": "bpb.modpack.v1",
            "id": "hello_bpb",
            "author": "template",
            "description": "启动后显示提示",
            "label": "问候",
            "version": "1.0.0",
            "base_game_version": "1.1.10",
            "entrypoint": "res://mods/hello_bpb/main.gd",
            "install_order": 100,
            "conflict_policy": "merge",
        }
        self.manifest.write_bytes(mod.encode(self.meta))
        (self.source / "main.gd").write_bytes(b"extends Node\r\n")
        (self.root / "LICENSE").write_bytes(b"Test fixture\n")
        shutil.copyfile(mod.ROOT / "workshop.json", self.root / "workshop.json")
        shutil.copyfile(mod.ROOT / "mod.py", self.root / "mod.py")

    def initialize(self):
        return mod.initialize(self.root, "garden_pack", "garden", "随身花园")

    def test_workshop(self):
        self.initialize()
        path, data = mod.pack(self.root, "v1.0.0")
        doc = json.loads((path.parent / "bpb-mod.json").read_bytes())
        self.assertEqual(doc["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual((doc["id"], doc["name"], doc["author"]), ("garden_pack", "随身花园", "garden"))
        for bad in (["process"], ["upload"], ["files", "files"]):
            (self.root / "workshop.json").write_bytes(mod.encode(dict(
                license="MIT", permissions=bad, hot_reload=False)))
            with self.assertRaises(ValueError):
                mod.pack(self.root)

    def test_local_project(self):
        filename, data = mod.render(mod.ROOT)
        self.assertTrue(filename.endswith(".zip"))
        with ZipFile(io.BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            spec = json.loads(archive.read("mod.json"))
            files = spec["files"]
            self.assertEqual(
                set(archive.namelist()),
                {"README.md", "LICENSE", "mod.json"} | {f["src"] for f in files},
            )
            for item in files:
                blob = archive.read(item["src"])
                self.assertEqual(hashlib.sha256(blob).hexdigest(), item["sha256"])
                self.assertEqual(len(blob), item["bytes"])
                self.assertEqual(item["res_path"], "res://" + item["src"][6:])
                self.assertEqual(item["kind"], "add")

    def test_optional_icon_moves_with_id(self):
        with ZipFile(io.BytesIO(mod.render(self.root)[1])) as archive:
            self.assertFalse(any(path.endswith("/icon.png") for path in archive.namelist()))
        data = png(1, 256, mod.ICON_LIMIT)
        (self.source / "icon.png").write_bytes(data)
        self.initialize()
        path, _ = mod.pack(self.root)
        with ZipFile(path) as archive:
            spec = json.loads(archive.read("mod.json"))
            self.assertNotIn("icon", spec)
            entry = next(item for item in spec["files"] if item["src"].endswith("/icon.png"))
            self.assertEqual(entry["src"], "files/mods/garden_pack/icon.png")
            self.assertEqual(entry["res_path"], "res://mods/garden_pack/icon.png")
            self.assertEqual(entry["bytes"], 256 * 1024)
            self.assertEqual(entry["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(archive.read(entry["src"]), data)

    def test_icon_boundaries(self):
        icon = self.initialize().with_name("icon.png")
        icon.write_bytes(png(256, 1))
        mod.render(self.root)
        for data in (
            b"not PNG",
            png(0, 1),
            png(257, 1),
            png(12, 257),
            png(1, 1)[:-1],
            png(1, 1, mod.ICON_LIMIT + 1),
        ):
            icon.write_bytes(data)
            with self.subTest(size=len(data)), self.assertRaisesRegex(ValueError, "icon.png"):
                mod.render(self.root)

    def test_nested_image_is_not_a_name_icon(self):
        subdir = self.source / "images"
        subdir.mkdir()
        (subdir / "icon.png").write_bytes(png(512, 1))
        mod.render(self.root)

    def test_once(self):
        entry = self.initialize()
        self.assertFalse(self.source.exists())
        self.assertEqual(entry.name, "main.gd")
        self.assertTrue(entry.exists())
        self.assertEqual(mod.metadata(self.root)["label"], "随身花园")
        with self.assertRaises(ValueError):
            self.initialize()

    def test_invalid_ids_leave_source_intact(self):
        for key in ["", "UPPER", "con", "aa/bb", "..", "hello_bpb", "x" * 49]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                mod.initialize(self.root, key, "garden", "随身花园")
        self.assertTrue(self.source.is_dir())
        self.assertEqual(mod.metadata(self.root), self.meta)

    def test_conflict_does_not_overwrite(self):
        (self.source.parent / "garden_pack").mkdir()
        with self.assertRaises(ValueError):
            self.initialize()
        self.assertTrue(self.source.is_dir())

    def test_duplicate_or_unknown_metadata(self):
        self.manifest.write_bytes(b'{"id":"a","id":"b"}')
        with self.assertRaisesRegex(ValueError, "重复"):
            mod.render(self.root)
        self.manifest.write_bytes(mod.encode({**self.meta, "files": []}))
        with self.assertRaises(ValueError):
            mod.render(self.root)

    def test_payload(self):
        entry = self.initialize()
        (self.root / "scratch.txt").write_bytes(b"keep out")
        name, data = mod.render(self.root)
        self.assertEqual(name, "garden_pack-1.0.0.zip")
        entry.write_bytes(b"extends Node\n")
        self.assertEqual(mod.render(self.root)[1], data)
        with ZipFile(io.BytesIO(data)) as archive:
            self.assertNotIn("scratch.txt", archive.namelist())
            self.assertIn("files/mods/garden_pack/main.gd", archive.namelist())

    def test_deterministic_file_order(self):
        for name in ("abc.txt", "Zed.txt", "Alpha.txt"):
            (self.source / name).write_text("test", encoding="utf-8")
        with ZipFile(io.BytesIO(mod.render(self.root)[1])) as archive:
            files = json.loads(archive.read("mod.json"))["files"]
            self.assertEqual(
                [Path(item["src"]).name for item in files],
                ["Alpha.txt", "Zed.txt", "abc.txt", "main.gd"],
            )

    def test_tag(self):
        with self.assertRaises(ValueError):
            mod.render(self.root, "v1.0.0")
        self.initialize()
        for tag in ["v1", "1.0.0", "v1.0.1", "v1.0.0-beta", "v1.0.0\n"]:
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                mod.render(self.root, tag)
        self.assertEqual(mod.render(self.root, "v1.0.0"), mod.render(self.root))

    def test_disallowed_resources(self):
        for name in ["other.exe", "CON.txt", "helper.py", ".env", "a. .txt"]:
            path = self.source / name
            if os.name == "nt" and name == "CON.txt":
                with self.assertRaises(ValueError):
                    mod.safe_name(name)
                continue
            path.write_bytes(b"x")
            with self.subTest(name=name), self.assertRaises(ValueError):
                mod.render(self.root)
            path.unlink()
        (self.source.parent / "other_mod").mkdir()
        with self.assertRaises(ValueError):
            mod.render(self.root)

    def test_resource_budget(self):
        with (self.source / "image.png").open("wb") as out:
            out.truncate(mod.LIMIT + 1)
        with self.assertRaises(ValueError):
            mod.render(self.root)

    def test_entry(self):
        path = self.source / "main.gd"
        path.write_bytes(b"extends Control\n")
        with self.assertRaises(ValueError):
            mod.render(self.root)
        path.unlink()
        with self.assertRaises(ValueError):
            mod.render(self.root)

    def test_cli(self):
        def cli(*args, succeeds=True):
            result = subprocess.run(
                [sys.executable, str(self.root / "mod.py"), *args],
                cwd=self.root,
                text=True,
                encoding="utf-8",
                capture_output=True,
                env={**os.environ, "PYTHONUTF8": "1"},
                timeout=10,
            )
            self.assertEqual(result.returncode == 0, succeeds, result.stderr)
            return result.stdout.strip()

        cli("init", "garden_pack", "--author", "garden", "--name", "随身花园")
        cli("check")
        cli("pack", "--tag", "v1.0.1", succeeds=False)
        self.assertFalse((self.root / "dist").exists())
        path = cli("pack", "--tag", "v1.0.0")
        self.assertEqual(path, "dist/garden_pack-1.0.0.zip")
        cli("check", path)
        (self.root / path).write_bytes(b"damaged")
        cli("check", path, succeeds=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
