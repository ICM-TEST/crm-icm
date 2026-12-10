#!/usr/bin/env python3
import json
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SAST = ZoneInfo("Africa/Johannesburg")
DATA_FOLDER_NAME = "CLAUDE WORKSPACE FILES"
PROBE_FOLDER_NAME = "CRM probe"
PROBE_TEXT = "Smit / Jones $(echo hi) `id` \"quoted\" 'single' ../ Zoë & Co"
MIN_PYTHON = (3, 10)


class Refused(Exception):
    pass


@dataclass(frozen=True)
class ProbeRequest:
    data: Path
    text: str


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def parse_probe_request(raw: str) -> ProbeRequest:
    try:
        body = json.loads(raw)
    except json.JSONDecodeError as e:
        raise Refused(f"The request is not valid JSON: {e.msg}, line {e.lineno}.") from None
    if not isinstance(body, dict):
        raise Refused("The request must be one JSON object.")
    data, text = body.get("data"), body.get("text")
    if not isinstance(data, str) or not data:
        raise Refused('The request needs "data": the full path of the CLAUDE WORKSPACE FILES folder.')
    if not isinstance(text, str):
        raise Refused('The request needs "text": the probe text, exactly as given.')
    path = Path(data)
    if not path.is_absolute():
        raise Refused(f"The data path must be a full path, not {data!r}.")
    if path.name != DATA_FOLDER_NAME:
        raise Refused(f"The data path must end in the folder {DATA_FOLDER_NAME!r}, not {path.name!r}.")
    if not path.is_dir():
        raise Refused(f"No folder at {data!r}.")
    return ProbeRequest(data=path.resolve(), text=text)


def save_atomically(target: Path, text: str) -> None:
    temp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, target)


def inside(root: Path, path: Path) -> bool:
    return path.resolve().is_relative_to(root)


def check_python() -> Check:
    version = ".".join(str(n) for n in sys.version_info[:3])
    ok = sys.version_info[:2] >= MIN_PYTHON
    return Check("Python", ok, f"{version} at {sys.executable}")


def check_input(text: str) -> Check:
    if text == PROBE_TEXT:
        return Check("Typed text arrives unchanged", True, "quotes, slash, $( ), backticks and accents all intact")
    return Check("Typed text arrives unchanged", False, f"expected {PROBE_TEXT!r}, got {text!r}")


def check_write_replace_delete(data: Path, now: datetime) -> list[Check]:
    folder = data / PROBE_FOLDER_NAME
    target = folder / f"Probe – {now:%Y-%m-%d %H-%M-%S} – {os.getpid()}.md"
    if not inside(data, target.parent):
        return [Check("Write a file", False, f"{target} is outside the data folder")]
    first = f"# Probe\nVersion: {now:%Y-%m-%d %H:%M:%S} — probe\n\nFirst save.\n"
    second = first.replace("First save.", "Second save, replacing the first.")
    checks: list[Check] = []
    try:
        folder.mkdir(exist_ok=True)
        save_atomically(target, first)
        checks.append(Check("Write a file", target.read_text(encoding="utf-8") == first, str(target.relative_to(data))))
        save_atomically(target, second)
        checks.append(Check("Replace it in one step", target.read_text(encoding="utf-8") == second, "temp file, then rename over"))
    except OSError as e:
        checks.append(Check("Write a file", False, f"{type(e).__name__}: {e}"))
    finally:
        try:
            target.unlink(missing_ok=True)
            if folder.exists() and not any(folder.iterdir()):
                folder.rmdir()
            checks.append(Check("Delete it again", not target.exists(), "probe file and folder removed"))
        except OSError as e:
            checks.append(Check("Delete it again", False, f"{type(e).__name__}: {e}"))
    return checks


def check_read_speed(data: Path) -> Check:
    start = time.monotonic()
    count, size = 0, 0
    for path in data.rglob("*.md"):
        size += len(path.read_bytes())
        count += 1
    seconds = time.monotonic() - start
    return Check("Read every .md file", True, f"{count} files, {size // 1024} KB, {seconds:.2f} s")


def check_clock(now: datetime) -> Check:
    local = datetime.now().astimezone()
    return Check("Clock", True, f"SAST {now:%Y-%m-%d %H:%M:%S}; this computer says {local:%H:%M:%S} ({local.tzname()})")


def check_tool_folder() -> Check:
    folder = Path(__file__).resolve().parent
    return Check("Tool folder", True, f"{folder} ({'writable' if os.access(folder, os.W_OK) else 'read only'})")


def sample_view(checks: list[Check], now: datetime) -> str:
    rows = "".join(
        f'<tr><td>{c.name}</td><td style="color:{"#0a7d32" if c.ok else "#c0123c"};font-weight:600">'
        f'{"Pass" if c.ok else "Fail"}</td></tr>'
        for c in checks
    )
    return (
        '<div style="font-family:system-ui,sans-serif;max-width:420px;border:1px solid #cfe3ea;'
        'border-radius:12px;padding:16px;background:#dff1f7;color:#06222e">'
        '<div style="font-weight:700;font-size:18px">CRM tool probe</div>'
        f'<div style="font-size:13px;margin-bottom:8px">{now:%Y-%m-%d %H:%M} SAST</div>'
        f'<table style="width:100%;font-size:14px;border-collapse:collapse">{rows}</table></div>'
    )


def run_probe(request: ProbeRequest) -> tuple[bool, str]:
    now = datetime.now(timezone.utc).astimezone(SAST)
    checks = [check_python(), check_input(request.text)]
    checks += check_write_replace_delete(request.data, now)
    checks += [check_read_speed(request.data), check_clock(now), check_tool_folder()]
    passed = all(c.ok for c in checks)
    lines = [f"# Probe result: {'PASS' if passed else 'FAIL'}", "", "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {c.name} | {'Pass' if c.ok else 'Fail'} | {c.detail} |" for c in checks]
    lines += ["", "## Sample view", "", "```html", sample_view(checks, now), "```"]
    return passed, "\n".join(lines)


def main(argv: list[str]) -> int:
    if argv[1:] != ["probe"]:
        print("Usage: python3 crm.py probe, with the request as JSON on standard input.", file=sys.stderr)
        return 2
    try:
        passed, report = run_probe(parse_probe_request(sys.stdin.read()))
    except Refused as e:
        print(f"Refused: {e}", file=sys.stderr)
        return 2
    print(report)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
