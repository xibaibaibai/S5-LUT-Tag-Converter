"""Conversion core for the standalone S5 LUT converter."""
from datetime import datetime
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

import cube_parser as parser
import s5l_baker as baker

# S5L1 style numbers from the Luminol LUT format.
STYLE_TAGS = (
    "", "VLOG", "STD", "NAT", "VIVD", "LCLASN", "FLAT", "LAND", "PORT",
    "MONO", "LMONO", "LMONOD", "LMONOS", "CNED2", "CNEV2", "709L", "2100HLG",
)
STYLE_LABELS = (
    "不加标签", "V-Log", "标准", "自然", "生动", "L.ClassicNeo", "平坦", "风景", "人像",
    "单色", "L.单色", "L.单色 D", "L.单色 S", "Cinelike D2", "Cinelike V2", "Like709",
    "Like2100(HLG)",
)
STYLE_CODES = {tag: index for index, tag in enumerate(STYLE_TAGS) if tag}
STYLE_CODES.update({"V-LOG": 1, "V_LOG": 1, "STANDARD": 2, "NATURAL": 3})
STYLE_OFFSET = 0x3F
SOURCE_CUBE_TAG = re.compile(r"#\s*LUMIXPHOTOSTYLE\s+(\S+)", re.IGNORECASE)


def read_source_style(source: Path) -> int:
    with source.open(encoding="utf-8-sig") as stream:
        for raw_line in stream:
            line = raw_line.strip()
            if not line:
                continue
            if line[0] in "0123456789.+-":
                break
            match = SOURCE_CUBE_TAG.match(line)
            if match:
                token = match.group(1).upper()
                if token not in STYLE_CODES:
                    raise ValueError(f"{source.name} 的格调标签 {token} 无法识别，请在下拉框手动选择。")
                return STYLE_CODES[token]
    return 0


def convert_batch(entries, output, grid, style, clip, report):
    if not 1 <= len(entries) <= parser.MAX_INPUT_FILES:
        raise ValueError(f"请选择 1 至 {parser.MAX_INPUT_FILES} 个 CUBE 文件。")

    inputs = []
    names = set()
    for index, (source, requested_name, requested_title) in enumerate(entries, 1):
        try:
            name = parser.normalize_output_name(requested_name)
        except RuntimeError as exc:
            raise ValueError(f"第 {index} 行输出文件名无效。{exc}") from exc
        name_key = name.upper()
        if name_key in names:
            raise ValueError(f"第 {index} 行的输出文件名 {name} 与前面的文件重复，请为每个 LUT 使用不同名称。")
        names.add(name_key)
        if requested_title is not None and (
            not isinstance(requested_title, str) or any(ord(c) < 32 for c in requested_title)
        ):
            raise ValueError(f"第 {index} 行的机内显示名不能包含换行、制表符或其他控制字符。")
        inputs.append((parser.local_fixed_path(str(source), "输入文件"), name, requested_title))

    output = parser.local_fixed_path(str(output), "输出目录")
    if sum(path.stat().st_size for path, _, _ in inputs) > parser.MAX_BATCH_BYTES:
        raise ValueError("本批文件超过 S5 助手的 128 MiB 上限，请分批转换。")

    output.mkdir(parents=True, exist_ok=True)
    batch_name = f"S5L_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}"
    destination = output / batch_name
    notes = ["源文件\tS5L 文件\t基础格调\t输出精度\t机内显示名"]
    unlabeled = 0
    with TemporaryDirectory(prefix=".s5l_tmp_", dir=output) as temporary:
        staging = Path(temporary) / "result"
        staging.mkdir()
        for index, (source, name, requested_title) in enumerate(inputs, 1):
            report(f"正在转换 {index}/{len(inputs)}   {source.name}")
            parsed = parser.parse_cube(source, clip_output=clip)
            title = parser.short_title(requested_title if requested_title and requested_title.strip() else parsed["title"])
            tag = read_source_style(source) if style is None else style
            sampler = baker.make_rgb_sampler(parsed["input_grid"], parsed["triplets"])
            original = baker.bake_s5l_bytes(sampler, title, grid_size=grid)
            parser.verify_s5l(original, grid, title)

            tagged = original[:STYLE_OFFSET] + bytes([tag]) + original[STYLE_OFFSET + 1:]
            target = staging / name
            with target.open("xb") as stream:
                stream.write(tagged)
            saved = target.read_bytes()
            if saved != tagged:
                raise OSError(f"{target.name} 写入核验失败。")
            parser.verify_s5l(saved[:STYLE_OFFSET] + b"\0" + saved[STYLE_OFFSET + 1:], grid, title)

            tag_display = f"{STYLE_LABELS[tag]} ({STYLE_TAGS[tag]})" if tag else "未标注"
            notes.append(f"{source.name}\t{target.name}\t{tag_display}\t{grid}³\t{title}")
            unlabeled += tag == 0
        (staging / "MAP.TXT").write_text("\n".join(notes) + "\n", encoding="utf-8-sig")
        staging.rename(destination)
    return destination, unlabeled
