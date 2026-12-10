from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from contexts import page_context, year_context
from drafts import Draft
from files import (COMPLETE_LINE, SEP, TICK_LINE, TIMELINE_LINE, VERSION_LINE, Entry, Tick, client_folder,
                   complete_tick, duplicates, entry_path, make_folder, new_entry_text, read_entry, read_profile, save,
                   section, stamp, ticks, version_line)
from request import bool_field, list_field, text_field
from rules import COMPLETE, Page, Refused, check_period, clean_text, find_page, join_and, resolve_option, shown, stored

ENTRY_FIELDS = {"tick", "untick", "complete", "note"}
NOTE_LIMIT = 2000


@dataclass(frozen=True)
class Request:
    client: str
    page: Page
    period: str
    tick: tuple[str, ...]
    untick: tuple[str, ...]
    complete: bool | None
    note: str | None


@dataclass(frozen=True)
class Plan:
    readback: str
    to_tick: tuple[str, ...]
    to_untick: tuple[Tick, ...]
    set_complete: bool
    unset_complete: Tick | None
    note: str | None

    @property
    def empty(self) -> bool:
        return not (self.to_tick or self.to_untick or self.set_complete or self.unset_complete or self.note)


def box_of(page: Page, option: str) -> str:
    return "## KPI box" if page.kpi and option in page.kpi else "## Status box"


def ticked_now(entry: Entry, page: Page) -> list[Tick]:
    found = ticks(entry, page, "## Status box") + ticks(entry, page, "## KPI box")
    done = complete_tick(entry)
    return found + ([done] if done else [])


def make_plan(entry: Entry, request: Request, names: dict[str, str]) -> Plan:
    if set(request.tick) & set(request.untick):
        raise Refused("The same status can't be ticked and unticked at once.")
    current = ticked_now(entry, request.page)
    by_option = {t.option: t for t in current}
    to_tick = tuple(o for o in request.tick if o not in by_option)
    to_untick = tuple(by_option[o] for o in request.untick if o in by_option)
    already = [o for o in request.tick if o in by_option]
    not_ticked = [o for o in request.untick if o not in by_option]
    set_complete = request.complete is True and COMPLETE not in by_option
    unset_complete = by_option.get(COMPLETE) if request.complete is False else None
    if request.complete is True and COMPLETE in by_option:
        already.append(COMPLETE)
    if request.complete is False and COMPLETE not in by_option:
        not_ticked.append(COMPLETE)
    title = f"{request.client} · {request.page.name} {request.period}" if not request.page.per_period else (
        f"{request.client} · {request.period}")
    lines = [title]
    if entry.text is None:
        lines.append("Nothing is recorded yet. This change will start the entry.")
    elif current:
        lines.append(f"Ticked now: {', '.join(shown(t.option, names) for t in current)}.")
    else:
        lines.append("Nothing is ticked.")
    if to_tick:
        lines.append(f"I'll tick: {', '.join(shown(o, names) for o in to_tick)}.")
    if to_untick:
        lines.append(f"I'll untick: {', '.join(shown(t.option, names) for t in to_untick)}.")
    if set_complete:
        lines.append("I'll tick: Set As Complete.")
    if unset_complete:
        lines.append("I'll untick: Set As Complete.")
    if already:
        lines.append(f"Already ticked: {', '.join(shown(o, names) for o in already)}.")
    if not_ticked:
        lines.append(f"Not ticked, so nothing to untick: {', '.join(shown(o, names) for o in not_ticked)}.")
    if request.note:
        lines.append(f"I'll add the note: “{request.note}”")
    plan = Plan("", to_tick, to_untick, set_complete, unset_complete, request.note)
    lines.append("Nothing to change." if plan.empty else "Go ahead?")
    return Plan("\n".join(lines), to_tick, to_untick, set_complete, unset_complete, request.note)


def insert_in_section(lines: list[str], heading: str, new: list[str], after_last_matching) -> None:
    span = section(lines, heading)
    if span is None:
        lines.extend(["", heading, ""] + new)
        return
    start, end = span
    hits = [i for i in range(start + 1, end) if after_last_matching(lines[i].strip())]
    if hits:
        at = hits[-1] + 1
    else:
        at = start + 2 if start + 1 < len(lines) and not lines[start + 1].strip() else start + 1
    lines[at:at] = new
    after = at + len(new)
    if after < len(lines) and lines[after].startswith("## "):
        lines.insert(after, "")


def remove_line(lines: list[str], heading: str, line: str) -> None:
    span = section(lines, heading)
    if span is None:
        return
    for i in range(span[0] + 1, span[1]):
        if lines[i].strip() == line:
            del lines[i]
            return


