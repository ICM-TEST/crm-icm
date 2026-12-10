import os
import re
from datetime import datetime
from pathlib import Path

from contexts import merged_context
from drafts import Draft, combined
from files import (SEP, TICK_LINE, TIMELINE_LINE, Entry, client_folder, duplicates, entry_path, inside, make_folder,
                   read_entry, save, section, stamp)
from profile import FIELDS, append_log, find_field, profile_path, read_values, set_value, shown_value
from request import map_field, text_field
from rules import COMPLETE, Refused, check_period, find_page, fold, join_or, resolve_option, shown
from ticks import add_timeline, box_of, finish, ticked_now

MERGE_FIELDS = {"client", "file", "page", "period", "pick"}
LOG_ROW = re.compile(r"\| \d{4}-\d{2}-\d{2} \d{2}:\d{2} \|.*\|")
TICKED = {"ticked", "yes", "tick", "on"}
NOT_TICKED = {"not ticked", "no", "untick", "unticked", "off"}


def saved_by(entry: Entry) -> str:
    version = entry.version()
    return f"saved by {version[1]} at {version[0]}" if version else "saved by hand"


def move_spare(root: Path, copy: Path, now: datetime) -> None:
    folder = root / "merged"
    make_folder(root, folder, merged_context())
    target = inside(root, folder / f"{now:%Y-%m-%d %H-%M} {copy.name}")
    os.replace(inside(root, copy), target)


def prepare_merge(body: dict, root: Path, names: dict[str, str], user: str) -> Draft:
    folder = client_folder(root, text_field(body, "client"))
    kind = fold(text_field(body, "file"))
    picks = map_field(body, "pick")
    if kind == "log":
        return merge_logs(root, folder, user)
    if kind == "profile":
        return merge_profile(root, folder, user, names, picks)
    if kind == "entry":
        page = find_page(text_field(body, "page"))
        period = check_period(page, text_field(body, "period"))
        return merge_entry(root, folder, page, period, user, names, picks)
    raise Refused(f'"file" must be log, profile or entry, not "{body["file"]}".')


def first_copy(root: Path, path: Path, what: str) -> tuple[Entry, Entry]:
    copies = duplicates(path)
    if not copies:
        raise Refused(f"The {what} has no duplicate copy to merge.")
    original = read_entry(root, path)
    if original.text is None:
        raise Refused(f"The {what} has a copy but no original. Contact your system provider.")
    return original, read_entry(root, path.parent / copies[0])


def merge_logs(root: Path, folder: Path, user: str) -> Draft:
    paths = sorted(folder.glob(f"{folder.name}{SEP}Log*.md"))
    pairs = [(path, path.parent / copy) for path in paths for copy in duplicates(path)]
    spare = {copy for _, copy in pairs}
    groups: dict[Path, list[Path]] = {}
    for path, copy in pairs:
        if path not in spare:
            groups.setdefault(path, []).append(copy)
    if not groups:
        raise Refused(f"{folder.name}'s log has no duplicate copy to merge.")
    entries = {path: read_entry(root, path) for path in groups}
    copies = {copy: read_entry(root, copy) for found in groups.values() for copy in found}
    base = combined(*[e.base for e in entries.values()], *[c.base for c in copies.values()])
    readback = (f"{folder.name} has two copies of a log. I'll keep every line of both and move the spare copy "
                "to merged/. Go ahead?")

    def write(now: datetime) -> str | None:
        for path, found in groups.items():
            original = entries[path]
            lines = original.lines
            rows = [line for line in lines if LOG_ROW.fullmatch(line.strip())]
            for copy in found:
                rows += [line for line in copies[copy].lines if LOG_ROW.fullmatch(line.strip()) and line not in rows]
            head = [line for line in lines if not LOG_ROW.fullmatch(line.strip())]
            ordered = sorted(rows, key=lambda line: line.split("|")[1])
            text = "\n".join(head).rstrip("\n") + "\n" + "\n".join(ordered) + "\n"
            if text != original.text and not save(root, path, text, original.base):
                return None
            for copy in found:
                move_spare(root, copy, now)
        return f"Saved. I merged two copies of {folder.name}'s log; nothing was lost."

    return Draft(readback, base, False, write, "log", None, True)


def merge_profile(root: Path, folder: Path, user: str, names: dict[str, str], picks: dict[str, str]) -> Draft:
    original, copy = first_copy(root, profile_path(folder), "profile")
    mine, theirs = read_values(original), read_values(copy)
    differ = [f for f in FIELDS if mine.get(f.name, "") != theirs.get(f.name, "")]
    chosen = {}
    for said, value in picks.items():
        field = find_field(said)
        if field not in differ:
            raise Refused(f"{field.name} is the same in both copies.")
        options = [mine.get(field.name, ""), theirs.get(field.name, "")]
        match = [o for o in options if fold(shown_value(field, o, names)) == fold(value) or fold(o) == fold(value)]
        if not match:
            raise Refused(f'{field.name} must be one of the two copies: '
                          f'{join_or([shown_value(field, o, names) for o in options])}.')
        chosen[field.name] = match[0]
    readback = [f"Two copies of {folder.name}'s profile were saved at once.",
                f"One was {saved_by(original)}; the other was {saved_by(copy)}."]
    open_fields = [f for f in differ if f.name not in chosen]
    for field in differ:
        a, b = shown_value(field, mine.get(field.name, ""), names), shown_value(field, theirs.get(field.name, ""), names)
        if field.name in chosen:
            readback.append(f"- {field.name}: I'll keep {shown_value(field, chosen[field.name], names)}.")
        else:
            readback.append(f"- {field.name}: {a} in one copy, {b} in the other. Which is right?")
    if not differ:
        readback.append("They hold the same details.")
    if open_fields:
        readback.append('Answer each one, then plan again with "pick".')
    else:
        readback.append("I'll keep one profile and move the spare copy to merged/. Go ahead?")
    base = combined(original.base, copy.base)

    def write(now: datetime) -> str | None:
        lines = original.lines
        for name, value in chosen.items():
            set_value(lines, find_field(name), value)
        if not save(root, original.path, finish(lines, now, user), original.base):
            return None
        move_spare(root, copy.path, now)
        append_log(root, folder, user, now, ["Merged two copies of the profile"])
        return f"Saved. {folder.name}'s two profile copies are merged."

    return Draft("\n".join(readback), base, bool(open_fields), write, "profile", original.version(), True)


