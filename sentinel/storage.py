import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile


def batch_name(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", value):
        raise ValueError("Invalid batch ID")
    return value


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value):
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as stream:
        temporary = Path(stream.name)
        json.dump(value, stream, indent=2, allow_nan=False)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def latest(root):
    return root / batch_name(read_json(root / "latest.json")["batch"])

