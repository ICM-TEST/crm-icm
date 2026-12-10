#!/usr/bin/env python3
import hashlib
import json
import re
import sys
from pathlib import Path

from clock import now_sast
from files import (Entry, client_folder, client_names, data_root, duplicates, entry_path, make_folder, notes_tail,
                   page_context, periods, read_entry, read_names, read_profile, save, year_context)
from first_run import build, parse_names, readback
from probe import parse_probe_request, run_probe
from rules import PAGES, Refused, check_name, check_period, find_page, resolve_option, shown
from ticks import Request, apply_plan, make_plan, summary, ticked_now

SYSTEM_ROOT = Path(__file__).resolve().parent.parent
VERSION_FIELD = re.compile(r"^version: (\S+)$", re.M)
MANIFEST_ROW = re.compile(r"\| `(?P<path>[^`]+)` \| (?P<sha>[0-9a-f]{64}) \|")
UPDATING = "The system is updating. Try again in a minute."
OK, CHANGED, REFUSED, NOT_READY = 0, 1, 2, 3


class NotReady(Exception):
    pass


def check_deployment(root: Path) -> None:
    manifest = root / "deployed.md"
    if not manifest.is_file():
        if (root / ".git").exists():
            return
        raise NotReady("This copy of the system has no deployed.md, so it can't be trusted. Contact your system provider.")
    rows = MANIFEST_ROW.findall(manifest.read_text(encoding="utf-8"))
    if not rows:
        raise NotReady(UPDATING)
    for relative, sha in rows:
        path = root / relative
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise NotReady(UPDATING)


def read_request(raw: str, allowed: set[str], required: set[str]) -> dict:
    try:
        body = json.loads(raw)
    except json.JSONDecodeError as e:
        raise Refused(f"The request is not valid JSON: {e.msg}, line {e.lineno}.") from None
    if not isinstance(body, dict):
        raise Refused("The request must be one JSON object.")
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise Refused(f"Unknown field(s): {', '.join(unknown)}.")
    missing = sorted(k for k in required if k not in body)
    if missing:
        raise Refused(f"Missing field(s): {', '.join(missing)}.")
    return body


