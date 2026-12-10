from collections import Counter
from datetime import datetime
from pathlib import Path

from batches import Batch, Change, find_batch, free_batch, read_record, user_folder, write_record
from contexts import page_context, year_context
from drafts import Draft, combined
from files import (SEP, Entry, client_folder, client_names, duplicates, entry_path, fingerprint, inside, make_folder,
                   read_entry, read_profile, save, stamp)
from profile import SLOT_VALUE, check_value, find_field, profile_path, read_values, slot_name
from request import bool_field, list_field, map_field, text_field
from rules import COMPLETE, Refused, check_period, find_page, fold, join_and, resolve_option, shown
from ticks import (Request, add_timeline, apply_plan, box_of, drop, finish, insert_tick, make_plan, replace_complete,
                   ticked_now)

BULK_FIELDS = {"page", "period", "tick", "untick", "complete", "clients", "where", "ticked", "not_ticked"}
UNDO_FIELDS = {"batch"}
LISTED = 10


def matches(values: dict[str, str], conditions: list[tuple[object, str]]) -> bool:
    for field, wanted in conditions:
        have = values.get(field.name, "")
        if field.kind == "slot":
            have_slot, want_slot = SLOT_VALUE.fullmatch(have), SLOT_VALUE.fullmatch(wanted)
            if not have_slot or have_slot.group("slot") != want_slot.group("slot"):
                return False
        elif fold(have) != fold(wanted):
            return False
    return True


def listed(names: list[str]) -> str:
    shown_names = ", ".join(names[:LISTED])
    return shown_names + (f" and {len(names) - LISTED} more" if len(names) > LISTED else "")


def prepare_bulk(body: dict, root: Path, names: dict[str, str], user: str) -> Draft:
    page = find_page(text_field(body, "page"))
    period = check_period(page, text_field(body, "period"))
    tick = tuple(resolve_option(s, page, names, user) for s in list_field(body, "tick"))
    untick = tuple(resolve_option(s, page, names, user) for s in list_field(body, "untick"))
    complete = bool_field(body, "complete")
    if not tick and not untick and complete is None:
        raise Refused("Nothing asked: give statuses to tick or untick, or complete.")
    ticked = [resolve_option(s, page, names, user) for s in list_field(body, "ticked")]
    not_ticked = [resolve_option(s, page, names, user) for s in list_field(body, "not_ticked")]
    conditions = [(find_field(k), v) for k, v in map_field(body, "where").items()]
    conditions = [(f, check_value(f, v, names)) for f, v in conditions]
    chosen = list_field(body, "clients")
    if not chosen and not conditions:
        raise Refused('Say which clients: a list in "clients", or profile conditions in "where", '
                      'for example {"Status": "Active"}.')
    folders = [client_folder(root, n) for n in chosen] if chosen else [root / "clients" / n for n in client_names(root)]
    targets, already, skipped = [], [], []
    for folder in folders:
        if conditions and not matches(read_values(read_entry(root, profile_path(folder))), conditions):
            continue
        if page.per_period and not (folder / page.name).is_dir() and \
                read_profile(folder).get("Provisional tax", "").casefold() != "yes":
            skipped.append(f"{folder.name} (provisional tax is No)")
            continue
        path = entry_path(folder, page, period)
        if duplicates(path):
            skipped.append(f"{folder.name} (a duplicate copy to merge first)")
            continue
        entry = read_entry(root, path)
        now_on = {t.option for t in ticked_now(entry, page)}
        if any(o not in now_on for o in ticked) or any(o in now_on for o in not_ticked):
            continue
        request = Request(folder.name, page, period, tick, untick, complete, None)
        plan = make_plan(entry, request, names)
        (already if plan.empty else targets).append((folder, entry, request, plan))
    where = f"{page.name} {period}" if not page.per_period else period
    actions = []
    if tick:
        actions.append(f"tick {', '.join(shown(o, names) for o in tick)}")
    if untick:
        actions.append(f"untick {', '.join(shown(o, names) for o in untick)}")
    if complete is not None:
        actions.append("tick Set As Complete" if complete else "untick Set As Complete")
    asked = join_and(actions)
    picked = [f"{f.name}: {slot_name(v, names) if f.kind == 'slot' else v}" for f, v in conditions]
    picked += [f"ticked {shown(o, names)}" for o in ticked] + [f"not ticked {shown(o, names)}" for o in not_ticked]
    who = f"the {len(chosen)} clients named" if chosen else f"clients with {', '.join(picked)}"
    if chosen and picked:
        who += f", if {', '.join(picked)}"
    readback = [f"Bulk change on {where}, for {who}.", f"I'll {asked}."]
    readback.append(f"Entries to change: {len(targets)}" + (f": {listed([t[0].name for t in targets])}." if targets
                                                              else "."))
    if already:
        readback.append(f"Already as asked, left alone: {len(already)}.")
    if skipped:
        readback.append(f"Skipped: {len(skipped)}: {listed(skipped)}.")
    readback.append("You can undo this afterwards." if targets else "Nothing to change.")
    if targets:
        readback.append("Go ahead?")
    base = combined(*sorted(f"{e.path}:{e.base}" for _, e, _, _ in targets), f"{len(already)}:{len(skipped)}")
    request_words = f"{asked[0].upper()}{asked[1:]} on {where}, for {who}"

    def write(now: datetime) -> str | None:
        identifier, record_path = free_batch(root, user, now)
        tag = f" (bulk, Batch {identifier})"
        changes, missed = [], []
        for folder, entry, request, plan in targets:
            new_text = apply_plan(entry, request, plan, names, user, now, tag)
            make_folder(root, folder / page.name, page_context(folder.name, page))
            make_folder(root, entry.path.parent, year_context(folder.name, page, period, entry.path.name))
            if save(root, entry.path, new_text, entry.base):
                changes.append(Change(folder.name, str(entry.path.relative_to(root)), entry.text,
                                      fingerprint(new_text)))
            else:
                missed.append(folder.name)
        if not changes:
            return None
        record = Batch(identifier, user, page.name, period, request_words, "", tuple(changes), record_path)
        write_record(root, record, now)
        message = f"Saved. Batch {identifier}: {asked} on {len(changes)} entries. It can be undone."
        if missed:
            message += f" Not changed, because someone saved them meanwhile: {listed(missed)}."
        return message

    return Draft("\n".join(readback), base, not targets, write, "set of entries", None, True)


