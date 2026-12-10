import hashlib
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from rules import COMPLETE, Page, Refused, check_name, option_from_stored, period_sort_key

DATA_FOLDER_NAME = "CLAUDE WORKSPACE FILES"
SEP = " – "
TICK_LINE = re.compile(r"- (?P<text>.+?) — set by (?P<user>.+?), (?P<when>\d{4}-\d{2}-\d{2} \d{2}:\d{2})")
COMPLETE_TICKED = re.compile(r"- Set As Complete: ticked — set by (?P<user>.+?), (?P<when>\d{4}-\d{2}-\d{2} \d{2}:\d{2})")
COMPLETE_LINE = re.compile(r"- Set As Complete: .*")
VERSION_LINE = re.compile(r"Version: (?P<when>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) — (?P<user>.+)")
NAMES_ROW = re.compile(r"\|\s*(?P<slot>(?:Staff|Practitioner|Office) \d)\s*\|\s*(?P<name>[^|]*?)\s*\|")
FIELD_LINE = re.compile(r"- (?P<key>[^:]+): (?P<value>.*)")
DUPLICATE_SUFFIX = re.compile(r" \(\d+\)")


@dataclass(frozen=True)
class Tick:
    option: str
    text: str
    user: str
    when: str


@dataclass(frozen=True)
class Entry:
    path: Path
    text: str | None

    @property
    def lines(self) -> list[str]:
        return self.text.splitlines() if self.text is not None else []

    @property
    def base(self) -> str:
        return fingerprint(self.text)

    def version(self) -> tuple[str, str] | None:
        for line in self.lines[:3]:
            match = VERSION_LINE.fullmatch(line)
            if match:
                return match.group("when"), match.group("user")
        return None


def fingerprint(text: str | None) -> str:
    return "new" if text is None else hashlib.sha256(text.encode("utf-8")).hexdigest()


