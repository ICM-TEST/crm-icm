import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from contexts import batches_context, user_batches_context
from files import SEP, fingerprint, inside, make_folder, save, version_line
from rules import Refused

FOLDER = "CRM batches"
BATCH_ID = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
FIELD = re.compile(r"- (?P<key>[A-Za-z ]+): (?P<value>.*)")


@dataclass(frozen=True)
class Change:
    client: str
    path: str
    before: str | None
    after: str


@dataclass(frozen=True)
class Batch:
    batch_id: str
    user: str
    page: str
    period: str
    request: str
    undoes: str
    changes: tuple[Change, ...]
    path: Path


def free_batch(root: Path, user: str, now: datetime) -> tuple[str, Path]:
    for extra in range(60):
        identifier = f"{now + timedelta(seconds=extra):%Y-%m-%d %H:%M:%S}"
        path = user_folder(root, user) / file_name(identifier, user)
        if not path.exists():
            return identifier, path
    raise Refused("Too many bulk changes this minute. Try again shortly.")


def file_name(identifier: str, user: str) -> str:
    return f"Batch{SEP}{identifier.replace(':', '-')}{SEP}{user}.md"


def user_folder(root: Path, user: str) -> Path:
    return root / FOLDER / user


def fence_for(text: str) -> str:
    longest = max((len(run) for run in re.findall(r"~+", text)), default=0)
    return "~" * max(4, longest + 1)


def stored(text: str) -> str:
    return text.rstrip("\n") + "\n"


def record_text(batch: Batch, now: datetime) -> str:
    lines = [f"# Batch{SEP}{batch.batch_id}{SEP}{batch.user}", version_line(now, batch.user), "",
             "Written by the crm tool so the batch can be undone. Never edit it.", "",
             f"- Batch: {batch.batch_id}", f"- By: {batch.user}", f"- Page: {batch.page}", f"- Period: {batch.period}",
             f"- Request: {batch.request}", f"- Undoes: {batch.undoes or 'nothing'}",
             f"- Files: {len(batch.changes)}", "", "## Files"]
    for change in batch.changes:
        lines += ["", f"### {change.path}", f"- Client: {change.client}",
                  f"- Before: {'new' if change.before is None else fingerprint(stored(change.before))}",
                  f"- After: {change.after}"]
        if change.before is not None:
            fence = fence_for(change.before)
            lines += [fence, stored(change.before).rstrip("\n"), fence]
    return "\n".join(lines) + "\n"


def write_record(root: Path, batch: Batch, now: datetime) -> None:
    make_folder(root, root / FOLDER, batches_context())
    make_folder(root, user_folder(root, batch.user), user_batches_context(batch.user))
    if not save(root, batch.path, record_text(batch, now), "new"):
        raise Refused("A batch record with that time already exists. Wait a second and try again.")


def read_record(path: Path) -> Batch:
    lines = path.read_text(encoding="utf-8").splitlines()
    head, changes, i = {}, [], 0
    while i < len(lines) and lines[i] != "## Files":
        match = FIELD.fullmatch(lines[i])
        if match:
            head[match.group("key")] = match.group("value")
        i += 1
    while i < len(lines):
        if not lines[i].startswith("### "):
            i += 1
            continue
        file_path, fields, before = lines[i][4:], {}, None
        i += 1
        while i < len(lines) and FIELD.fullmatch(lines[i]):
            match = FIELD.fullmatch(lines[i])
            fields[match.group("key")] = match.group("value")
            i += 1
        if i < len(lines) and re.fullmatch(r"~{4,}", lines[i]):
            fence, i, body = lines[i], i + 1, []
            while i < len(lines) and lines[i] != fence:
                body.append(lines[i])
                i += 1
            before = "\n".join(body) + "\n"
            i += 1
        if fields.get("Before") != "new" and (before is None or fingerprint(before) != fields.get("Before")):
            raise Refused(f"The batch record {path.name} is damaged. Contact your system provider.")
        changes.append(Change(fields.get("Client", ""), file_path, before, fields.get("After", "")))
    needed = ("Batch", "By", "Page", "Period", "Request")
    if any(k not in head for k in needed):
        raise Refused(f"The batch record {path.name} is damaged. Contact your system provider.")
    undoes = "" if head.get("Undoes", "nothing") == "nothing" else head["Undoes"]
    return Batch(head["Batch"], head["By"], head["Page"], head["Period"], head["Request"], undoes, tuple(changes), path)


def find_batch(root: Path, user: str, wanted: str | None) -> Batch:
    folder = user_folder(root, user)
    records = sorted(folder.glob(f"Batch{SEP}*.md")) if folder.is_dir() else []
    if not records:
        raise Refused(f"{user} has no bulk changes to undo.")
    if wanted is None:
        return read_record(records[-1])
    if not BATCH_ID.fullmatch(wanted):
        raise Refused(f'"batch" must be its date and time, as yyyy-mm-dd hh:mm:ss, not "{wanted}".')
    path = inside(root, folder / file_name(wanted, user))
    if not path.is_file():
        raise Refused(f"{user} has no batch from {wanted}.")
    return read_record(path)
