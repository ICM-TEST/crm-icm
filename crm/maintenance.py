import csv
from datetime import datetime, timedelta
from pathlib import Path

from batches import FOLDER as BATCHES
from contexts import client_context, page_context
from files import (DUPLICATE_SUFFIX, FIELD_LINE, TICK_LINE, TIMELINE_LINE, VERSION_LINE, client_names, entry_name,
                   inside, read_entry, save, section)
from profile import FIELDS, SLOT_VALUE, append_log, check_value, find_field, new_profile_text, profile_path, slot_name
from request import map_field, text_field
from rules import PAGES, Page, Refused, check_name, fold, option_from_stored, period_sort_key
from views import OLD_NOTE

IGNORED = {".DS_Store", "Icon\r", "desktop.ini"}
BATCH_DAYS = 90
LISTED = 20
IMPORT_USER = "Import"
IMPORT_LINE = "Imported from the old CRM"


def listing(title: str, items: list[str]) -> list[str]:
    if not items:
        return []
    shown = [f"- {i}" for i in items[:LISTED]]
    more = [f"- and {len(items) - LISTED} more"] if len(items) > LISTED else []
    return ["", f"{title}: {len(items)}"] + shown + more


def is_copy(path: Path) -> bool:
    return bool(DUPLICATE_SUFFIX.search(path.stem)) or "conflict" in path.stem.lower()


def profile_problems(root: Path, folder: Path, names: dict[str, str]) -> list[str]:
    entry = read_entry(root, profile_path(folder))
    if entry.text is None:
        return [f"{folder.name}: no profile file"]
    found = []
    if not entry.version():
        found.append(f"{folder.name}: profile has no Version line")
    keys = {}
    for line in entry.lines:
        match = FIELD_LINE.fullmatch(line.strip())
        if match:
            keys[match.group("key").removesuffix(" (sensitive)").strip()] = match.group("value").strip()
    for field in FIELDS:
        have = keys.get(field.name, "")
        if field.kind == "choice" and have and have not in field.options:
            found.append(f"{folder.name}: {field.name} is \"{have}\", not one of the options")
        if field.kind == "slot" and have:
            slot = SLOT_VALUE.fullmatch(have)
            if not slot or slot.group("slot") not in field.options:
                found.append(f"{folder.name}: {field.name} is \"{have}\", not a slot")
    if not keys.get("Status"):
        found.append(f"{folder.name}: profile has no Status")
    return found


def entry_problems(root: Path, path: Path, page: Page) -> tuple[list[str], bool]:
    entry = read_entry(root, path)
    where = f"{path.parent.parent.parent.name} · {page.name} {path.parent.name}"
    found = [] if entry.version() else [f"{where}: no Version line"]
    for heading in ("## Status box", "## KPI box"):
        span = section(entry.lines, heading)
        for line in entry.lines[span[0] + 1:span[1]] if span else []:
            tick = TICK_LINE.fullmatch(line.strip())
            if line.strip().startswith("- ") and (not tick or not option_from_stored(tick.group("text"), page)):
                found.append(f"{where}: \"{line.strip()}\" is not a tick the tool can read")
    old = any(OLD_NOTE.fullmatch(line.strip()) for line in entry.lines)
    return found, old