def undone_ids(root: Path, user: str) -> dict[str, str]:
    folder = user_folder(root, user)
    found = {}
    for path in sorted(folder.glob(f"Batch{SEP}*.md")) if folder.is_dir() else []:
        record = read_record(path)
        if record.undoes:
            found[record.undoes] = record.batch_id
    return found


def latest_to_undo(root: Path, user: str) -> Batch:
    done = undone_ids(root, user)
    folder = user_folder(root, user)
    for path in sorted(folder.glob(f"Batch{SEP}*.md"), reverse=True) if folder.is_dir() else []:
        record = read_record(path)
        if not record.undoes and record.batch_id not in done:
            return record
    raise Refused(f"{user} has no bulk change left to undo.")


def prepare_undo(body: dict, root: Path, names: dict[str, str], user: str) -> Draft:
    wanted = text_field(body, "batch") if "batch" in body else None
    batch = find_batch(root, user, wanted) if wanted else latest_to_undo(root, user)
    done = undone_ids(root, user)
    if batch.batch_id in done:
        raise Refused(f"Batch {batch.batch_id} was already undone, by Batch {done[batch.batch_id]}.")
    page = find_page(batch.page)
    work, left = [], []
    for change in batch.changes:
        path = inside(root, root / change.path)
        current = read_entry(root, path)
        if current.text is None:
            left.append(f"{change.client}: the entry is gone")
            continue
        if fingerprint(current.text) != change.after:
            version = current.version()
            left.append(f"{change.client}: {version[1]} saved it at {version[0]}, after the batch" if version
                        else f"{change.client}: changed by hand after the batch")
            continue
        before = {t.option: t for t in ticked_now(Entry(path, change.before), page)} if change.before else {}
        now_on = {t.option: t for t in ticked_now(current, page)}
        remove = [now_on[o] for o in now_on if o not in before]
        restore = [before[o] for o in before if o not in now_on]
        if remove or restore:
            work.append((change, current, remove, restore))
    words = Counter()
    for _, _, remove, restore in work:
        items = [f"untick {shown(t.option, names)}" for t in remove]
        items += [f"tick {shown(t.option, names)} back" for t in restore]
        words[join_and(items)] += 1
    readback = [f"Undo Batch {batch.batch_id}: {batch.request}."]
    if work:
        readback.append(f"I'll put {len(work)} entries back as they were before it:")
        readback += [f"- {count}: {action}" for action, count in words.most_common()]
    if left:
        readback.append(f"Left as they are, because they changed since the batch: {len(left)}")
        readback += [f"- {item}" for item in left[:20]]
        if len(left) > 20:
            readback.append(f"- and {len(left) - 20} more")
    readback.append("Go ahead?" if work else "Nothing to undo.")
    base = combined(fingerprint(batch.path.read_text(encoding="utf-8")),
                    *sorted(f"{c.path}:{e.base}" for c, e, _, _ in work))

    def write(now: datetime) -> str | None:
        identifier, record_path = free_batch(root, user, now)
        changes = []
        for change, current, remove, restore in work:
            lines = current.lines
            for t in remove:
                if t.option == COMPLETE:
                    replace_complete(lines, "- Set As Complete: not ticked")
                else:
                    drop(lines, f"- {t.text} — set by {t.user}, {t.when}")
            for t in restore:
                if t.option == COMPLETE:
                    replace_complete(lines, f"- Set As Complete: ticked — set by {t.user}, {t.when}")
                else:
                    insert_tick(lines, box_of(page, t.option), f"- {t.text} — set by {t.user}, {t.when}")
            items = [f"unticked {t.text}" for t in remove] + [f"ticked {t.text} back" for t in restore]
            add_timeline(lines, [f"- {stamp(now)} — {user} — Undid Batch {batch.batch_id}: {', '.join(items)}"])
            new_text = finish(lines, now, user)
            if save(root, current.path, new_text, current.base):
                changes.append(Change(change.client, change.path, current.text, fingerprint(new_text)))
        if not changes:
            return None
        record = Batch(identifier, user, batch.page, batch.period, f"Undo of Batch {batch.batch_id}",
                       batch.batch_id, tuple(changes), record_path)
        write_record(root, record, now)
        return f"Saved. Batch {batch.batch_id} is undone on {len(changes)} entries (Batch {identifier})."

    return Draft("\n".join(readback), base, not work, write, "set of entries", None, True)
