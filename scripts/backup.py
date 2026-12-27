"""Archive only application data, never server configuration."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile

MAIN = "savings-and-bills.json"
FILES = (MAIN, "savings-layout.json", "bills-layout.json")


def validate(name, blob):
    obj = json.loads(blob)
    if not isinstance(obj, dict):
        raise ValueError(f"Invalid {name}")
    if name == MAIN:
        for field in ("savings", "bills"):
            if not isinstance(obj.get(field), list) or not all(
                isinstance(row, dict) and isinstance(row.get("id"), str)
                and isinstance(row.get("name"), str) for row in obj[field]
            ):
                raise ValueError(f"Invalid {field}")
    elif not all(isinstance(point, list) and len(point) == 2 and
                 all(type(v) in (int, float) and 0 <= v <= 1 for v in point)
                 for point in obj.values()):
        raise ValueError(f"Invalid {name}")


def read(folder):
    result = {}
    for name in FILES:
        path = folder / name
        if path.is_symlink():
            raise ValueError("Unexpected link")
        if name == MAIN or path.exists():
            result[name] = path.read_bytes()
    return result


def backup(folder, archive):
    # The app publishes individual files by atomic rename.
    files = read(folder)
    if files != read(folder):
        raise RuntimeError("Data changed during backup")
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as out:
        for name, blob in files.items():
            validate(name, blob)
            out.writestr(name, blob)


def verify(archive):
    with zipfile.ZipFile(archive) as src:
        names = src.namelist()
        if MAIN not in names or set(names)-set(FILES) or len(names) != len(set(names)):
            raise ValueError("Unexpected archive contents")
        files = {name: src.read(name) for name in names}
        for name, blob in files.items():
            validate(name, blob)
        return files


def restore(folder, archive):
    files = verify(archive)
    if folder.exists():
        raise FileExistsError("Choose a new restore directory")
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        for name, blob in files.items():
            (Path(tmp)/name).write_bytes(blob)
        Path(tmp).rename(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["backup", "verify", "restore"])
    parser.add_argument("archive", type=Path)
    parser.add_argument("--source", type=Path, default=Path("data"))
    args = parser.parse_args()
    if args.action == "verify":
        verify(args.archive)
    else:
        {"backup":backup, "restore":restore}[args.action](args.source, args.archive)
