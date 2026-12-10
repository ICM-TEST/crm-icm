from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from files import inside, save, version_line
from rules import Refused, check_name

IGNORED = {".DS_Store", "Icon\r", "desktop.ini"}
LIMITS = (("staff", "Staff", 4), ("practitioners", "Practitioner", 2), ("offices", "Office", 2))
FOLDERS = (
    ("lists", "lists-folder.md"),
    ("clients", "clients.md"),
    ("outputs", "outputs.md"),
    ("outputs/reports", "reports-folder.md"),
)


@dataclass(frozen=True)
class Names:
    slots: tuple[tuple[str, str], ...]


def parse_names(body: dict) -> Names:
    slots = []
    for key, slot, limit in LIMITS:
        value = body.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise Refused(f'"{key}" must be a list of names.')
        names = [check_name(v, f"{slot.lower()} name") for v in value]
        if len(names) > limit:
            raise Refused(f"At most {limit} {key}: there are {limit} {slot} slots.")
        if len(set(n.casefold() for n in names)) != len(names):
            raise Refused(f"The same name appears twice in {key}.")
        if key == "staff":
            if not names:
                raise Refused("Give at least one staff member.")
            names.sort(key=str.casefold)
        slots += [(f"{slot} {i + 1}", names[i] if i < len(names) else "") for i in range(limit)]
    return Names(tuple(slots))


def unused(root: Path) -> list[str]:
    return sorted(p.name for p in root.iterdir() if p.name not in IGNORED)


def readback(names: Names) -> str:
    rows = "\n".join(f"| {slot} | {name} |" for slot, name in names.slots)
    return f"The CRM will be set up with this names table:\n\n| Slot | Name |\n|---|---|\n{rows}"


def names_file(names: Names, now: datetime, user: str) -> str:
    rows = "\n".join(f"| {slot} | {name} |" for slot, name in names.slots)
    return (
        f"# names\n{version_line(now, user)}\n\n"
        "Each slot and the display name it stands for. Written once at setup by the system provider. "
        "Claude reads this file and never edits it.\n\n"
        f"| Slot | Name |\n|---|---|\n{rows}\n"
    )


def build(root: Path, templates: Path, names: Names, now: datetime, user: str) -> None:
    if unused(root):
        raise Refused(f"The CRM folder isn't empty ({', '.join(unused(root)[:5])}). Setup only runs on an empty folder.")
    for relative, template in FOLDERS:
        folder = inside(root, root / relative)
        folder.mkdir(parents=True, exist_ok=True)
        save(root, folder / "CONTEXT.md", (templates / template).read_text(encoding="utf-8"), "new")
    save(root, root / "lists" / "names.md", names_file(names, now, user), "new")
    save(root, root / "CONTEXT.md", (templates / "crm.md").read_text(encoding="utf-8"), "new")
