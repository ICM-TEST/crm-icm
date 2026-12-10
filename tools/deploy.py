#!/usr/bin/env python3
import argparse
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parent.parent
TARGET_NAME = "CRM System"
PARTS = ("workspace", "crm")
IGNORED = {".DS_Store"}
SAST = ZoneInfo("Africa/Johannesburg")


class Refused(Exception):
    pass


def git(*args: str) -> bytes:
    result = subprocess.run(["git", *args], cwd=REPO, capture_output=True)
    if result.returncode:
        raise Refused(f"git {' '.join(args)} failed: {result.stderr.decode().strip()}")
    return result.stdout


def latest_tag() -> str:
    tags = [t for t in git("tag", "--sort=-v:refname").decode().split() if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    if not tags:
        raise Refused("No release tag found. Release first with tools/release.py.")
    return tags[0]


def release_files(ref: str) -> dict[str, bytes]:
    archive = tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", ref, *PARTS)))
    files = {}
    for member in archive.getmembers():
        if not member.isfile():
            continue
        name = member.name
        if name.startswith("/") or ".." in Path(name).parts or Path(name).parts[0] not in PARTS:
            raise Refused(f"Unexpected path in the release: {name}")
        files[name] = archive.extractfile(member).read()
    if "crm/crm.py" not in files or "workspace/version.md" not in files:
        raise Refused(f"{ref} has no crm tool or no version file: release a version that includes them.")
    return files


def target_folder(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise Refused(f"--to must be a full path, not {value!r}.")
    if path.name != TARGET_NAME:
        raise Refused(f"--to must be the folder named {TARGET_NAME!r}, not {path.name!r}.")
    if not path.is_dir():
        raise Refused(f"No folder at {value!r}.")
    return path.resolve()


def write_atomically(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def manifest(version: str, ref: str, files: dict[str, bytes], now: datetime) -> str:
    rows = "\n".join(f"| `{name}` | {sha(files[name])} |" for name in sorted(files))
    return (
        f"# CRM System\n\n- Version: {version}\n- Release: {ref}\n- Deployed: {now:%Y-%m-%d %H:%M} SAST\n\n"
        "Written only by the system provider's tools/deploy.py. Never edit anything in this folder by hand.\n\n"
        f"| File | sha256 |\n|---|---|\n{rows}\n"
    )


def deploy(target: Path, ref: str, files: dict[str, bytes]) -> str:
    version = re.search(rb"^version: (\S+)$", files["workspace/version.md"], re.M)
    if not version:
        raise Refused("workspace/version.md has no version line.")
    written = unchanged = removed = 0
    for name, data in sorted(files.items()):
        path = target / name
        if path.is_file() and path.read_bytes() == data:
            unchanged += 1
            continue
        write_atomically(path, data)
        written += 1
    for part in PARTS:
        for path in sorted((target / part).rglob("*"), reverse=True):
            relative = path.relative_to(target).as_posix()
            if path.is_file() and relative not in files and path.name not in IGNORED:
                path.unlink()
                removed += 1
            elif path.is_dir() and not any(p.name not in IGNORED for p in path.iterdir()):
                for leftover in path.iterdir():
                    leftover.unlink()
                path.rmdir()
    write_atomically(target / "deployed.md", manifest(version.group(1).decode(), ref, files,
                                                      datetime.now(timezone.utc).astimezone(SAST)).encode())
    for name, data in files.items():
        if sha((target / name).read_bytes()) != sha(data):
            raise Refused(f"{name} doesn't match the release after copying. Run the deploy again.")
    return (f"Deployed {ref} (version {version.group(1).decode()}) to {target}: {written} written, "
            f"{unchanged} unchanged, {removed} removed. Drive will sync it to every Mac.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Copy a release's rules and tool into a practice's CRM System folder.")
    parser.add_argument("--to", required=True)
    parser.add_argument("--ref")
    args = parser.parse_args()
    try:
        target = target_folder(args.to)
        ref = args.ref or latest_tag()
        print(deploy(target, ref, release_files(ref)))
    except Refused as e:
        print(f"Refused: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
