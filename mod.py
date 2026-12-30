"""BPB Mod 作者工具。只读项目元数据和资源，不加载任何游戏脚本。"""

import argparse
import hashlib
import io
import json
import os
import re
import stat
import struct
import sys
import tempfile
import zlib
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
TEMPLATE = "hello_bpb"
LIMIT = 16 * 1024 * 1024
MAX_FILES = 256
ICON_LIMIT = 256 * 1024
TEXT = {".gd", ".txt", ".cfg", ".json", ".csv", ".tscn", ".tres"}
ALLOWED = TEXT | {".webp", ".png"}
FIELDS = {
    "schema",
    "id",
    "label",
    "author",
    "description",
    "version",
    "base_game_version",
    "entrypoint",
    "install_order",
    "conflict_policy",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def distinct(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"重复字段 {key}")
        obj[key] = value
    return obj


def safe_name(name):
    require(len(name) <= 160, f"路径过长 {name}")
    for part in name.split("/"):
        require(
            re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,63}", part)
            and not part.endswith(".")
            and not re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", part.split(".")[0].upper()),
            f"文件名不兼容 Windows 或不在允许范围内 {name}",
        )


def safe_type(path, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    require(
        expected(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400,
        f"仅支持普通文件或目录，禁止符号链接和目录联接 {path.name}",
    )


def read(path, limit=LIMIT):
    safe_type(path)
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, f"{path.name} 超过大小限制")
    return data


def validate(meta):
    require(
        isinstance(meta, dict) and set(meta) == FIELDS, "请核对 mod.json 字段，files 由工具生成"
    )
    require(meta["schema"] == "bpb.modpack.v1", "未知包格式")
    require(meta["base_game_version"] == "1.1.10", "当前仅支持游戏 1.1.10")
    require(meta["conflict_policy"] == "merge", "conflict_policy 应为 merge")
    order = meta["install_order"]
    require(type(order) is int and 0 <= order <= 9999, "install_order 应是 0 到 9999 的整数")
    for field, size in [
        ("id", 48),
        ("label", 64),
        ("author", 48),
        ("description", 200),
        ("entrypoint", 160),
        ("version", 17),
    ]:
        value = meta[field]
        require(
            isinstance(value, str)
            and 0 < len(value) <= size
            and value.strip() == value
            and value.isprintable(),
            f"请填写 {field}，限 {size} 个可打印字符，首尾不能有空格",
        )
    mod_id = meta["id"]
    require(
        re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", mod_id),
        "ID 须以小写字母开头，仅用小写字母、数字、_ 或 -",
    )
    safe_name(mod_id)
    require(re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", meta["version"]), "需要三段版本号")
    require(
        meta["entrypoint"] == f"res://mods/{mod_id}/main.gd", "入口必须指向自己目录下的 main.gd"
    )


def metadata(root):
    meta = json.loads(
        read(root / "mod.json", 256 * 1024).decode("utf-8"), object_pairs_hook=distinct
    )
    validate(meta)
    return meta


def encode(meta):
    return (json.dumps(meta, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def initialize(root, mod_id, author, name):
    meta = metadata(root)
    require(meta["id"] == TEMPLATE and mod_id != TEMPLATE, "仅原始模板可初始化，请使用新的 ID")
    meta.update(id=mod_id, label=name, author=author, entrypoint=f"res://mods/{mod_id}/main.gd")
    validate(meta)
    base = root / "files" / "mods"
    for folder in [root / "files", base, base / TEMPLATE]:
        safe_type(folder, directory=True)
    source = base / TEMPLATE
    target = base / mod_id
    require(not os.path.lexists(target), "目标目录已经存在")
    require(author != "template", "请将模板署名改为你的公开署名")
    safe_type(source / "main.gd")
    # 写入新清单后再改目录名。清单替换失败时恢复原目录。
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as temporary:
        temp_path = Path(temporary.name)
        temporary.write(encode(meta))
    try:
        source.rename(target)
        try:
            temp_path.replace(root / "mod.json")
        except OSError:
            target.rename(source)
            raise
    finally:
        temp_path.unlink(missing_ok=True)
    return target / "main.gd"


def resources(root, mod_id):
    base = root / "files"
    expected = f"files/mods/{mod_id}/"
    seen = set()

    def visit(folder):
        safe_type(folder, directory=True)
        for path in sorted(folder.iterdir(), key=lambda child: child.name):
            name = path.relative_to(root).as_posix()
            safe_name(name)
            require(name.lower() not in seen, f"路径大小写冲突 {name}")
            seen.add(name.lower())
            if stat.S_ISDIR(path.lstat().st_mode):
                require(
                    expected.startswith(name + "/") or name.startswith(expected),
                    f"目录超出当前 Mod 范围 {name}",
                )
                yield from visit(path)
            else:
                require(
                    name.startswith(expected) and path.suffix in ALLOWED, f"不支持的资源 {name}"
                )
                yield name, path

    yield from visit(base)


def check_icon(blob):
    """只检查约定的名称图标，不调用外部解码程序或修改图片。"""
    require(blob.startswith(b"\x89PNG\r\n\x1a\n"), "icon.png 需要 PNG 图片")
    offset = 8
    compressed = bytearray()
    while offset + 12 <= len(blob):
        length, kind = struct.unpack_from(">I4s", blob, offset)
        start = offset + 8
        end = start + length
        require(end + 4 <= len(blob), "icon.png 数据不完整")
        checksum = struct.unpack_from(">I", blob, end)[0]
        require(zlib.crc32(blob[offset + 4 : end]) == checksum, "icon.png 校验失败")
        if offset == 8:
            require(kind == b"IHDR" and length == 13, "icon.png 缺少有效 PNG 文件头")
            width, height, depth, color, codec, filters, interlace = struct.unpack_from(
                ">IIBBBBB", blob, start
            )
            require(
                1 <= width <= 256 and 1 <= height <= 256, "icon.png 宽高均须在 1 至 256 像素之间"
            )
            depths = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
            require(
                depth in depths.get(color, ()) and not codec and not filters and interlace <= 1,
                "icon.png 的 PNG 编码参数无效",
            )
        elif kind == b"IDAT":
            compressed.extend(blob[start:end])
        elif kind == b"IEND":
            require(length == 0 and end + 4 == len(blob), "icon.png 结束块无效")
            # 最高 16 位 RGBA，另给交错扫描行和填充留出余量。
            decoder = zlib.decompressobj()
            try:
                raw = decoder.decompress(compressed, 8 * width * height + 14 * height)
            except zlib.error as exc:
                raise ValueError("icon.png 图像数据损坏") from exc
            require(raw and decoder.eof and not decoder.unused_data, "icon.png 图像数据无效")
            if not interlace:
                channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
                stride = (width * depth * channels + 7) // 8 + 1
                require(
                    len(raw) == height * stride and max(raw[::stride]) <= 4, "icon.png 像素数据无效"
                )
            return
        else:
            require(kind != b"IHDR", "icon.png 重复 PNG 文件头")
        offset = end + 4
    raise ValueError("icon.png 缺少 PNG 结束块")


def render(root, tag=None):
    meta = metadata(root)
    mod_id = meta["id"]
    version = meta["version"]
    if tag is not None:
        require(mod_id != TEMPLATE and meta["author"] != "template", "请先初始化 Mod ID 和作者")
        require(tag == "v" + version, "标签必须等于 v 加上 mod.json 的版本号")
    note = (
        f"# {meta['label']}\n\n{meta['description']}\n\n"
        f"作者 {meta['author']} · 版本 {version} · 适用游戏 {meta['base_game_version']}\n\n"
        "退出游戏，在管理器导入此 ZIP，勾选后应用。卸载时取消勾选并重新应用。\n"
    )
    members = {
        "README.md": note.encode("utf-8"),
        "LICENSE": read(root / "LICENSE").replace(b"\r\n", b"\n"),
    }
    require(members["LICENSE"].strip(), "请提供许可声明")
    budget = LIMIT - sum(map(len, members.values()))
    meta["files"] = []
    for name, path in resources(root, mod_id):
        require(len(members) + 1 < MAX_FILES and budget > 0, "包上限 256 个文件，16 MiB")
        if name == f"files/mods/{mod_id}/icon.png":
            require(path.lstat().st_size <= ICON_LIMIT, "icon.png 不能超过 256 KiB")
            blob = read(path, min(budget, ICON_LIMIT))
            check_icon(blob)
        else:
            blob = read(path, budget)
        if path.suffix in TEXT:
            blob = blob.decode("utf-8").replace("\r\n", "\n").encode("utf-8")
        if name == "files/" + meta["entrypoint"][6:]:
            require(re.search(rb"(?m)^\s*extends\s+Node\s*(?:#.*)?$", blob), "main.gd 应继承 Node")
        members[name] = blob
        budget -= len(blob)
        meta["files"].append(
            {
                "src": name,
                "res_path": "res://" + name[6:],
                "kind": "add",
                "bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest(),
            }
        )
    require("files/" + meta["entrypoint"][6:] in members, "缺少入口文件 main.gd")
    members["mod.json"] = encode(meta)
    require(len(members["mod.json"]) <= 256 * 1024, "包清单过大")
    output = io.BytesIO()
    with ZipFile(output, "w", compression=ZIP_STORED) as archive:
        for name, value in sorted(members.items()):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, value)
    data = output.getvalue()
    require(len(data) <= LIMIT, "ZIP 超过 16 MiB")
    return f"{mod_id}-{version}.zip", data


def workshop_manifest(root, data):
    options = json.loads(read(root / "workshop.json", 4096).decode("utf8"), object_pairs_hook=distinct)
    require(type(options) is dict and set(options) == {"license", "permissions", "hot_reload"},
            "请核对 workshop.json 中的许可、权限和热加载声明")
    license_id = options["license"]
    require(type(license_id) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+-]{0,63}", license_id),
            "需要与项目授权一致的许可标识")
    perms = options["permissions"]
    require(isinstance(perms, list) and all(isinstance(p, str) and p in
            {"network", "upload", "files", "save"} for p in perms) and len(set(perms)) == len(perms),
            "权限声明不合法或重复")
    require("upload" not in perms or "network" in perms, "上传也需声明联网")
    require(type(options["hot_reload"]) is bool, "热加载声明应为布尔值")
    with ZipFile(io.BytesIO(data)) as archive:
        meta = json.loads(archive.read("mod.json"))
        if options["hot_reload"]:
            main = archive.read("files/" + meta["entrypoint"][6:]).decode("utf8")
            for name in ("bpb_can_unload", "bpb_unload"):
                require(re.search(r"(?m)^func\\s+" + name + r"\\s*\\(\\s*\\)\\s*:", main), "缺少热卸载方法")
    return encode(dict(schema="bpb.mod.v1", id=meta["id"], name=meta["label"],
                       version=meta["version"], author=meta["author"], description=meta["description"],
                       base_game_version=meta["base_game_version"], sha256=hashlib.sha256(data).hexdigest(),
                       **options))


def pack(root, tag=None):
    filename, data = render(root, tag)
    catalog = workshop_manifest(root, data)
    output = root / "dist"
    output.mkdir(exist_ok=True)
    safe_type(output, directory=True)
    dest = output / filename
    with tempfile.NamedTemporaryFile(dir=output, delete=False) as temp:
        path = Path(temp.name)
        temp.write(data)
    try:
        path.replace(dest)
    finally:
        path.unlink(missing_ok=True)
    with tempfile.NamedTemporaryFile(dir=output, delete=False) as temp:
        path = Path(temp.name)
        temp.write(catalog)
    try:
        path.replace(output / "bpb-mod.json")
    finally:
        path.unlink(missing_ok=True)
    return dest, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="首次设置作者和 Mod 标识")
    init.add_argument("id")
    init.add_argument("--author", required=True)
    init.add_argument("--name", required=True)
    check = commands.add_parser("check", help="检查源文件，可选比对本工具生成的 ZIP")
    check.add_argument("archive", type=Path, nargs="?")
    build = commands.add_parser("pack", help="生成 dist 下的可安装 ZIP")
    build.add_argument("--tag", help="发布前检查标签与清单版本")
    args = parser.parse_args()
    try:
        if args.command == "init":
            entry = initialize(ROOT, args.id, args.author, args.name)
            print("初始化成功，请编辑", entry.relative_to(ROOT), "和 mod.json")
            return
        if args.command == "pack":
            path, data = pack(ROOT, args.tag)
            print(path.relative_to(ROOT).as_posix())
        else:
            name, data = render(ROOT)
            workshop_manifest(ROOT, data)
            if args.archive:
                require(read(args.archive) == data, "ZIP 与当前源码打包结果不一致")
            print("检查通过", name)
        print(len(data), "bytes SHA-256", hashlib.sha256(data).hexdigest(), file=sys.stderr)
    except (OSError, ValueError) as error:
        parser.exit(1, f"失败：{error}\n")


if __name__ == "__main__":
    main()
