import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from contexts import client_context, page_context
from drafts import Draft, combined
from files import (FIELD_LINE, SEP, VERSION_LINE, Entry, client_folder, client_names, inside, make_folder,
                   read_entry, save, section, stamp, version_line)
from request import map_field, text_field
from rules import PAGES, Refused, check_name, clean_text, fold, join_or
from ticks import finish, refuse_copies

PROFILE_FIELDS = {"client", "fields"}
NEW_CLIENT_FIELDS = {"client", "fields"}
TEXT_LIMIT = 300
SLOT_VALUE = re.compile(r"(?P<slot>(?:Practitioner|Office) \d)(?: \((?P<name>.+)\))?")
MARITAL = ("Single", "Married in community of property", "Married out of community of property", "Divorced",
           "Widowed")
CLIENT_TYPES = ("Crew Yachty", "General Expat", "Non-Res", "Local IRP5", "Foreign Codes", "6 Quat", "Local Other",
                "Inbetal", "Unemployed", "Protea", "Sheltam", "Crew", "Other", "RSA", "Non-Resident Letter", "Pilots")
YES_NO = ("Yes", "No")


@dataclass(frozen=True)
class Field:
    name: str
    section: str
    kind: str
    options: tuple[str, ...] = ()
    sensitive: bool = False


FIELDS = (
    Field("Name", "## Personal and contact", "fixed"),
    Field("Marital status", "## Personal and contact", "choice", MARITAL),
    Field("Contact number", "## Personal and contact", "text"),
    Field("Additional contact numbers", "## Personal and contact", "text"),
    Field("Email", "## Personal and contact", "text"),
    Field("Additional emails", "## Personal and contact", "text"),
    Field("Postal address", "## Personal and contact", "text"),
    Field("Physical address", "## Personal and contact", "text"),
    Field("Income tax number", "## Personal and contact", "text", sensitive=True),
    Field("ID number", "## Personal and contact", "text", sensitive=True),
    Field("Passport number", "## Personal and contact", "text", sensitive=True),
    Field("Language", "## Personal and contact", "choice", ("English", "Afrikaans")),
    Field("Bank", "## Bank details (sensitive)", "text", sensitive=True),
    Field("Account holder", "## Bank details (sensitive)", "text", sensitive=True),
    Field("Account number", "## Bank details (sensitive)", "text", sensitive=True),
    Field("Branch code", "## Bank details (sensitive)", "text", sensitive=True),
    Field("Account type", "## Bank details (sensitive)", "text", sensitive=True),
    Field("Notes", "## Notes", "notes"),
    Field("Client type", "## Classification", "choice", CLIENT_TYPES),
    Field("Rental income", "## Classification", "choice", YES_NO),
    Field("Sign-up", "## Classification", "choice", ("Existing", "New")),
    Field("Status", "## Classification", "choice", ("Active", "Inactive")),
    Field("Assigned tax practitioner", "## Classification", "slot", ("Practitioner 1", "Practitioner 2")),
    Field("Office", "## Classification", "slot", ("Office 1", "Office 2")),
    Field("Income tax", "## Tax categories", "fixed"),
    Field("Provisional tax", "## Tax categories", "choice", YES_NO),
    Field("Balance due", "## Balance due", "text"),
)
ALIASES = {"practitioner": "Assigned tax practitioner", "tax practitioner": "Assigned tax practitioner",
           "tax number": "Income tax number", "phone": "Contact number", "signup": "Sign-up"}
SECTIONS = ("## Personal and contact", "## Bank details (sensitive)", "## Notes", "## Classification",
            "## Tax categories", "## Balance due")


def find_field(said: str) -> Field:
    wanted = fold(said)
    wanted = fold(ALIASES.get(wanted, wanted))
    for field in FIELDS:
        if fold(field.name) == wanted:
            return field
    raise Refused(f'"{said}" is not a profile field. The fields are {join_or([f.name for f in FIELDS])}.')


def file_key(field: Field) -> str:
    return f"{field.name} (sensitive)" if field.section == "## Personal and contact" and field.sensitive else field.name


def slot_name(value: str, names: dict[str, str]) -> str:
    match = SLOT_VALUE.fullmatch(value)
    if not match:
        return value or "not set"
    return match.group("name") or names.get(match.group("slot"), match.group("slot"))