def check(body: dict, root: Path, names: dict[str, str], now: datetime) -> str:
    copies, strays, profiles, entries, old_format, folders = [], [], [], [], [], []
    for path in sorted((root / "clients").rglob("*")):
        relative = str(path.relative_to(root))
        if path.name in IGNORED:
            continue
        if path.is_file() and path.suffix != ".md":
            strays.append(relative)
        elif path.is_file() and is_copy(path):
            copies.append(relative)
    for name in client_names(root):
        folder = root / "clients" / name
        profiles += profile_problems(root, folder, names)
        for page in PAGES:
            page_folder = folder / page.name
            if not page_folder.is_dir():
                continue
            for year in sorted(p for p in page_folder.iterdir() if p.is_dir()):
                if period_sort_key(year.name) == (0, 0):
                    folders.append(f"{name} · {page.name}/{year.name}: not a year or period")
                    continue
                path = year / entry_name(name, page, year.name)
                if not path.is_file():
                    continue
                problems, old = entry_problems(root, path, page)
                entries += problems
                if old:
                    old_format.append(f"{name} · {page.name} {year.name}")
    cutoff = now - timedelta(days=BATCH_DAYS)
    old_batches = []
    for record in sorted((root / BATCHES).rglob("Batch – *.md")) if (root / BATCHES).is_dir() else []:
        stamp = record.stem.split(" – ")[1]
        if datetime.strptime(stamp, "%Y-%m-%d %H-%M-%S") < cutoff.replace(tzinfo=None):
            old_batches.append(str(record.relative_to(root)))
    lines = [f"Check of {len(client_names(root))} clients, {now:%Y-%m-%d %H:%M}."]
    lines += listing("Duplicate copies to merge", copies)
    lines += listing("Files that aren't .md (the tool never reads them)", strays)
    lines += listing("Folders the tool doesn't recognise", folders)
    lines += listing("Profiles that need fixing", profiles)
    lines += listing("Entries that need fixing", entries)
    lines += listing("Entries with notes in the old format (run migrate)", old_format)
    lines += listing(f"Batch records older than {BATCH_DAYS} days (an administrator may delete them)", old_batches)
    if len(lines) == 1:
        lines.append("Everything matches the format. Nothing to do.")
    return "\n".join(lines)


def migrate_text(lines: list[str]) -> list[str] | None:
    span = section(lines, "## Notes")
    if span is None or not any(OLD_NOTE.fullmatch(line.strip()) for line in lines[span[0] + 1:span[1]]):
        return None
    converted, keep, i = [], [], span[0] + 1
    while i < span[1]:
        head = OLD_NOTE.fullmatch(lines[i].strip())
        if not head:
            if TIMELINE_LINE.fullmatch(lines[i].strip()):
                keep.append(lines[i].strip())
            elif lines[i].strip() and not lines[i].strip().startswith("<!--"):
                keep.append(lines[i].strip())
            i += 1
            continue
        i += 1
        body, then = [], ""
        while i < span[1] and not lines[i].startswith("### ") and not TIMELINE_LINE.fullmatch(lines[i].strip()):
            text = lines[i].strip()
            if text.startswith("Statuses at the time:"):
                then = text.removeprefix("Statuses at the time:").strip()
            elif text:
                body.append(text)
            i += 1
        note = " / ".join(body) or "(empty note)"
        suffix = f" (statuses then: {then})" if then else ""
        converted.append(f"- {head.group('when')} — {head.group('user')} — Note: {note}{suffix}")
    timeline = sorted(converted + [k for k in keep if TIMELINE_LINE.fullmatch(k)], key=lambda line: line[2:18])
    other = [k for k in keep if not TIMELINE_LINE.fullmatch(k)]
    return lines[:span[0] + 1] + [""] + other + timeline + [""] + lines[span[1]:]


def migrate(body: dict, root: Path, names: dict[str, str], now: datetime) -> str:
    user = check_name(text_field(body, "user"), "user name")
    confirm = body.get("confirm", False)
    if not isinstance(confirm, bool):
        raise Refused('"confirm" must be true or false.')
    todo = []
    for name in client_names(root):
        for path in sorted((root / "clients" / name).glob("*/*/* – *.md")):
            if is_copy(path):
                continue
            entry = read_entry(root, path)
            new = migrate_text(entry.lines)
            if new is not None:
                todo.append((path, entry, new))
    if not todo:
        return "Nothing to migrate: every entry already uses the timeline."
    if not confirm:
        names_list = [f"{p.parent.parent.parent.name} · {p.parent.parent.name} {p.parent.name}" for p, _, _ in todo]
        return "\n".join([f"Old-format notes found in {len(todo)} entries. Each becomes timeline lines, "
                          "keeping its time, user, text and status snapshot."] + listing("Entries", names_list)[1:] +
                         ["", "Nothing is written until this runs again with \"confirm\": true."])
    done, changed = 0, []
    for path, entry, new in todo:
        lines = list(new)
        if len(lines) > 1 and VERSION_LINE.fullmatch(lines[1]):
            lines[1] = f"Version: {now:%Y-%m-%d %H:%M:%S} — {user}"
        if save(root, path, "\n".join(lines).rstrip("\n") + "\n", entry.base):
            done += 1
        else:
            changed.append(path.name)
    message = [f"Migrated {done} entries."]
    message += listing("Changed during the migration, left as they were (run migrate again)", changed)
    return "\n".join(message)


