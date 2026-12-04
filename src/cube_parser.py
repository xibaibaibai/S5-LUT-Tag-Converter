"""CUBE parser and output checks from the user-provided S5 Assistant 2.0.4."""
from __future__ import annotations

import ctypes
import hashlib
import math
from pathlib import Path
import re
import shlex
import struct
import zlib

MAX_INPUT_BYTES = 16 * 1024 * 1024
MAX_BATCH_BYTES = 128 * 1024 * 1024
MAX_INPUT_FILES = 256


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def local_fixed_path(value, label, kernel32=None):
    """Check drive type before touching file contents; refuse reparse redirection."""
    require(isinstance(value, str) and value and "\0" not in value, f"{label}路径无效。")
    path = Path(value)
    require(path.is_absolute() and re.fullmatch(r"[A-Za-z]:\\", path.anchor) is not None,
            f"{label}必须是电脑本地盘的绝对路径，不支持网络或设备路径。")
    require(".." not in path.parts and all(":" not in part for part in path.parts[1:]), f"{label}路径无效。")
    kernel = kernel32 or ctypes.windll.kernel32
    require(kernel.GetDriveTypeW(path.anchor) == 3, f"{label}必须位于电脑固定磁盘，不能使用 SD 卡、可移动盘或网络盘。")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            attributes = current.lstat()
        except FileNotFoundError:
            continue
        require(not current.is_symlink() and not (getattr(attributes, "st_file_attributes", 0) & 0x400),
                f"{label}不能使用符号链接、联接或重解析路径。")
    return path


def checked_cube_path(path):
    path = Path(path)
    require(path.suffix.lower() == ".cube" and path.is_file(), f"输入不是有效的 .CUBE 文件：{path.name}")
    require(0 < path.stat().st_size <= MAX_INPUT_BYTES, f"每个 CUBE 文件必须在 1 字节至 16 MiB 之间：{path.name}")
    return path


def cube_tokens(line, where):
    try:
        return shlex.split(line, comments=True, posix=True)
    except ValueError as exc:
        raise RuntimeError(f"{where}：引号或语法不完整。") from exc


def title_from_tokens(tokens, path, where):
    require(len(tokens) == 2 and all(ord(c) >= 32 for c in tokens[1]), f"{where}：TITLE 格式无效。")
    return tokens[1].strip() or path.stem


def read_cube_title(path):
    path = checked_cube_path(path)
    with path.open(encoding="utf-8-sig") as reader:
        for line_number, raw_line in enumerate(reader, 1):
            line = raw_line.lstrip()
            if line and line[0] in "0123456789.+-":
                break
            where = f"{path.name} 第 {line_number} 行"
            tokens = cube_tokens(line, where)
            if tokens and tokens[0].upper() == "TITLE":
                return short_title(title_from_tokens(tokens, path, where))
    return short_title(path.stem)


