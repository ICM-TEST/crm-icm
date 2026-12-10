from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from bulk import matches
from contexts import template
from files import client_folder, make_folder, periods, save
from profile import check_value, find_field, slot_name
from render import render
from request import bool_field, list_field, map_field, text_field
from rules import (PAGES, PATHS, Page, Refused, check_name, check_period, clean_text, find_page, fold,
                   join_or, period_sort_key, resolve_option, shown)
from views import (ClientView, EntryView, activity, all_clients, chips, client_view, entry_view, furthest,
                   is_active, is_provisional, mmdd, page_entries, short, side, still_to_happen, value)

REPORT_FIELDS = {"data", "user", "type", "page", "period", "status", "complete", "without", "where", "set_by",
                 "note_has", "pages", "open_only", "save", "client"}
TABLE_LIMIT = 200
TOP_TYPES = 5
NOT_SAVED = 'Not saved · say "save this report" to keep a copy in outputs/reports'
LABELS = {"Assigned tax practitioner": "Practitioner"}
SWAPS = ("Sign-up", "Rental income", "Language")


@dataclass
class Report:
    template: str
    title: str
    data: dict
    totals: list[str]
    headers: list[str]
    rows: list[list[str]]
    filters: list[str] = field(default_factory=list)


def pct(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


def label(name: str) -> str:
    return LABELS.get(name, name)


def where_conditions(body: dict, names: dict[str, str]) -> list[tuple[object, str]]:
    found = []
    for key, said in map_field(body, "where").items():
        found.append((find_field(key), check_value(find_field(key), said, names)))
    return found


def where_chips(conditions: list[tuple[object, str]], names: dict[str, str]) -> list[str]:
    return [f"{label(f.name)}: {slot_name(v, names) if f.kind == 'slot' else v}" for f, v in conditions]


def in_scope(root: Path, conditions: list, page: Page | None) -> tuple[list[ClientView], int]:
    clients = [c for c in all_clients(root) if is_active(c)]
    if page and page.per_period:
        clients = [c for c in clients if is_provisional(c)]
    return [c for c in clients if matches(c.values, conditions)], len(clients)


def bars(groups: list[tuple[str, int, int]], top: int | None) -> list[dict]:
    ordered = sorted(groups, key=lambda g: (-g[1], g[0]))
    if top:
        ordered = [g for g in ordered if g[1]][:top]
    return [{"label": g[0], "width": pct(g[1], g[2]), "count": f"{g[1]} / {g[2]} · {pct(g[1], g[2])}%"}
            for g in ordered]


def breakdown(field_name: str, scope: list[ClientView], hits: set[str], names: dict[str, str],
              top: int | None) -> list[tuple[str, int, int]]:
    groups: dict[str, list[int]] = {}
    for client in scope:
        counts = groups.setdefault(value(client, field_name, names), [0, 0])
        counts[1] += 1
        counts[0] += client.name in hits
    return [(g, m, n) for g, (m, n) in groups.items()]


def breakdown_fields(conditions: list) -> list[str]:
    fixed = {f.name for f, _ in conditions}
    chosen = []
    for wanted in ("Assigned tax practitioner", "Office", "Client type"):
        if wanted not in fixed:
            chosen.append(wanted)
            continue
        swap = next((s for s in SWAPS if s not in fixed and s not in chosen), None)
        if swap:
            chosen.append(swap)
    return chosen


def heading(field_name: str) -> str:
    if field_name == "Assigned tax practitioner":
        return "By practitioner · matches / their in-scope clients"
    return f"By {field_name.lower()} · matches / in scope"


def copies_line(clients: list[ClientView], views: dict[str, EntryView | None]) -> str:
    names = [c.name for c in clients if c.has_copy or (views.get(c.name) and views[c.name].has_copy)]
    return ", ".join(names)


def note_cells(view: EntryView | None) -> tuple[str, str]:
    if not view or not view.note:
        return "–", ""
    return short(view.note.text), f"{view.note.user} · {mmdd(view.note.when)}"


def asked_statuses(body: dict, page: Page, names: dict[str, str], user: str) -> tuple[list[str], bool | None, bool]:
    statuses = [resolve_option(s, page, names, user) for s in list_field(body, "status")]
    complete = bool_field(body, "complete")
    without = bool(bool_field(body, "without"))
    if statuses and complete is not None:
        raise Refused('Ask for statuses or for complete, not both in one report.')
    if without and not statuses:
        raise Refused('"without" needs the statuses it leaves out.')
    return statuses, complete, without


def status_report(body: dict, root: Path, names: dict[str, str], user: str, now: datetime) -> Report:
    page = find_page(text_field(body, "page"))
    period = check_period(page, text_field(body, "period"))
    statuses, complete, without = asked_statuses(body, page, names, user)
    conditions = where_conditions(body, names)
    set_by = fold(clean_text(body["set_by"], "set by", 80)) if "set_by" in body else ""
    note_has = fold(clean_text(body["note_has"], "note words", 80)) if "note_has" in body else ""
    scope, _ = in_scope(root, conditions, page)
    views = {c.name: entry_view(root, c.folder, page, period) for c in scope}

    def hit(client: ClientView) -> bool:
        view = views[client.name]
        if statuses:
            has = bool(view) and bool(set(statuses) & (set(view.status) | set(view.kpi)))
            if has == without:
                return False
        elif complete is not None and (not view or view.complete != complete):
            return False
        if set_by and (not view or not fold(view.last_user).startswith(set_by)):
            return False
        if note_has and (not view or not view.note or note_has not in fold(view.note.text)):
            return False
        return True

    found = [c for c in scope if hit(c)]
    hits = {c.name for c in found}
    asked = join_or([shown(s, names) for s in statuses]) if statuses else (
        "Complete" if complete else "Not complete" if complete is False else "")
    filter_words = f"Not at {asked}" if without else asked
    chips_ = where_chips(conditions, names) + ([f"Last set by: {body['set_by']}"] if set_by else []) + (
        [f"Note has: {body['note_has']}"] if note_has else [])
    where = period if page.per_period else f"{page.name} {period}"
    title = " · ".join([page.name, period] + ([filter_words] if filter_words else []) + [c.split(": ", 1)[1] for c in chips_])
    complete_n = sum(1 for c in found if views[c.name] and views[c.name].complete)
    scope_words = "active clients" + (" with provisional tax Yes" if page.per_period else "") + (
        f" matching {', '.join(chips_)}" if chips_ else "")
    rows = []
    for client in found:
        view = views[client.name]
        note, note_by = note_cells(view)
        rows.append({"client": client.name, "client_type": value(client, "Client type", names),
                     "practitioner": value(client, "Assigned tax practitioner", names),
                     "office": value(client, "Office", names),
                     "chips": chips(page, view, names) if view else [],
                     "last_set": f"{view.last_user} · {mmdd(view.last_when)} {view.last_when[11:16]}"
                     if view and view.last_when else "–",
                     "note": note, "note_by": note_by, "complete": bool(view and view.complete)})
    data = {
        "title": title, "fixed": ["Active clients only"] + (["Provisional: Yes"] if page.per_period else []),
        "chips": chips_, "matches": len(found), "in_scope": len(scope), "percent": pct(len(found), len(scope)),
        "scope_words": "clients in scope" if filter_words else "clients match",
        "scope_line": f"In scope: {scope_words}. The other {len(scope) - len(found)} aren't "
                      f"{filter_words or 'a match'}.",
        "tiles": {"has_status": bool(filter_words), "matches": len(found), "in_scope": len(scope),
                  "percent": pct(len(found), len(scope)), "filter": filter_words, "complete": complete_n,
                  "complete_percent": pct(complete_n, len(found)), "open": len(found) - complete_n,
                  "open_percent": pct(len(found) - complete_n, len(found)), "others": len(scope) - len(found),
                  "others_label": f"At {asked}" if without else f"Not at {asked}",
                  "others_percent": pct(len(scope) - len(found), len(scope))},
        "breakdowns": [{"heading": heading(f), "bars": bars(breakdown(f, scope, hits, names, None),
                                                              TOP_TYPES if f == "Client type" else None)}
                       for f in breakdown_fields(conditions)],
        "status_mode": True, "rows": rows, "copies": copies_line(scope, views),
    }
    table = [[r["client"], r["client_type"], r["practitioner"], r["office"],
              ", ".join(c["text"] for c in r["chips"]) or "–", r["last_set"],
              r["note"] + (f" ({r['note_by']})" if r["note_by"] else ""), "✓" if r["complete"] else "Open"]
             for r in rows]
    totals = [f"Matches: {len(found)} of {len(scope)} in scope ({pct(len(found), len(scope))}%)",
              f"Set As Complete: {complete_n} of {len(found)}", f"Still open: {len(found) - complete_n} of {len(found)}",
              f"Not matching: {len(scope) - len(found)} of {len(scope)}"]
    return Report("report-dashboard.md", title, data, totals,
                  ["Client", "Client type", "Practitioner", "Office", "Ticked", "Last set by", "Latest note",
                   "Complete"], table, [where] + chips_)


def client_list(body: dict, root: Path, names: dict[str, str], user: str, now: datetime) -> Report:
    conditions = where_conditions(body, names)
    scope, all_active = in_scope(root, conditions, None)
    chips_ = where_chips(conditions, names)
    title = (" · ".join(c.split(": ", 1)[1] for c in chips_) + " clients") if chips_ else "All active clients"
    hits = {c.name for c in scope}
    fields = ["Assigned tax practitioner", "Provisional tax", "Client type"]
    rows = [{"client": c.name, "client_type": value(c, "Client type", names),
             "practitioner": value(c, "Assigned tax practitioner", names), "office": value(c, "Office", names),
             "provisional": value(c, "Provisional tax", names), "sign_up": value(c, "Sign-up", names)} for c in scope]

    def list_bars(name: str) -> list[dict]:
        groups = breakdown(name, scope, hits, names, None)
        found = [(g, m, len(scope)) for g, m, _ in groups]
        return bars(found, TOP_TYPES if name == "Client type" else None)

    data = {"title": title, "fixed": ["Active clients only"], "chips": chips_, "matches": len(scope),
            "in_scope": all_active, "percent": pct(len(scope), all_active), "scope_words": "active clients",
            "scope_line": f"In scope: active clients{' matching ' + ', '.join(chips_) if chips_ else ''}.",
            "tiles": False, "status_mode": False, "rows": rows, "copies": copies_line(scope, {}),
            "breakdowns": [{"heading": f"By {label(f).lower()} · count / matches", "bars": list_bars(f)}
                           for f in fields]}
    table = [[r["client"], r["client_type"], r["practitioner"], r["office"], r["provisional"], r["sign_up"]]
             for r in rows]
    return Report("report-dashboard.md", title, data, [f"Clients: {len(scope)} of {all_active} active"],
                  ["Client", "Client type", "Practitioner", "Office", "Provisional", "Sign-up"], table, chips_)


def plural(n: int, page: Page) -> str:
    word = "period" if page.per_period else "tax year"
    return f"{n} {word}{'' if n == 1 else 's'}"


def history(body: dict, root: Path, names: dict[str, str], user: str, now: datetime) -> Report:
    client = client_view(root, client_folder(root, text_field(body, "client")).name)
    wanted = [find_page(p) for p in list_field(body, "pages")] or list(PAGES)
    open_only = bool(bool_field(body, "open_only"))
    chips_ = ([f"Pages: {', '.join(p.name for p in wanted)}"] if len(wanted) < len(PAGES) else []) + (
        ["Open only"] if open_only else [])
    tiles, sections, table = [], [], []
    for page in [p for p in PAGES if p in wanted]:
        views = sorted(page_entries(root, client, page), key=lambda v: period_sort_key(v.period), reverse=True)
        done = sum(v.complete for v in views)
        tiles.append({"page": page.name, "on_file": plural(len(views), page), "open": len(views) - done,
                      "complete": done})
        shown_views = [v for v in views if not (open_only and v.complete)]
        rows = []
        for view in shown_views:
            after, gap = still_to_happen(page, view)
            note, note_by = note_cells(view)
            cells = chips(page, view, names)
            rows.append({"period": view.period, "chips": cells, "has_chips": bool(cells),
                         "next": "–" if view.complete else ", ".join(after),
                         "gap": f"Not ticked, though later steps are: {', '.join(gap)}." if gap else "",
                         "note": note, "note_by": note_by, "complete": view.complete})
            table.append([page.name, view.period, ", ".join(c["text"] for c in cells) or "–", rows[-1]["next"],
                          note, "✓" if view.complete else "Open"])
        if views:
            meta = f"{plural(len(views), page)} · newest first"
        elif page.per_period and not (client.folder / page.name).is_dir():
            meta = "not provisional"
        else:
            meta = "nothing on file yet"
        sections.append({"page": page.name, "meta": meta, "has_rows": bool(rows), "rows": rows,
                         "period_label": "Period" if page.per_period else "Year"})
    copies = client.name if client.has_copy or any(
        v.has_copy for p in PAGES for v in page_entries(root, client, p)) else ""
    data = {"name": client.name, "client_type": value(client, "Client type", names),
            "practitioner": value(client, "Assigned tax practitioner", names),
            "office": value(client, "Office", names),
            "pills": [value(client, "Status", names), f"Provisional: {value(client, 'Provisional tax', names)}",
                      value(client, "Sign-up", names)],
            "chips": chips_, "tiles": tiles, "sections": sections, "copies": copies}
    totals = [f"{t['page']}: {t['on_file']}, {t['open']} open, {t['complete']} complete" for t in tiles]
    return Report("client-history.md", f"{client.name} · history", data, totals,
                  ["Page", "Year or period", "Ticked", "Still to happen", "Latest note", "Complete"], table, chips_)


def page_years(body: dict, root: Path, names: dict[str, str], user: str, now: datetime) -> Report:
    page = find_page(text_field(body, "page"))
    conditions = where_conditions(body, names)
    scope, all_scope = in_scope(root, conditions, page)
    chips_ = where_chips(conditions, names)
    views = {c.name: {v.period: v for v in page_entries(root, c, page)} for c in scope}
    on_file = sorted({p for found in views.values() for p in found}, key=period_sort_key)
    steps = PATHS[page.name]
    years = []
    for period in on_file:
        started = [found[period] for found in views.values() if period in found]
        done = sum(v.complete for v in started)
        at = [furthest(page, v) for v in started]
        stages = [{"step": s.label, "count": at.count(i), "started": len(started),
                   "percent": pct(at.count(i), len(started))} for i, s in enumerate(steps) if at.count(i)]
        years.append({"period": period, "started": len(started), "in_scope": len(scope),
                      "percent": pct(len(started), len(scope)), "complete": done, "open": len(started) - done,
                      "not_started": len(scope) - len(started), "stages": stages})
    show_table = len(scope) <= TABLE_LIMIT or bool(conditions)
    rows, table = [], []
    for client in scope:
        cells = []
        for period in on_file:
            view = views[client.name].get(period)
            if view is None:
                cells.append({"none": True, "step": "", "side": [], "complete": False})
                continue
            top = furthest(page, view)
            step = steps[top].label if top is not None and not view.complete else ""
            sides = [] if top is not None else [shown(o, names) for o in side(page, view)]
            cells.append({"none": False, "step": step, "side": sides, "complete": view.complete})
        rows.append({"client": client.name, "practitioner": value(client, "Assigned tax practitioner", names),
                     "cells": cells})
        table.append([client.name, rows[-1]["practitioner"]] + [
            "–" if c["none"] else "✓ Complete" if c["complete"] else c["step"] or ", ".join(c["side"])
            for c in cells])
    span = ", ".join(on_file) if on_file else "nothing on file yet"
    title = f"{page.name} · {span}"
    foot = ("Read only · not saved · large lists show the year summaries first; ask to narrow the client table"
            if show_table else f"Read only · not saved · {len(scope)} clients: narrow by practitioner, office or "
                               "client type to see the client table")
    data = {"title": title, "fixed": ["Active clients only"] + (["Provisional: Yes"] if page.per_period else []),
            "chips": chips_, "years": years,
            "scope": {"matches": len(scope), "all_active": all_scope, "percent": pct(len(scope), all_scope),
                      "words": ", ".join(chips_)} if chips_ else False,
            "table": {"shown": len(rows), "in_scope": len(scope), "periods": on_file, "rows": rows}
            if show_table else False,
            "in_scope": len(scope), "foot": foot}
    totals = [f"{y['period']}: {y['started']} of {y['in_scope']} started, {y['complete']} complete, "
              f"{y['open']} open, {y['not_started']} not started" for y in years]
    return Report("page-years.md", title, data, totals, ["Client", "Practitioner"] + on_file, table, chips_)


TYPES = {"status": status_report, "clients": client_list, "history": history, "page": page_years}


def markdown(report: Report, user: str, now: datetime) -> str:
    lines = [f"# {report.title}", "", f"- Filters: {', '.join(report.filters) or 'none'}",
             f"- Pulled: {now:%Y-%m-%d %H:%M} for {user}", "", "## Totals", ""]
    lines += [f"- {t}" for t in report.totals] + ["", "## Clients", ""]
    lines += ["| " + " | ".join(report.headers) + " |", "|" + "---|" * len(report.headers)]
    lines += ["| " + " | ".join(c.replace("|", "/") for c in row) + " |" for row in report.rows]
    return "\n".join(lines) + "\n"


def save_report(root: Path, report: Report, user: str, now: datetime) -> str:
    outputs, folder = root / "outputs", root / "outputs" / "reports"
    make_folder(root, outputs, template("outputs.md"))
    make_folder(root, folder, template("reports-folder.md"))
    title = "".join(ch for ch in report.title if ch not in '/\\:*?"<>|')[:100].rstrip()
    for stamp in (f"{now:%Y-%m-%d %H-%M}", f"{now:%Y-%m-%d %H-%M-%S}"):
        path = folder / f"{stamp} {title}.md"
        if save(root, path, markdown(report, user, now), "new"):
            return f"outputs/reports/{path.name}"
    raise Refused("A report with this name was saved this same second. Try again.")


def report(body: dict, root: Path, names: dict[str, str], now: datetime) -> str:
    user = check_name(text_field(body, "user"), "user name")
    kind = text_field(body, "type")
    if kind not in TYPES:
        raise Refused(f'"type" must be one of {", ".join(TYPES)}, not "{kind}".')
    needs = {"status": {"page", "period"}, "page": {"page"}, "history": {"client"}, "clients": set()}[kind]
    allowed = {"status": {"page", "period", "status", "complete", "without", "where", "set_by", "note_has"},
               "page": {"page", "where"}, "history": {"client", "pages", "open_only"}, "clients": {"where"}}[kind]
    extra = sorted(set(body) - allowed - {"data", "user", "type", "save"})
    if extra:
        raise Refused(f"A {kind} report doesn't take: {', '.join(extra)}.")
    missing = sorted(needs - set(body))
    if missing:
        raise Refused(f"A {kind} report needs: {', '.join(missing)}.")
    built = TYPES[kind](body, root, names, user, now)
    saved = save_report(root, built, user, now) if bool_field(body, "save") else ""
    footer = {"saved_line": f"Saved as {saved}" if saved else NOT_SAVED, "pulled": f"{now:%Y-%m-%d %H:%M}",
              "user": user}
    if saved and built.template == "page-years.md":
        built.data["foot"] = f"Saved as {saved}"
    html = render(built.template, {**built.data, **footer})
    return html if not saved else f"Saved as {saved}\n\n{html}"


def card(body: dict, root: Path, names: dict[str, str], now: datetime) -> str:
    user = check_name(text_field(body, "user"), "user name")
    client = client_view(root, client_folder(root, text_field(body, "client")).name)

    def v(name: str) -> str:
        return value(client, name, names)

    pages = []
    for page in PAGES:
        found = periods(client.folder, page)
        view = entry_view(root, client.folder, page, found[-1]) if found else None
        if page.per_period and not (client.folder / page.name).is_dir():
            pages.append({"page": page.name, "period": "–", "off": True, "chips": [], "has_chips": False,
                          "none": "Not provisional", "complete": False})
            continue
        cells = chips(page, view, names) if view else []
        pages.append({"page": page.name, "period": view.period if view else "–", "off": False, "chips": cells,
                      "has_chips": bool(cells), "complete": bool(view and view.complete),
                      "none": "" if cells else ("Nothing ticked" if view else "Nothing yet")})
    data = {"name": client.name, "client_type": v("Client type"), "status": v("Status"),
            "status_class": "active" if is_active(client) else "inactive", "sign_up": v("Sign-up"),
            "language": v("Language"), "phone": v("Contact number"), "other_numbers": v("Additional contact numbers"),
            "email": v("Email"), "other_emails": v("Additional emails"), "postal": v("Postal address"),
            "physical": v("Physical address"), "marital": v("Marital status"), "tax_number": v("Income tax number"),
            "id_number": v("ID number"), "passport": v("Passport number"), "provisional": v("Provisional tax"),
            "provisional_class": "yes" if is_provisional(client) else "no", "rental": v("Rental income"),
            "rental_class": "yes" if fold(v("Rental income")) == "yes" else "no", "bank": v("Bank"),
            "holder": v("Account holder"), "account": v("Account number"), "branch": v("Branch code"),
            "account_type": v("Account type"), "practitioner": v("Assigned tax practitioner"), "office": v("Office"),
            "balance": v("Balance due"), "notes": v("Notes"), "pages": pages, "shown": f"{now:%Y-%m-%d %H:%M}",
            "user": user}
    return render("client-card.md", data)


def client_activity(body: dict, root: Path) -> str:
    client = client_view(root, client_folder(root, text_field(body, "client")).name)
    events = activity(root, client)
    if not events:
        return f"{client.name}: nothing recorded yet."
    lines = [f"{client.name}: activity, newest first ({len(events)})"]
    lines += [f"- {e.when} — {e.user} — {e.where} — {e.text}" for e in events]
    return "\n".join(lines)