def data_root(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise Refused(f"The data path must be a full path, not {value!r}.")
    if path.name != DATA_FOLDER_NAME:
        raise Refused(f"The data path must end in the folder {DATA_FOLDER_NAME!r}, not {path.name!r}.")
    if not path.is_dir():
        raise Refused(f"No folder at {value!r}.")
    return path.resolve()


def inside(root: Path, path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(root):
        raise Refused("That path is outside the CRM folder.")
    return resolved


def read_names(root: Path) -> dict[str, str]:
    path = root / "lists" / "names.md"
    if not path.is_file():
        raise Refused("lists/names.md is missing: the CRM hasn't been set up.")
    names = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = NAMES_ROW.fullmatch(line.strip())
        if match and match.group("name"):
            names[match.group("slot")] = match.group("name")
    return names


def client_names(root: Path) -> list[str]:
    folder = root / "clients"
    if not folder.is_dir():
        raise Refused("The clients folder is missing: the CRM hasn't been set up.")
    return sorted(p.name for p in folder.iterdir() if p.is_dir() and not p.name.startswith("."))


def client_folder(root: Path, name: str) -> Path:
    name = check_name(name, "client name")
    if name not in client_names(root):
        raise Refused(f'No client folder is named exactly "{name}". Use find-client first.')
    return inside(root, root / "clients" / name)


def read_profile(folder: Path) -> dict[str, str]:
    path = folder / f"{folder.name}{SEP}Profile.md"
    if not path.is_file():
        return {}
    fields = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = FIELD_LINE.fullmatch(line.strip())
        if match:
            fields.setdefault(match.group("key").strip(), match.group("value").strip())
    return fields


def entry_name(client: str, page: Page, period: str) -> str:
    return f"{client}{SEP}{period}.md" if page.per_period else f"{client}{SEP}{page.name} {period}.md"


def entry_path(folder: Path, page: Page, period: str) -> Path:
    return folder / page.name / period / entry_name(folder.name, page, period)


def read_entry(root: Path, path: Path) -> Entry:
    path = inside(root, path)
    return Entry(path, path.read_text(encoding="utf-8") if path.is_file() else None)


def duplicates(path: Path) -> list[str]:
    if not path.parent.is_dir():
        return []
    found = []
    for other in path.parent.iterdir():
        if other == path or other.suffix != ".md" or not other.stem.startswith(path.stem):
            continue
        rest = other.stem[len(path.stem):]
        if DUPLICATE_SUFFIX.fullmatch(rest) or "conflict" in rest.lower():
            found.append(other.name)
    return sorted(found)


def periods(folder: Path, page: Page) -> list[str]:
    page_folder = folder / page.name
    if not page_folder.is_dir():
        return []
    found = [p.name for p in page_folder.iterdir() if p.is_dir() and period_sort_key(p.name) != (0, 0)]
    return sorted(found, key=period_sort_key)


def section(lines: list[str], heading: str) -> tuple[int, int] | None:
    start = next((i for i, line in enumerate(lines) if line.strip() == heading), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return start, end


def ticks(entry: Entry, page: Page, heading: str) -> list[Tick]:
    lines = entry.lines
    span = section(lines, heading)
    if span is None:
        return []
    found = []
    for line in lines[span[0] + 1:span[1]]:
        match = TICK_LINE.fullmatch(line.strip())
        if match:
            option = option_from_stored(match.group("text"), page)
            if option:
                found.append(Tick(option, match.group("text"), match.group("user"), match.group("when")))
    return found


def complete_tick(entry: Entry) -> Tick | None:
    for line in entry.lines:
        match = COMPLETE_TICKED.fullmatch(line.strip())
        if match:
            return Tick(COMPLETE, COMPLETE, match.group("user"), match.group("when"))
    return None


def notes_tail(entry: Entry, count: int) -> list[str]:
    lines = entry.lines
    span = section(lines, "## Notes")
    if span is None:
        return []
    body = [line for line in lines[span[0] + 1:span[1]] if line.strip() and not line.strip().startswith("<!--")]
    return body[-count:]


def stamp(now: datetime) -> str:
    return f"{now:%Y-%m-%d %H:%M}"


def version_line(now: datetime, user: str) -> str:
    return f"Version: {now:%Y-%m-%d %H:%M:%S} — {user}"


def new_entry_text(client: str, page: Page, period: str) -> str:
    title = f"# {client}{SEP}{period}" if page.per_period else f"# {client}{SEP}{page.name} {period}"
    parts = [title, "", f"- Client: {client}", f"- Page: {page.name}", f"- Year or period: {period}", "",
             "## Status box", ""]
    if page.kpi is not None:
        parts += ["## KPI box", ""]
    parts += ["## Complete box", "", "- Set As Complete: not ticked", "", "## Notes", ""]
    return "\n".join(parts) + "\n"


def year_context(client: str, page: Page, period: str) -> str:
    kind = "period" if page.per_period else "tax year"
    return (
        f"# CONTEXT: {page.name} {period}\n\n"
        f"This folder holds {client}'s {page.name} entry for {kind} {period}.\n\n"
        "| Item | What it is |\n|---|---|\n"
        f"| `{entry_name(client, page, period)}` | The entry: statuses ticked, with who set them and when, "
        "the Set As Complete tick, and the notes |\n\n"
        "One entry per folder.\n"
    )


def page_context(client: str, page: Page) -> str:
    kind = "period" if page.per_period else "tax year"
    return (
        f"# CONTEXT: {page.name}\n\n"
        f"This folder holds {client}'s {page.name} history.\n\n"
        f"It holds one folder per {kind}. Each holds one entry file with its ticked statuses and notes.\n\n"
        "Folders appear when work is first recorded.\n"
    )


def save(root: Path, path: Path, text: str, expected: str) -> bool:
    path = inside(root, path)
    current = path.read_text(encoding="utf-8") if path.is_file() else None
    if fingerprint(current) != expected:
        return False
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temp.write_text(text, encoding="utf-8")
    if expected == "new" and path.exists():
        temp.unlink()
        return False
    os.replace(temp, path)
    return True


def make_folder(root: Path, folder: Path, context: str) -> None:
    folder = inside(root, folder)
    if folder.is_dir():
        return
    folder.mkdir()
    save(root, folder / "CONTEXT.md", context, "new")
