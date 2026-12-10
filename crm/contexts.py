from pathlib import Path

from rules import Page

TEMPLATES = Path(__file__).resolve().parent.parent / "workspace" / "templates" / "drive-context"


def template(name: str) -> str:
    lines = (TEMPLATES / name).read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if not line.strip().startswith("<!--")]
    return "\n".join(kept).rstrip("\n") + "\n"


def kind(page: Page) -> str:
    return "period" if page.per_period else "tax year"


def client_context(client: str) -> str:
    return template("client.md").replace("<Client Name>", client)


def page_context(client: str, page: Page) -> str:
    text = template("page.md").replace("<Client Name>", client).replace("<Page>", page.name)
    return text.replace("<tax year | period>", kind(page))


def year_context(client: str, page: Page, period: str, entry_file: str) -> str:
    title, rest = template("year.md").split("\n", 1)
    title = title.replace("<Page>", page.name).replace("<tax year | period>", period)
    rest = rest.replace("<Client Name>", client).replace("<Page>", page.name)
    rest = rest.replace("<tax year | period>", f"{kind(page)} {period}").replace("<entry file name>", entry_file)
    return f"{title}\n{rest}"


def merged_context() -> str:
    return template("merged.md")


def batches_context() -> str:
    return template("batches.md")


def user_batches_context(user: str) -> str:
    return template("batches-user.md").replace("<user name>", user)
