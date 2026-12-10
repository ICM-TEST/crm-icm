import re
from dataclasses import dataclass

STAFF_SLOTS = ("Staff 1", "Staff 2", "Staff 3", "Staff 4")
ALL_SLOTS = STAFF_SLOTS + ("Practitioner 1", "Practitioner 2", "Office 1", "Office 2")
COMPLETE = "Set As Complete"
NAME_PATTERN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿĀ-ž][A-Za-zÀ-ÖØ-öø-ÿĀ-ž '’.&-]*")
YEAR_PATTERN = re.compile(r"(20\d\d)")
PERIOD_PATTERN = re.compile(r"(1st|2nd|3rd) Provisional (20\d\d)", re.IGNORECASE)
SLOT_IN_OPTION = re.compile(r"Staff [1-4]$")


class Refused(Exception):
    pass


@dataclass(frozen=True)
class Page:
    name: str
    per_period: bool
    status: tuple[str, ...]
    kpi: tuple[str, ...] | None


PAGES = (
    Page("Income Tax", False, (
        "Access Received", "Audit", "Audit Prepped", "Audit Submitted", "Await Access", "Dispute",
        "Docs Partially Received", "Docs Received", "E-filing Prepped Only", "Invoiced", "New Clients",
        "Prep In Progress – Staff 1", "Prep In Progress – Staff 2", "Prep In Progress – Staff 3",
        "Prep In Progress – Staff 4", "Prepped File", "Prepped Full", "Recon Sent", "Self-Assessment Issued",
        "Submitted", "Unresponsive",
    ), ("Prep Success – Staff 2", "Prep Success – Staff 3", "Prep Success – Staff 4", "Submitted – Staff 4")),
    Page("Provisional Tax", True, (
        "Docs Received", "Invoiced", "No Response – Table", "Not Responded – Default Yes", "Prepped", "Submitted",
        "Unresponsive / No Info", "Yes Response",
    ), ("Submitted – Staff 2", "Submitted – Staff 4")),
    Page("Admin Penalty", False, (
        "Await Client", "Invoiced", "Paid", "Remittance Awarded", "Remittance Denied", "SARS Penalty Notice Issued",
        "Submitted",
    ), None),
    Page("FICA", False, ("Await Client", "Client Unresponsive", "Invoiced", "Requested By SARS", "Submitted"), None),
    Page("Tax Clearance", False, ("Docs Partially Received", "Invoiced", "Requested", "Submitted"), None),
)


def check_name(value: str, what: str) -> str:
    text = " ".join(value.split())
    if not text:
        raise Refused(f"The {what} is empty.")
    if len(text) > 80:
        raise Refused(f"A {what} can be at most 80 characters.")
    for bad in ("/", "\\", ".."):
        if bad in text:
            raise Refused(f"A {what} can't contain {bad}.")
    if not NAME_PATTERN.fullmatch(text):
        raise Refused(f"A {what} can hold only letters, spaces, hyphens, apostrophes, full stops and &.")
    return text


def clean_text(value: str, what: str, limit: int) -> str:
    parts = ["".join(ch for ch in line if ch.isprintable()).strip() for line in value.splitlines()]
    text = " / ".join(" ".join(part.split()) for part in parts if part.strip())
    if len(text) > limit:
        raise Refused(f"A {what} can be at most {limit} characters.")
    return text


def find_page(value: str) -> Page:
    wanted = fold(value)
    for page in PAGES:
        if fold(page.name) == wanted:
            return page
    raise Refused(f'"{value}" is not a page. The pages are {join_or([p.name for p in PAGES])}.')


def check_period(page: Page, value: str) -> str:
    text = " ".join(value.split())
    if page.per_period:
        match = PERIOD_PATTERN.fullmatch(text)
        if not match:
            raise Refused(f'"{value}" is not a provisional period. Give it as, for example, 1st Provisional 2027.')
        return f"{match.group(1).lower()} Provisional {match.group(2)}"
    if not YEAR_PATTERN.fullmatch(text):
        raise Refused(f'"{value}" is not a tax year. Give the four-digit year, for example 2026.')
    return text


def period_sort_key(value: str) -> tuple[int, int]:
    match = PERIOD_PATTERN.fullmatch(value)
    if match:
        return int(match.group(2)), int(match.group(1)[0])
    return (int(value), 0) if YEAR_PATTERN.fullmatch(value) else (0, 0)


def fold(value: str) -> str:
    return " ".join(re.sub(r"[–—-]", " ", value).lower().split())


def join_or(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " or " + items[-1]


def join_and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def slot_of(option: str) -> str | None:
    match = SLOT_IN_OPTION.search(option)
    return match.group(0) if match else None


def shown(option: str, names: dict[str, str]) -> str:
    slot = slot_of(option)
    if slot and names.get(slot):
        return option[: -len(slot)] + names[slot]
    return option


def stored(option: str, names: dict[str, str]) -> str:
    slot = slot_of(option)
    if slot and names.get(slot):
        return f"{option} ({names[slot]})"
    return option


def option_from_stored(text: str, page: Page) -> str | None:
    for option in all_options(page):
        if text == option or (slot_of(option) and text.startswith(option + " (") and text.endswith(")")):
            return option
    return None


def all_options(page: Page) -> tuple[str, ...]:
    return page.status + (page.kpi or ())


def resolve_option(said: str, page: Page, names: dict[str, str], user: str) -> str:
    wanted = fold(said)
    hits = []
    for option in all_options(page):
        slot = slot_of(option)
        forms = {fold(option)}
        if slot and names.get(slot):
            base = option[: -len(slot)]
            full = names[slot]
            forms.add(fold(base + full))
            forms.add(fold(base + full.split()[0]))
            if fold(full) == fold(user):
                forms.add(fold(base + "me"))
                forms.add(fold(base + "for me"))
        if wanted in forms:
            hits.append(option)
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise Refused(f'"{said}" could mean {join_or([shown(h, names) for h in hits])}. Which one?')
    choices = [shown(o, names) for o in page.status]
    message = f'"{said}" is not an option. {page.name} statuses: {join_or(choices)}.'
    if page.kpi:
        message += f" KPI: {join_or([shown(o, names) for o in page.kpi])}."
    raise Refused(message)


@dataclass(frozen=True)
class Step:
    label: str
    options: tuple[str, ...]


PATHS = {
    "Income Tax": (
        Step("New Clients", ("New Clients",)), Step("Await Access", ("Await Access",)),
        Step("Access Received", ("Access Received",)), Step("Docs Partially Received", ("Docs Partially Received",)),
        Step("Docs Received", ("Docs Received",)),
        Step("Prep In Progress", tuple(f"Prep In Progress – {s}" for s in STAFF_SLOTS)),
        Step("Prepped", ("Prepped File", "Prepped Full", "E-filing Prepped Only")),
        Step("Submitted", ("Submitted",)), Step("Invoiced", ("Invoiced",)), Step(COMPLETE, (COMPLETE,)),
    ),
    "Provisional Tax": (
        Step("Docs Received", ("Docs Received",)), Step("Prepped", ("Prepped",)), Step("Submitted", ("Submitted",)),
        Step("Invoiced", ("Invoiced",)), Step(COMPLETE, (COMPLETE,)),
    ),
    "Admin Penalty": (
        Step("SARS Penalty Notice Issued", ("SARS Penalty Notice Issued",)), Step("Await Client", ("Await Client",)),
        Step("Submitted", ("Submitted",)),
        Step("Remittance Awarded or Remittance Denied", ("Remittance Awarded", "Remittance Denied")),
        Step("Invoiced", ("Invoiced",)), Step("Paid", ("Paid",)), Step(COMPLETE, (COMPLETE,)),
    ),
    "FICA": (
        Step("Requested By SARS", ("Requested By SARS",)), Step("Await Client", ("Await Client",)),
        Step("Submitted", ("Submitted",)), Step("Invoiced", ("Invoiced",)), Step(COMPLETE, (COMPLETE,)),
    ),
    "Tax Clearance": (
        Step("Requested", ("Requested",)), Step("Docs Partially Received", ("Docs Partially Received",)),
        Step("Submitted", ("Submitted",)), Step("Invoiced", ("Invoiced",)), Step(COMPLETE, (COMPLETE,)),
    ),
}


def on_path(page: Page, option: str) -> bool:
    return any(option in step.options for step in PATHS[page.name])


def chip_order(page: Page, options: list[str]) -> list[str]:
    path = [o for step in PATHS[page.name] for o in step.options]
    rank = {o: i for i, o in enumerate(path + list(page.status) + list(page.kpi or ()))}
    return sorted(options, key=lambda o: rank.get(o, len(rank)))
