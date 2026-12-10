#!/usr/bin/env python3
import hashlib
import re
import sys
from pathlib import Path

from bulk import BULK_FIELDS, UNDO_FIELDS, prepare_bulk, prepare_undo
from clock import now_sast
from drafts import Draft
from files import (client_folder, client_names, data_root, duplicates, entry_path, notes_tail, periods, read_entry,
                   read_names, read_profile)
from first_run import build, parse_names, readback
from maintenance import check, import_clients, migrate
from merge import MERGE_FIELDS, prepare_merge
from notes import FIX_FIELDS, prepare_fix_note
from probe import parse_probe_request, run_probe
from profile import NEW_CLIENT_FIELDS, PROFILE_FIELDS, prepare_new_client, prepare_profile, slot_name
from reports import REPORT_FIELDS, card, client_activity, report
from request import check_keys, read_json, text_field
from rules import PAGES, Refused, check_name, check_period, find_page, shown
from ticks import ENTRY_FIELDS, prepare_entry, ticked_now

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
        tail = notes_tail(entry, len(entry.lines))
        if tail:
            lines += ["Notes:"] + tail
        copies = duplicates(entry.path)
        if copies:
            lines.append(f"Duplicate copies to merge: {', '.join(copies)}")
        return OK, "\n".join(lines)
    profile = read_profile(folder)
    lines = [folder.name, " · ".join([
        f"Status: {profile.get('Status', 'not set')}",
        f"Practitioner: {slot_name(profile.get('Assigned tax practitioner', ''), names)}",
        f"Office: {slot_name(profile.get('Office', ''), names)}",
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


CHANGES = {
    "entry": (prepare_entry, {"client", "page", "period"} | ENTRY_FIELDS, {"client", "page", "period"}),
    "fix-note": (prepare_fix_note, FIX_FIELDS, {"client", "page", "period", "at"}),
    "profile": (prepare_profile, PROFILE_FIELDS, {"client", "fields"}),
    "new-client": (prepare_new_client, NEW_CLIENT_FIELDS, {"client", "fields"}),
    "merge": (prepare_merge, MERGE_FIELDS, {"client", "file"}),
    "bulk": (prepare_bulk, BULK_FIELDS, {"page", "period"}),
    "undo": (prepare_undo, UNDO_FIELDS, set()),
}
CHANGE_FIELDS = {"data", "user", "change"}
ALL_CHANGE_FIELDS = CHANGE_FIELDS | {"base"} | set().union(*(allowed for _, allowed, _ in CHANGES.values()))


def prepare(body: dict) -> Draft:
    kind = text_field(body, "change")
    if kind not in CHANGES:
        raise Refused(f'"change" must be one of {", ".join(CHANGES)}, not "{kind}".')
    handler, allowed, required = CHANGES[kind]
    check_keys(body, allowed | CHANGE_FIELDS | {"base"}, required | CHANGE_FIELDS)
    root = data_root(text_field(body, "data"))
    user = check_name(text_field(body, "user"), "user name")
    return handler(body, root, read_names(root), user)


def plan(body: dict) -> tuple[int, str]:
    if "base" in body:
        raise Refused('"base" belongs to apply, not plan.')
    draft = prepare(body)
    return OK, draft.readback if draft.empty else f"{draft.readback}\n\nBase: {draft.base}"


def apply(body: dict) -> tuple[int, str]:
    base = text_field(body, "base")
    draft = prepare(body)
    if draft.base != base:
        return CHANGED, changed_message(draft)
    if draft.empty:
        raise Refused("Nothing to save: the read-back has nothing to change, or questions still to answer.")
    message = draft.write(now_sast())
    if message is None:
        return CHANGED, changed_message(prepare(body))
    return OK, message


def changed_message(draft: Draft) -> str:
    if not draft.exists:
        who = "Someone else changed it after the read-back."
    elif draft.version:
        who = f"It was last saved {draft.version[0]} by {draft.version[1]}, after the read-back."
    else:
        who = "It was changed by hand after the read-back."
    lines = [f"Not saved: this {draft.subject} changed after the read-back.", who, "", "Here it is now:", draft.readback]
    if not draft.empty:
        lines += ["", f"Base: {draft.base}"]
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


def show_card(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    return OK, card(body, root, read_names(root), now_sast())


def show_report(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    return OK, report(body, root, read_names(root), now_sast())


def show_activity(body: dict) -> tuple[int, str]:
    return OK, client_activity(body, data_root(text_field(body, "data")))


def run_check(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    return OK, check(body, root, read_names(root), now_sast())


def run_migrate(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    return OK, migrate(body, root, read_names(root), now_sast())


def run_import(body: dict) -> tuple[int, str]:
    root = data_root(text_field(body, "data"))
    return OK, import_clients(body, root, read_names(root), now_sast())


def probe(body: dict) -> tuple[int, str]:
    passed, report = run_probe(parse_probe_request(body))
    return (OK if passed else CHANGED), report


COMMANDS = {
    "find-client": (find_client, {"data", "name"}, {"data", "name"}),
    "show": (show, {"data", "client", "page", "period"}, {"data", "client"}),
    "card": (show_card, {"data", "user", "client"}, {"data", "user", "client"}),
    "report": (show_report, REPORT_FIELDS, {"data", "user", "type"}),
    "activity": (show_activity, {"data", "client"}, {"data", "client"}),
    "plan": (plan, ALL_CHANGE_FIELDS, CHANGE_FIELDS),
    "apply": (apply, ALL_CHANGE_FIELDS, CHANGE_FIELDS | {"base"}),
    "setup": (setup, {"data", "user", "staff", "practitioners", "offices", "confirm"}, {"data", "user", "staff"}),
    "check": (run_check, {"data"}, {"data"}),
    "migrate": (run_migrate, {"data", "user", "confirm"}, {"data", "user"}),
    "import": (run_import, {"data", "csv", "mapping", "values", "confirm"}, {"data", "csv", "mapping"}),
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
        body = read_json(sys.stdin.read())
        check_keys(body, allowed, required)
        code, text = handler(body)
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
