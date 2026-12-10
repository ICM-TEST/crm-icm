import html
import re
from pathlib import Path

TAG = re.compile(r"\{\{([#^/]?)\s*([\w.]+)\s*\}\}")
HTML_BLOCK = re.compile(r"```html\n(.*?)\n```", re.S)
COMMENT = re.compile(r"<!--.*?-->\n?", re.S)
TEMPLATES = Path(__file__).resolve().parent.parent / "workspace" / "templates"


def lookup(stack: list, name: str):
    if name == ".":
        return stack[-1]
    for context in reversed(stack):
        if isinstance(context, dict) and name in context:
            return context[name]
    raise KeyError(f"The template asks for {name}, which the tool did not give.")


def closing(text: str, name: str, start: int) -> re.Match:
    depth = 1
    for match in TAG.finditer(text, start):
        if match.group(2) != name:
            continue
        depth += 1 if match.group(1) in ("#", "^") else -1 if match.group(1) == "/" else 0
        if depth == 0:
            return match
    raise KeyError(f"The template opens {name} and never closes it.")


def fill(text: str, stack: list) -> str:
    out, pos = [], 0
    while match := TAG.search(text, pos):
        out.append(text[pos:match.start()])
        kind, name = match.groups()
        if kind in ("#", "^"):
            end = closing(text, name, match.end())
            inner, value = text[match.end():end.start()], lookup(stack, name)
            if kind == "#" and isinstance(value, list):
                out.extend(fill(inner, stack + [item]) for item in value)
            elif kind == "#" and value:
                out.append(fill(inner, stack + [value] if isinstance(value, dict) else stack))
            elif kind == "^" and not value:
                out.append(fill(inner, stack))
            pos = end.end()
        elif kind == "/":
            raise KeyError(f"The template closes {name} without opening it.")
        else:
            out.append(html.escape(str(lookup(stack, name))))
            pos = match.end()
    out.append(text[pos:])
    return "".join(out)


def render(template: str, data: dict) -> str:
    source = (TEMPLATES / template).read_text(encoding="utf-8")
    block = HTML_BLOCK.search(source)
    return fill(COMMENT.sub("", block.group(1)), [data])
