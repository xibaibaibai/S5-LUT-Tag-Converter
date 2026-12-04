"""Private, bundled worker for the Windows LUT converter."""
import json
from pathlib import Path
import sys

import cube_parser as parser
from lut_core import convert_batch


def send(kind, **fields):
    print(json.dumps({"kind": kind, **fields}, ensure_ascii=True), flush=True)


def preview_title(source):
    try:
        return parser.read_cube_title(parser.local_fixed_path(source, "输入文件"))
    except (OSError, RuntimeError, UnicodeError):
        return None


def main():
    try:
        request = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        if request.get("action") == "read_titles":
            send("done", titles=[preview_title(source) for source in request["sources"]])
            return 0
        output, unlabeled = convert_batch(
            [(Path(entry["source"]), entry["output_name"], entry.get("display_title")) for entry in request["entries"]],
            Path(request["output"]),
            request["grid"],
            request["style"],
            request["clip"],
            report=lambda message: send("status", message=message),
        )
        send("done", folder=str(output), unlabeled=unlabeled)
        return 0
    except Exception as exc:
        send("error", message=str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