def import_value(field, raw: str, names: dict[str, str]) -> str:
    value = check_value(field, raw, names)
    accepted = {fold(value)}
    if field.kind == "slot":
        slot = SLOT_VALUE.fullmatch(value)
        accepted |= {fold(slot.group("slot")), fold(slot_name(value, names))}
    if fold(raw) not in accepted:
        raise Refused(f'"{raw}" is close to {slot_name(value, names) if field.kind == "slot" else value}, '
                      "but not exact. Fix it in the CSV or the mapping.")
    return value


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise Refused(f"No CSV file at {path}.")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [{k.strip(): (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(handle)]


def import_clients(body: dict, root: Path, names: dict[str, str], now: datetime) -> str:
    confirm = body.get("confirm", False)
    if not isinstance(confirm, bool):
        raise Refused('"confirm" must be true or false.')
    mapping = {column: find_field(field) for column, field in map_field(body, "mapping").items()}
    translations = body.get("values", {})
    if not isinstance(translations, dict) or not all(
            isinstance(v, dict) and all(isinstance(a, str) and isinstance(b, str) for a, b in v.items())
            for v in translations.values()):
        raise Refused('"values" must map a field to its old and new values, for example '
                      '{"Client type": {"Yachtie": "Crew Yachty"}}.')
    translate = {find_field(k).name: v for k, v in translations.items()}
    if "Name" not in {f.name for f in mapping.values()}:
        raise Refused('The mapping needs a column for "Name".')
    rows = read_rows(Path(text_field(body, "csv")).expanduser())
    unknown = sorted(set(mapping) - set(rows[0])) if rows else []
    if unknown:
        raise Refused(f"The CSV has no column named: {', '.join(unknown)}.")
    existing = {fold(n) for n in client_names(root)}
    seen: dict[str, int] = {}
    problems, already, ready = [], [], []
    for number, row in enumerate(rows, start=2):
        values, row_problems = {"Income tax": "Yes", "Status": "Active"}, []
        for column, field in mapping.items():
            raw = row.get(column, "")
            raw = translate.get(field.name, {}).get(raw, raw)
            if not raw:
                continue
            if field.name == "Name":
                try:
                    values["Name"] = check_name(raw, "client name")
                except Refused as e:
                    row_problems.append(str(e))
                continue
            try:
                values[field.name] = import_value(field, raw, names)
            except Refused as e:
                row_problems.append(f"{column}: {e}")
        name = values.get("Name", "")
        for needed in ("Name", "Income tax number", "Provisional tax", "Sign-up"):
            if not values.get(needed) and not (needed == "Name" and row_problems):
                row_problems.append(f"no {needed}")
        if name and fold(name) in seen:
            row_problems.append(f"same name as row {seen[fold(name)]}")
        if name:
            seen.setdefault(fold(name), number)
        if row_problems:
            problems.append(f"Row {number} ({name or 'no name'}): {'; '.join(p.rstrip('.') for p in row_problems)}.")
        elif fold(name) in existing:
            already.append(name)
        else:
            ready.append(values)
    report = [f"CSV rows: {len(rows)}. Ready to load: {len(ready)}."]
    report += listing("Rows to fix (nothing is guessed)", problems)
    report += listing("Already on the Drive, never overwritten", already)
    if not confirm:
        return "\n".join(report + ["", "Nothing is written until this runs again with \"confirm\": true, "
                                       "and only once there are no rows to fix."])
    if problems:
        raise Refused(f"{len(problems)} rows still need fixing. Nothing was loaded.")
    for values in ready:
        name = values["Name"]
        folder = inside(root, root / "clients" / name)
        folder.mkdir()
        save(root, folder / "CONTEXT.md", client_context(name), "new")
        save(root, profile_path(folder), new_profile_text(name, values, IMPORT_USER, now), "new")
        append_log(root, folder, IMPORT_USER, now, [IMPORT_LINE])
        for page in PAGES:
            if not page.per_period or values.get("Provisional tax") == "Yes":
                (folder / page.name).mkdir()
                save(root, folder / page.name / "CONTEXT.md", page_context(name, page), "new")
    return f"Loaded {len(ready)} clients." + (f" Skipped {len(already)} already on the Drive." if already else "")