def merge_entry(root: Path, folder: Path, page, period: str, user: str, names: dict[str, str],
                picks: dict[str, str]) -> Draft:
    path = entry_path(folder, page, period)
    what = f"{period if page.per_period else f'{page.name} {period}'} entry"
    original, copy = first_copy(root, path, what)
    mine = {t.option: t for t in ticked_now(original, page)}
    theirs = {t.option: t for t in ticked_now(copy, page)}
    differ = sorted(set(mine) ^ set(theirs), key=lambda o: (o == COMPLETE, o))
    chosen = {}
    for said, value in picks.items():
        option = COMPLETE if fold(said) == fold(COMPLETE) else resolve_option(said, page, names, user)
        if option not in differ:
            raise Refused(f"{shown(option, names)} is the same in both copies.")
        answer = fold(value)
        if answer not in TICKED | NOT_TICKED:
            raise Refused(f'{shown(option, names)} must be "ticked" or "not ticked".')
        chosen[option] = answer in TICKED
    readback = [f"Two copies of {folder.name}'s {what} were saved at once.",
                f"One was {saved_by(original)}; the other was {saved_by(copy)}."]
    for option in differ:
        holder = mine.get(option) or theirs.get(option)
        name = shown(option, names)
        if option in chosen:
            readback.append(f"- {name}: I'll leave it {'ticked' if chosen[option] else 'not ticked'}.")
        else:
            readback.append(f"- {name}: ticked in one copy (set by {holder.user}, {holder.when}), "
                            "not ticked in the other. Should it be ticked?")
    open_options = [o for o in differ if o not in chosen]
    readback.append("Every note from both copies is kept.")
    if open_options:
        readback.append('Answer each one, then plan again with "pick".')
    else:
        readback.append("I'll keep one entry and move the spare copy to merged/. Go ahead?")
    base = combined(original.base, copy.base)

    def write(now: datetime) -> str | None:
        lines = original.lines
        for option, ticked in chosen.items():
            have = mine.get(option)
            if ticked and not have:
                t = theirs[option]
                if option == COMPLETE:
                    replace_complete(lines, f"- Set As Complete: ticked — set by {t.user}, {t.when}")
                else:
                    insert_tick(lines, box_of(page, option), f"- {t.text} — set by {t.user}, {t.when}")
            if not ticked and have:
                if option == COMPLETE:
                    replace_complete(lines, "- Set As Complete: not ticked")
                else:
                    drop(lines, f"- {have.text} — set by {have.user}, {have.when}")
        union_notes(lines, copy.lines)
        add_timeline(lines, [f"- {stamp(now)} — {user} — Merged two copies of this entry"])
        if not save(root, original.path, finish(lines, now, user), original.base):
            return None
        move_spare(root, copy.path, now)
        return f"Saved. The two copies of {folder.name}'s {what} are merged."

    return Draft("\n".join(readback), base, bool(open_options), write, "entry", original.version(), True)


def insert_tick(lines: list[str], heading: str, line: str) -> None:
    span = section(lines, heading)
    if span is None:
        raise Refused(f"This entry has no {heading.removeprefix('## ')}.")
    hits = [i for i in range(span[0] + 1, span[1]) if TICK_LINE.fullmatch(lines[i].strip())]
    lines.insert(hits[-1] + 1 if hits else span[0] + 2, line)


def replace_complete(lines: list[str], line: str) -> None:
    for i, current in enumerate(lines):
        if current.strip().startswith("- Set As Complete:"):
            lines[i] = line
            return


def drop(lines: list[str], line: str) -> None:
    if line in lines:
        lines.remove(line)


def union_notes(lines: list[str], other: list[str]) -> None:
    span, theirs = section(lines, "## Notes"), section(other, "## Notes")
    if span is None or theirs is None:
        return
    body = [line for line in lines[span[0] + 1:span[1]] if line.strip()]
    extra = [line for line in other[theirs[0] + 1:theirs[1]] if line.strip() and line not in body]
    timeline = sorted([line for line in body + extra if TIMELINE_LINE.fullmatch(line.strip())],
                      key=lambda line: line.strip()[2:18])
    rest = [line for line in body + extra if not TIMELINE_LINE.fullmatch(line.strip())]
    lines[span[0] + 1:span[1]] = [""] + rest + ([""] if rest else []) + timeline + [""]