def check_value(field: Field, value: str, names: dict[str, str]) -> str:
    if field.name == "Income tax":
        raise Refused("Income tax is always Yes for every client.")
    if field.kind == "fixed":
        raise Refused(f"A client's {field.name.lower()} can't be changed through chat. Contact your system provider.")
    if field.kind in ("text", "notes"):
        return clean_text(value, field.name.lower(), TEXT_LIMIT if field.kind == "text" else 2000).replace("|", "/")
    wanted = fold(value)
    if field.kind == "choice":
        exact = [o for o in field.options if fold(o) == wanted]
        starts = [o for o in field.options if fold(o).startswith(wanted)] if wanted else []
        if exact or len(starts) == 1:
            return (exact or starts)[0]
        if starts:
            raise Refused(f'"{value}" could mean {join_or(starts)}. Which one?')
        raise Refused(f'"{value}" is not an option. {field.name}: {join_or(list(field.options))}.')
    hits = []
    for slot in field.options:
        name = names.get(slot, "")
        if name and wanted in {fold(slot), fold(name), fold(name.split()[0])}:
            hits.append(f"{slot} ({name})")
    if len(hits) == 1:
        return hits[0]
    choices = [names[s] for s in field.options if names.get(s)]
    if len(hits) > 1:
        raise Refused(f'"{value}" could mean {join_or([slot_name(h, names) for h in hits])}. Which one?')
    raise Refused(f'"{value}" is not an option. {field.name}: {join_or(choices) if choices else "none set up"}.')


def shown_value(field: Field, value: str, names: dict[str, str]) -> str:
    if field.kind == "slot":
        return slot_name(value, names)
    return value if value else "blank"


def profile_path(folder: Path) -> Path:
    return folder / f"{folder.name}{SEP}Profile.md"


def log_path(folder: Path, user: str) -> Path:
    return folder / f"{folder.name}{SEP}Log{SEP}{user}.md"


def read_values(entry: Entry) -> dict[str, str]:
    lines = entry.lines
    values = {}
    for field in FIELDS:
        span = section(lines, field.section)
        if span is None:
            continue
        body = lines[span[0] + 1:span[1]]
        if field.kind == "notes":
            values[field.name] = " / ".join(line.strip() for line in body if line.strip())
            continue
        for line in body:
            match = FIELD_LINE.fullmatch(line.strip())
            if match and match.group("key").strip() == file_key(field):
                values[field.name] = match.group("value").strip()
                break
    return values


def set_value(lines: list[str], field: Field, value: str) -> None:
    span = section(lines, field.section)
    if span is None:
        lines.extend(["", field.section, ""])
        span = (len(lines) - 2, len(lines))
    start, end = span
    if field.kind == "notes":
        lines[start + 1:end] = ["", value, ""] if value else ["", ""]
        return
    line = f"- {file_key(field)}: {value}".rstrip()
    for i in range(start + 1, end):
        match = FIELD_LINE.fullmatch(lines[i].strip()) or re.fullmatch(r"- (?P<key>[^:]+):", lines[i].strip())
        if match and match.group("key").strip() == file_key(field):
            lines[i] = line
            return
    at = end
    while at > start + 1 and not lines[at - 1].strip():
        at -= 1
    lines.insert(at, line)


def describe(field: Field, old: str, new: str, names: dict[str, str]) -> str:
    if field.sensitive:
        return f"{field.name} changed"
    before, after = shown_value(field, old, names), shown_value(field, new, names)
    if field.kind == "notes":
        return "Profile notes changed"
    if not old:
        return f"{field.name} set to {after}"
    if not new:
        return f"{field.name} cleared (was {before})"
    return f"{field.name} changed from {before} to {after}"


def google_account(root: Path) -> str:
    for part in root.parts:
        if part.startswith("GoogleDrive-") and len(part) > len("GoogleDrive-"):
            return part[len("GoogleDrive-"):]
    return "account not available"


def new_log_text(client: str, user: str, now: datetime) -> str:
    return (f"# {client}{SEP}Log{SEP}{user}\n{version_line(now, user)}\n\n"
            f"Append only. One line per profile change by {user}, oldest first. Lines are never edited or deleted.\n\n"
            "| Date and time | User name | Google account | Change |\n|---|---|---|---|\n")


def append_log(root: Path, folder: Path, user: str, now: datetime, changes: list[str]) -> None:
    path = log_path(folder, user)
    account = google_account(root)
    for _ in range(3):
        current = read_entry(root, path)
        text = current.text if current.text is not None else new_log_text(folder.name, user, now)
        lines = text.rstrip("\n").splitlines()
        lines += [f"| {stamp(now)} | {user} | {account} | {change} |" for change in changes]
        if len(lines) > 1 and VERSION_LINE.fullmatch(lines[1]):
            lines[1] = version_line(now, user)
        if save(root, path, "\n".join(lines) + "\n", current.base):
            return
    raise Refused("Your log file kept changing while saving. The profile is saved; tell your system provider.")