def parse_cube(path, clip_output=False):
    require(type(clip_output) is bool, "颜色兼容选项必须是明确的开或关。")
    path = checked_cube_path(path)
    with path.open("rb") as reader:
        raw = reader.read(MAX_INPUT_BYTES + 1)
    require(0 < len(raw) <= MAX_INPUT_BYTES, f"CUBE 文件过大或为空：{path.name}")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise RuntimeError(f"CUBE 必须使用 UTF-8 或 ASCII 编码：{path.name}；原文件未改动。") from exc
    require("\0" not in text, f"CUBE 含无效空字符：{path.name}")
    size = None
    title = path.stem
    seen = set()
    triplets = []
    range_min, range_max, outside = math.inf, -math.inf, 0
    for line_number, raw_line in enumerate(text.splitlines(), 1):
        where = f"{path.name} 第 {line_number} 行"
        tokens = cube_tokens(raw_line, where)
        if not tokens:
            continue
        keyword = tokens[0].upper()
        require(not keyword.startswith("LUT_1D") and "SHAPER" not in keyword,
                f"{where}：当前版本不支持 1D LUT 或 1D+3D/shaper，不会跳过这些变换；原文件未改动。")
        if keyword in ("TITLE", "LUT_3D_SIZE", "DOMAIN_MIN", "DOMAIN_MAX"):
            require(not triplets and keyword not in seen, f"{where}：头字段重复或位于数据之后。")
            seen.add(keyword)
            if keyword == "TITLE":
                title = title_from_tokens(tokens, path, where)
            elif keyword == "LUT_3D_SIZE":
                require(len(tokens) == 2 and re.fullmatch(r"[0-9]+", tokens[1]) is not None,
                        f"{where}：LUT_3D_SIZE 必须是明确的整数。")
                size = int(tokens[1])
                require(2 <= size <= 65, f"{where}：仅支持 2 至 65 格的纯 3D CUBE。")
            else:
                try:
                    values = tuple(float(item) for item in tokens[1:])
                except ValueError as exc:
                    raise RuntimeError(f"{where}：DOMAIN 格式无效。") from exc
                expected = (0.0, 0.0, 0.0) if keyword == "DOMAIN_MIN" else (1.0, 1.0, 1.0)
                require(values == expected, f"{where}：当前版本不支持此 DOMAIN 范围，只接受默认 0..1，不会自动裁剪；原文件未改动。")
            continue
        require(not keyword.startswith(("LUT_", "DOMAIN_", "VLT_")), f"{where}：不支持指令 {tokens[0]}，原文件未改动。")
        require(size is not None, f"{where}：数据之前必须明确声明 LUT_3D_SIZE。")
        require(len(tokens) == 3, f"{where}：每行必须恰好包含 3 个 RGB 数值。")
        try:
            rgb = tuple(float(item) for item in tokens)
        except ValueError as exc:
            raise RuntimeError(f"{where}：存在无法识别的指令或 RGB 数值。") from exc
        require(all(math.isfinite(value) for value in rgb), f"{where}：不接受 NaN 或无穷数值；原文件未改动。")
        range_min = min(range_min, *rgb)
        range_max = max(range_max, *rgb)
        row_outside = sum(value < 0.0 or value > 1.0 for value in rgb)
        outside += row_outside
        require(clip_output or row_outside == 0,
                f"{where}：包含0..1之外的颜色值。需要转换时请勾选“兼容超范围颜色”；输出会裁剪到相机范围，原文件不改动。")
        triplets.append(rgb)
        require(len(triplets) <= size ** 3, f"{where}：RGB 数据行数超过 LUT_3D_SIZE 的立方，原文件未改动。")
    require(size is not None, f"缺少明确的 LUT_3D_SIZE：{path.name}")
    require(len(triplets) == size ** 3, f"{path.name}：应有 {size ** 3} 行 RGB 数据，实际 {len(triplets)} 行。")
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "input_grid": size, "title": title, "triplets": triplets,
            "source_range_min": range_min, "source_range_max": range_max,
            "out_of_range_components": outside, "clip_output": clip_output,
            "range_policy": "sample_then_clip" if clip_output else "strict_0_1"}


def short_title(title):
    # The upstream baker slices at byte 23. Supply complete characters only.
    return title.encode("utf-8")[:23].decode("utf-8", errors="ignore")


def normalize_output_name(name):
    candidate = name.strip() if isinstance(name, str) else ""
    match = re.fullmatch(r"([A-Z0-9_-]{1,8})(?:\.S5L)?", candidate, re.ASCII | re.IGNORECASE)
    require(match is not None, "主文件名需为 1–8 个英文字母、数字、下划线或连字符，扩展名须为 .S5L。")
    stem = match.group(1)
    require(re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", stem, re.IGNORECASE) is None,
            f"{stem} 是 Windows 保留名称，请换一个名字。")
    return f"{stem}.S5L"


def verify_s5l(data, grid, expected_title):
    require(grid in (17, 33), "S5L 网格无效。")
    require(len(data) == 64 + 2944 + grid ** 3 * 4, "S5L 文件长度校验失败。")
    magic, version, flags, crc, title_raw, reserved = struct.unpack_from("<4I24s24s", data)
    require((magic, version, flags) == (0x314C3553, 1, 3 if grid == 17 else 5), "S5L 文件头或网格标记校验失败。")
    require(zlib.crc32(data[64:]) & 0xFFFFFFFF == crc, "S5L 内容 CRC 校验失败。")
    require(struct.unpack_from("<HH", data, 64) == (0xBEEF, 1), "S5L BEEF 文件头校验失败。")
    encoded_title = expected_title.encode("utf-8")
    require(len(encoded_title) <= 23 and title_raw == encoded_title + b"\0" * (24 - len(encoded_title))
            and reserved == bytes(24), "S5L 标题或保留字段校验失败。")
    title_raw.split(b"\0", 1)[0].decode("utf-8")
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "crc32": f"{crc:08x}", "grid": grid}
