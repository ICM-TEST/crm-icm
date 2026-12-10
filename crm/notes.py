import re
from datetime import datetime
from pathlib import Path

from drafts import Draft
from files import NOTE_LINE, STAMP, client_folder, entry_path, read_entry, save, section, stamp
from request import bool_field, text_field
from rules import Refused, check_period, clean_text, find_page
from ticks import NOTE_LIMIT, finish, refuse_copies

FIX_FIELDS = {"client", "page", "period", "at", "starts", "text", "remove"}


def prepare_fix_note(body: dict, root: Path, names: dict[str, str], user: str) -> Draft:
    folder = client_folder(root, text_field(body, "client"))
    page = find_page(text_field(body, "page"))
    period = check_period(page, text_field(body, "period"))
    at = " ".join(text_field(body, "at").split())
    if not re.fullmatch(STAMP, at):
        raise Refused(f'"at" must be the note\'s date and time, as yyyy-mm-dd hh:mm, not "{at}".')
    remove = bool_field(body, "remove") is True
    if remove == ("text" in body):
        raise Refused('Give either the corrected "text" or "remove": true.')
    new_text = None if remove else clean_text(text_field(body, "text"), "note", NOTE_LIMIT)
    if new_text == "":
        raise Refused("The corrected note is empty. To take it away, remove it.")
    starts = " ".join(body["starts"].split()).casefold() if isinstance(body.get("starts"), str) else ""
    path = entry_path(folder, page, period)
    entry = read_entry(root, path)
    refuse_copies(path, "entry")
    title = f"{folder.name} · {period if page.per_period else f'{page.name} {period}'}"
    if entry.text is None:
        raise Refused(f"{title} has no notes yet.")
    lines = entry.lines
    span = section(lines, "## Notes")
    found = []
    for i in (range(span[0] + 1, span[1]) if span else ()):
        match = NOTE_LINE.fullmatch(lines[i].strip())
        if match and match.group("when") == at and match.group("text").casefold().startswith(starts):
            found.append((i, match))
    if not found:
        older = any(line.startswith(f"### {at}") for line in lines)
        if older:
            raise Refused(f"The note from {at} is in the older format, which the tool can't change yet. "
                          "Contact your system provider.")
        raise Refused(f"{title} has no note from {at}. Check the time in the entry's notes.")
    if len(found) > 1:
        raise Refused(f'{title} has {len(found)} notes from {at}. Give "starts" with the first words of the one meant.')
    index, match = found[0]
    readback = [title, f"The note from {at} by {match.group('user')}:", f"“{match.group('text')}”"]
    if remove:
        readback.append("I'll remove it. The notes keep a line saying who removed it and when.")
    elif new_text == match.group("text"):
        readback.append("The new text is the same, so there's nothing to change.")
    else:
        readback += ["I'll change it to:", f"“{new_text}”"]
    empty = not remove and new_text == match.group("text")
    readback.append("Nothing to change." if empty else "Go ahead?")

    def write(now: datetime) -> str | None:
        changed = list(lines)
        head = f"- {at} — {match.group('user')} — "
        if remove:
            changed[index] = f"{head}Note removed by {user}, {stamp(now)}"
        else:
            changed[index] = f"{head}Note: {new_text} (edited {stamp(now)} by {user})"
        if not save(root, path, finish(changed, now, user), entry.base):
            return None
        return f"Saved. The note from {at} is {'removed' if remove else 'corrected'}."

    return Draft("\n".join(readback), entry.base, empty, write, "entry", entry.version(), True)