def apply_plan(entry: Entry, request: Request, plan: Plan, names: dict[str, str], user: str, now: datetime,
               tag: str) -> str:
    page = request.page
    lines = (entry.text if entry.text is not None else new_entry_text(request.client, page, request.period)).splitlines()
    when = stamp(now)
    timeline = []
    for t in plan.to_untick:
        remove_line(lines, box_of(page, t.option), f"- {t.text} — set by {t.user}, {t.when}")
        timeline.append(f"Unticked {t.text} (set by {t.user}, {t.when})")
    for option in plan.to_tick:
        text = stored(option, names)
        heading = box_of(page, option)
        if heading == "## KPI box" and section(lines, heading) is None:
            raise Refused("This entry has no KPI box.")
        insert_in_section(lines, heading, [f"- {text} — set by {user}, {when}"],
                          lambda s: bool(TICK_LINE.fullmatch(s)))
        timeline.append(f"Ticked {'KPI ' if heading == '## KPI box' else ''}{text}")
    if plan.set_complete or plan.unset_complete:
        new_line = f"- Set As Complete: ticked — set by {user}, {when}" if plan.set_complete else (
            "- Set As Complete: not ticked")
        span = section(lines, "## Complete box")
        old = [i for i in range(span[0] + 1, span[1]) if COMPLETE_LINE.fullmatch(lines[i].strip())] if span else []
        if old:
            lines[old[0]] = new_line
        else:
            insert_in_section(lines, "## Complete box", [new_line], lambda s: False)
        timeline.append(COMPLETE if plan.set_complete else (
            f"Unticked Set As Complete (set by {plan.unset_complete.user}, {plan.unset_complete.when})"))
    if plan.note:
        timeline.append(f"Note: {plan.note}")
    add_timeline(lines, [f"- {when} — {user} — {item}{tag}" for item in timeline])
    return finish(lines, now, user)


def add_timeline(lines: list[str], new: list[str]) -> None:
    span = section(lines, "## Notes")
    if span is not None:
        body = [line.strip() for line in lines[span[0] + 1:span[1]] if line.strip() and not line.strip().startswith("<!--")]
        if body and not TIMELINE_LINE.fullmatch(body[-1]):
            new = [""] + new
    insert_in_section(lines, "## Notes", new, lambda s: bool(s) and not s.startswith("<!--"))


def finish(lines: list[str], now: datetime, user: str) -> str:
    if len(lines) > 1 and VERSION_LINE.fullmatch(lines[1]):
        lines[1] = version_line(now, user)
    else:
        lines.insert(1, version_line(now, user))
    return "\n".join(lines).rstrip("\n") + "\n"


def summary(entry: Entry, request: Request, names: dict[str, str]) -> str:
    current = ticked_now(entry, request.page)
    where = request.period if request.page.per_period else f"{request.page.name} {request.period}"
    noted = " The note is added." if request.note else ""
    if not current:
        return f"Saved. {request.client}{SEP}{where} has nothing ticked now.{noted}"
    return f"Saved. {request.client}{SEP}{where} now has {join_and([shown(t.option, names) for t in current])}.{noted}"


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


def entry_request(body: dict, root: Path, names: dict[str, str], user: str) -> tuple[Path, Request]:
    folder = client_folder(root, text_field(body, "client"))
    page = find_page(text_field(body, "page"))
    period = check_period(page, text_field(body, "period"))
    complete = bool_field(body, "complete")
    tick = tuple(resolve_option(s, page, names, user) for s in list_field(body, "tick"))
    untick = tuple(resolve_option(s, page, names, user) for s in list_field(body, "untick"))
    note = clean_text(text_field(body, "note"), "note", NOTE_LIMIT) if "note" in body else None
    if not tick and not untick and complete is None and not note:
        raise Refused("Nothing asked: give statuses to tick or untick, complete, or a note.")
    if page.per_period and not (folder / page.name).is_dir():
        if read_profile(folder).get("Provisional tax", "").casefold() != "yes":
            raise Refused(f"{folder.name}'s provisional tax is No, so there's no Provisional Tax page.")
    return folder, Request(folder.name, page, period, tick, untick, complete, note)


def refuse_copies(path: Path, what: str) -> None:
    copies = duplicates(path)
    if copies:
        raise Refused(f"The {what} has a duplicate copy ({', '.join(copies)}). It must be merged before any change.")


def prepare_entry(body: dict, root: Path, names: dict[str, str], user: str) -> Draft:
    folder, request = entry_request(body, root, names, user)
    path = entry_path(folder, request.page, request.period)
    entry = read_entry(root, path)
    refuse_copies(path, "entry")
    plan = make_plan(entry, request, names)

    def write(now: datetime) -> str | None:
        new_text = apply_plan(entry, request, plan, names, user, now, "")
        make_folder(root, folder / request.page.name, page_context(folder.name, request.page))
        make_folder(root, path.parent, year_context(folder.name, request.page, request.period, path.name))
        if not save(root, path, new_text, entry.base):
            return None
        return summary(Entry(path, new_text), request, names)

    return Draft(plan.readback, entry.base, plan.empty, write, "entry", entry.version(), entry.text is not None)
