import re
from dataclasses import dataclass
from pathlib import Path

from files import NOTE_LINE, STAMP, TIMELINE_LINE, Entry, client_names, duplicates, entry_path, periods, read_entry, section
from profile import SLOT_VALUE, profile_path, read_values, slot_name
from rules import COMPLETE, PAGES, PATHS, Page, chip_order, fold, on_path, shown
from ticks import ticked_now

OLD_NOTE = re.compile(rf"### (?P<when>{STAMP}) — (?P<user>.+)")
TIMELINE = re.compile(rf"- (?P<when>{STAMP}) — (?P<user>.+?) — (?P<text>.+)")
LOG_ROW = re.compile(rf"\| (?P<when>{STAMP}) \| (?P<user>[^|]+?) \| [^|]*\| (?P<change>.+?) \|")


@dataclass(frozen=True)
class Note:
    text: str
    user: str
    when: str


@dataclass(frozen=True)
class EntryView:
    period: str
    status: tuple[str, ...]
    kpi: tuple[str, ...]
    complete: bool
    last_user: str
    last_when: str
    note: Note | None
    has_copy: bool


@dataclass(frozen=True)
class ClientView:
    name: str
    values: dict[str, str]
    folder: Path
    has_copy: bool


@dataclass(frozen=True)
class Event:
    when: str
    user: str
    where: str
    text: str


def old_notes(lines: list[str], start: int, end: int) -> list[Note]:
    found, i = [], start
    while i < end:
        head = OLD_NOTE.fullmatch(lines[i].strip())
        i += 1
        if not head:
            continue
        body = []
        while i < end and not lines[i].startswith("### ") and not TIMELINE_LINE.fullmatch(lines[i].strip()):
            text = lines[i].strip()
            if text and not text.startswith("Statuses at the time:"):
                body.append(text)
            i += 1
        found.append(Note(" / ".join(body), head.group("user"), head.group("when")))
    return found


def timeline(entry: Entry) -> list[tuple[Note, bool]]:
    lines = entry.lines
    span = section(lines, "## Notes")
    if span is None:
        return []
    found = [(n, True) for n in old_notes(lines, span[0] + 1, span[1])]
    for line in lines[span[0] + 1:span[1]]:
        match = TIMELINE.fullmatch(line.strip())
        if not match:
            continue
        written = NOTE_LINE.fullmatch(line.strip())
        text = written.group("text") if written else match.group("text")
        found.append((Note(text, match.group("user"), match.group("when")), bool(written)))
    return found


def latest_note(entry: Entry) -> Note | None:
    written = [n for n, is_note in timeline(entry) if is_note]
    return max(written, key=lambda n: n.when) if written else None


def entry_view(root: Path, folder: Path, page: Page, period: str) -> EntryView | None:
    path = entry_path(folder, page, period)
    entry = read_entry(root, path)
    if entry.text is None:
        return None
    ticks = ticked_now(entry, page)
    kpi = [t.option for t in ticks if page.kpi and t.option in page.kpi]
    status = [t.option for t in ticks if t.option != COMPLETE and t.option not in kpi]
    newest = max(ticks, key=lambda t: t.when, default=None)
    return EntryView(period, tuple(chip_order(page, status)), tuple(chip_order(page, kpi)),
                     any(t.option == COMPLETE for t in ticks), newest.user if newest else "",
                     newest.when if newest else "", latest_note(entry), bool(duplicates(path)))


def client_view(root: Path, name: str) -> ClientView:
    folder = root / "clients" / name
    path = profile_path(folder)
    return ClientView(name, read_values(read_entry(root, path)), folder, bool(duplicates(path)))


def all_clients(root: Path) -> list[ClientView]:
    return [client_view(root, n) for n in client_names(root)]


def page_entries(root: Path, client: ClientView, page: Page) -> list[EntryView]:
    found = [entry_view(root, client.folder, page, p) for p in periods(client.folder, page)]
    return [v for v in found if v is not None]


def is_active(client: ClientView) -> bool:
    return fold(client.values.get("Status", "")) == "active"


def is_provisional(client: ClientView) -> bool:
    return fold(client.values.get("Provisional tax", "")) == "yes"


def value(client: ClientView, field: str, names: dict[str, str]) -> str:
    raw = client.values.get(field, "")
    if raw and SLOT_VALUE.fullmatch(raw):
        return slot_name(raw, names)
    return raw or "–"


def ticked_set(view: EntryView) -> set[str]:
    return set(view.status) | ({COMPLETE} if view.complete else set())


def furthest(page: Page, view: EntryView) -> int | None:
    reached = [i for i, step in enumerate(PATHS[page.name]) if ticked_set(view) & set(step.options)]
    return max(reached) if reached else None


def still_to_happen(page: Page, view: EntryView) -> tuple[list[str], list[str]]:
    steps = PATHS[page.name]
    top = furthest(page, view)
    after = [s.label for s in steps[(top + 1 if top is not None else 0):]]
    gap = [s.label for s in steps[:top or 0] if not ticked_set(view) & set(s.options)]
    return after, gap


def side(page: Page, view: EntryView) -> list[str]:
    return [o for o in view.status if not on_path(page, o)]


def short(text: str, limit: int = 80) -> str:
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def mmdd(when: str) -> str:
    return f"{when[5:7]}/{when[8:10]}"


def chips(page: Page, view: EntryView, names: dict[str, str]) -> list[dict]:
    sides = set(side(page, view))
    found = [{"text": shown(o, names), "kpi": False, "cls": "side" if o in sides else ""} for o in view.status]
    return found + [{"text": shown(o, names), "kpi": True, "cls": "kpi"} for o in view.kpi]


def activity(root: Path, client: ClientView) -> list[Event]:
    events = []
    for page in PAGES:
        for period in periods(client.folder, page):
            entry = read_entry(root, entry_path(client.folder, page, period))
            where = period if page.per_period else f"{page.name} {period}"
            events += [Event(n.when, n.user, where, f"Note: {n.text}" if is_note else n.text)
                       for n, is_note in timeline(entry)]
    for path in sorted(client.folder.glob(f"{client.name} – Log*.md")):
        for line in path.read_text(encoding="utf-8").splitlines():
            row = LOG_ROW.fullmatch(line.strip())
            if row:
                events.append(Event(row.group("when"), row.group("user").strip(), "Profile", row.group("change").strip()))
    return sorted(events, key=lambda e: e.when, reverse=True)