def parse_changes(body: dict, names: dict[str, str]) -> list[tuple[Field, str]]:
    given = map_field(body, "fields")
    if not given:
        raise Refused("Nothing asked: give the fields to change.")
    changes, seen = [], set()
    for said, value in given.items():
        field = find_field(said)
        if field.name in seen:
            raise Refused(f"{field.name} is given twice.")
        seen.add(field.name)
        changes.append((field, check_value(field, value, names)))
    return changes


def prepare_profile(body: dict, root: Path, names: dict[str, str], user: str) -> Draft:
    folder = client_folder(root, text_field(body, "client"))
    path = profile_path(folder)
    refuse_copies(path, "profile")
    refuse_copies(log_path(folder, user), "log")
    profile = read_entry(root, path)
    if profile.text is None:
        raise Refused(f"{folder.name} has no profile file. Contact your system provider.")
    changes = parse_changes(body, names)
    values = read_values(profile)
    to_change = [(f, v) for f, v in changes if values.get(f.name, "") != v]
    same = [f for f, v in changes if values.get(f.name, "") == v]
    readback = [f"{folder.name} · Profile"]
    readback += [f"- {f.name}: {shown_value(f, values.get(f.name, ''), names)} → {shown_value(f, v, names)}"
                 for f, v in to_change]
    if same:
        readback.append(f"Already set: {', '.join(f.name for f in same)}.")
    readback.append("Nothing to change." if not to_change else "Go ahead?")

    def write(now: datetime) -> str | None:
        lines = profile.lines
        for field, value in to_change:
            set_value(lines, field, value)
        if not save(root, path, finish(lines, now, user), profile.base):
            return None
        append_log(root, folder, user, now, [describe(f, values.get(f.name, ""), v, names) for f, v in to_change])
        provisional = dict((f.name, v) for f, v in to_change).get("Provisional tax")
        if provisional == "Yes":
            page = next(p for p in PAGES if p.per_period)
            make_folder(root, folder / page.name, page_context(folder.name, page))
        return f"Saved. {folder.name}'s profile: {', '.join(f.name for f, _ in to_change)} changed."

    return Draft("\n".join(readback), profile.base, not to_change, write, "profile", profile.version(), True)


def new_profile_text(client: str, values: dict[str, str], user: str, now: datetime) -> str:
    lines = [f"# {client}{SEP}Profile", version_line(now, user)]
    for heading in SECTIONS:
        lines += ["", heading, ""]
        for field in (f for f in FIELDS if f.section == heading):
            value = client if field.name == "Name" else values.get(field.name, "")
            if field.kind == "notes":
                if value:
                    lines.append(value)
            else:
                lines.append(f"- {file_key(field)}: {value}".rstrip())
    return "\n".join(lines) + "\n"


def prepare_new_client(body: dict, root: Path, names: dict[str, str], user: str) -> Draft:
    client = check_name(text_field(body, "client"), "client name")
    existing = [n for n in client_names(root) if fold(n) == fold(client)]
    if existing:
        raise Refused(f"A client named {existing[0]} already exists.")
    values = {"Income tax": "Yes", "Status": "Active"}
    for field, value in parse_changes(body, names):
        if field.name == "Status":
            raise Refused("A new client always starts as Active.")
        values[field.name] = value
    missing = [n for n in ("Provisional tax", "Sign-up") if not values.get(n)]
    if missing:
        raise Refused(f"Ask for {' and '.join(missing)}: they have no default.")
    folder = inside(root, root / "clients" / client)
    readback = [f"New client: {client}"]
    for heading in SECTIONS:
        group = [f for f in FIELDS if f.section == heading and f.name != "Name"]
        filled = [f"- {f.name}: {shown_value(f, values.get(f.name, ''), names)}" for f in group]
        readback += ["", heading.removeprefix("## ")] + filled
    pages = [p.name for p in PAGES if not p.per_period or values["Provisional tax"] == "Yes"]
    readback += ["", f"Pages: {', '.join(pages)}.", "Go ahead?"]
    base = combined("new", client)

    def write(now: datetime) -> str | None:
        if folder.exists() or [n for n in client_names(root) if fold(n) == fold(client)]:
            return None
        folder.mkdir()
        save(root, folder / "CONTEXT.md", client_context(client), "new")
        save(root, profile_path(folder), new_profile_text(client, values, user, now), "new")
        append_log(root, folder, user, now, ["Client created"])
        for page in PAGES:
            if page.name in pages:
                make_folder(root, folder / page.name, page_context(client, page))
        extra = " with Provisional Tax" if values["Provisional tax"] == "Yes" else " without Provisional Tax"
        return f"Saved. {client} is set up{extra}."

    return Draft("\n".join(readback), base, False, write, "client", None, False)