def text_field(body: dict, key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value.strip():
        raise Refused(f'"{key}" must be text.')
    return value


def list_field(body: dict, key: str) -> tuple[str, ...]:
    value = body.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise Refused(f'"{key}" must be a list of statuses.')
    return tuple(value)


def find_client(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    typed = " ".join(text_field(body, "name").split())[:80]
    names = client_names(root)
    exact = [n for n in names if n.casefold() == typed.casefold()]
    if exact:
        return OK, f"Found: {exact[0]}"
    words = typed.casefold().split()
    close = [n for n in names if all(any(w.startswith(t) for w in n.casefold().split()) for t in words)]
    if len(close) == 1:
        return OK, f"Closest match: {close[0]}. Check it's the right client."
    if close:
        return OK, "Several clients match:\n" + "\n".join(f"- {n}" for n in close[:20])
    return OK, f'No client matches "{typed}".'


def slot_display(value: str, names: dict[str, str]) -> str:
    match = re.fullmatch(r"(?P<slot>(?:Practitioner|Office) \d)(?: \((?P<name>.+)\))?", value)
    if not match:
        return value or "not set"
    return match.group("name") or names.get(match.group("slot"), match.group("slot"))


def show(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    folder = client_folder(root, text_field(body, "client"))
    names = read_names(root)
    if "page" in body:
        page = find_page(text_field(body, "page"))
        period = check_period(page, text_field(body, "period"))
        entry = read_entry(root, entry_path(folder, page, period))
        title = f"{folder.name} · {period if page.per_period else f'{page.name} {period}'}"
        if entry.text is None:
            return OK, f"{title}\nNothing recorded yet."
        lines = [title]
        current = ticked_now(entry, page)
        lines += [f"- {shown(t.option, names)}, set by {t.user}, {t.when}" for t in current] or ["Nothing ticked."]
        version = entry.version()
        if version:
            lines.append(f"Last saved {version[0]} by {version[1]}.")
        tail = notes_tail(entry, 5)
        if tail:
            lines += ["Latest notes:"] + tail
        copies = duplicates(entry.path)
        if copies:
            lines.append(f"Duplicate copies to merge: {', '.join(copies)}")
        return OK, "\n".join(lines)
    profile = read_profile(folder)
    lines = [folder.name, " · ".join([
        f"Status: {profile.get('Status', 'not set')}",
        f"Practitioner: {slot_display(profile.get('Assigned tax practitioner', ''), names)}",
        f"Office: {slot_display(profile.get('Office', ''), names)}",
        f"Provisional tax: {profile.get('Provisional tax', 'not set')}",
    ])]
    for page in PAGES:
        found = periods(folder, page)
        if not found:
            lines.append(f"{page.name}: nothing yet")
            continue
        latest = read_entry(root, entry_path(folder, page, found[-1]))
        current = ticked_now(latest, page)
        ticked = ", ".join(shown(t.option, names) for t in current) or "nothing ticked"
        lines.append(f"{page.name}: {', '.join(found)}. Latest, {found[-1]}: {ticked}.")
    return OK, "\n".join(lines)


def tick_request(body: dict, root: Path, names: dict[str, str], user: str):
    folder = client_folder(root, text_field(body, "client"))
    page = find_page(text_field(body, "page"))
    period = check_period(page, text_field(body, "period"))
    complete = body.get("complete")
    if complete is not None and not isinstance(complete, bool):
        raise Refused('"complete" must be true, false or left out.')
    tick = tuple(resolve_option(s, page, names, user) for s in list_field(body, "tick"))
    untick = tuple(resolve_option(s, page, names, user) for s in list_field(body, "untick"))
    if not tick and not untick and complete is None:
        raise Refused("Nothing asked: give statuses to tick or untick, or complete.")
    if page.per_period and not (folder / page.name).is_dir():
        if read_profile(folder).get("Provisional tax", "").casefold() != "yes":
            raise Refused(f"{folder.name}'s provisional tax is No, so there's no Provisional Tax page.")
    return folder, Request(folder.name, page, period, tick, untick, complete)


TICK_FIELDS = {"data", "user", "client", "page", "period", "tick", "untick", "complete"}


def plan(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    user = check_name(text_field(body, "user"), "user name")
    names = read_names(root)
    folder, request = tick_request(body, root, names, user)
    entry = read_entry(root, entry_path(folder, request.page, request.period))
    copies = duplicates(entry.path)
    if copies:
        raise Refused(f"This entry has a duplicate copy ({', '.join(copies)}). It must be merged before any change.")
    result = make_plan(entry, request, names)
    if result.empty:
        return OK, result.readback
    return OK, f"{result.readback}\n\nBase: {entry.base}"


def apply(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    user = check_name(text_field(body, "user"), "user name")
    base = text_field(body, "base")
    names = read_names(root)
    folder, request = tick_request(body, root, names, user)
    path = entry_path(folder, request.page, request.period)
    entry = read_entry(root, path)
    copies = duplicates(path)
    if copies:
        raise Refused(f"This entry has a duplicate copy ({', '.join(copies)}). It must be merged before any change.")
    if entry.base != base:
        return CHANGED, changed_message(entry, request, names)
    result = make_plan(entry, request, names)
    if result.empty:
        raise Refused("Nothing to change.")
    now = now_sast()
    new_text = apply_plan(entry, request, result, names, user, now)
    make_folder(root, folder / request.page.name, page_context(folder.name, request.page))
    make_folder(root, path.parent, year_context(folder.name, request.page, request.period))
    if not save(root, path, new_text, base):
        return CHANGED, changed_message(read_entry(root, path), request, names)
    return OK, summary(Entry(path, new_text), request, names)


def changed_message(entry: Entry, request: Request, names: dict[str, str]) -> str:
    version = entry.version()
    if entry.text is None:
        who = "It was removed after the read-back."
    elif version:
        who = f"It was last saved {version[0]} by {version[1]}, after the read-back."
    else:
        who = "It was changed by hand after the read-back."
    lines = ["Not saved: this entry changed after the read-back.", who, "", "Here it is now:"]
    result = make_plan(entry, request, names)
    lines.append(result.readback)
    if not result.empty:
        lines += ["", f"Base: {entry.base}"]
    return "\n".join(lines)


def setup(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    user = check_name(text_field(body, "user"), "user name")
    names = parse_names(body)
    confirm = body.get("confirm", False)
    if not isinstance(confirm, bool):
        raise Refused('"confirm" must be true or false.')
    if not confirm:
        return OK, readback(names) + "\n\nNothing is written until this runs again with \"confirm\": true."
    build(root, SYSTEM_ROOT / "workspace" / "templates" / "drive-context", names, now_sast(), user)
    return OK, "The CRM is set up. Staff can add their first client once Google Drive has synced it to their Mac."


def version(body: dict) -> tuple[int, str]:
    match = VERSION_FIELD.search((SYSTEM_ROOT / "workspace" / "version.md").read_text(encoding="utf-8"))
    number = match.group(1) if match else "unknown"
    manifest = SYSTEM_ROOT / "deployed.md"
    if not manifest.is_file():
        return OK, f"Version {number}, development copy (not deployed)."
    rows = MANIFEST_ROW.findall(manifest.read_text(encoding="utf-8"))
    deployed = re.search(r"^- Deployed: (.+)$", manifest.read_text(encoding="utf-8"), re.M)
    when = deployed.group(1) if deployed else "an unknown date"
    return OK, f"Version {number}, deployed {when}. All {len(rows)} system files match their fingerprints."


def probe(body: dict) -> tuple[int, str]:
    passed, report = run_probe(parse_probe_request(body))
    return (OK if passed else CHANGED), report


COMMANDS = {
    "find-client": (find_client, {"data", "name"}, {"data", "name"}),
    "show": (show, {"data", "client", "page", "period"}, {"data", "client"}),
    "plan": (plan, TICK_FIELDS, {"data", "user", "client", "page", "period"}),
    "apply": (apply, TICK_FIELDS | {"base"}, {"data", "user", "client", "page", "period", "base"}),
    "setup": (setup, {"data", "user", "staff", "practitioners", "offices", "confirm"}, {"data", "user", "staff"}),
    "version": (version, set(), set()),
    "probe": (probe, {"data", "text"}, {"data", "text"}),
}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in COMMANDS:
        print(f"Usage: python3 -B crm.py <{'|'.join(COMMANDS)}>, with the request as JSON on standard input.",
              file=sys.stderr)
        return REFUSED
    handler, allowed, required = COMMANDS[argv[1]]
    try:
        if argv[1] != "probe":
            check_deployment(SYSTEM_ROOT)
        code, text = handler(read_request(sys.stdin.read(), allowed, required))
    except NotReady as e:
        print(str(e))
        return NOT_READY
    except Refused as e:
        print(f"Refused: {e}")
        return REFUSED
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
