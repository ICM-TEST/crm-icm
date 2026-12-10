# Look-up

Answer a read-only question about **one client**. Each kind of question gets one answer form. A list or count across clients is not a look-up: it goes to [reports.md](reports.md).

## Inputs
- Read: [../shared/tool.md](../shared/tool.md), [../shared/work-pages.md](../shared/work-pages.md) ("Workflow order").

## Steps
1. Run `find-client`, as [statuses.md](statuses.md) step 1 says.
2. Work out which kind of question it is, and run what the table says.

| Question | Run | Answer |
|---|---|---|
| One profile fact, e.g. "what's <client>'s phone number?" | `card` | One plain line with that fact, read from the card. Don't show the card |
| The whole client or profile | `card` | The client card ([client-card.md](client-card.md)) |
| "What's ticked on X's <page> <year or period>?" | `show` with `page` and `period` | A short list of each ticked option with who set it and when, plus Set As Complete if ticked. "Nothing recorded yet" becomes "Nothing yet for <page> <year>" |
| "What still needs to happen for X?" (a page and year or period) | `report`, type `history`, `pages` set to that page | From that year's row: done so far, still to happen, any gap flagged, and the latest note. One short block. Don't show the report |
| "Show the notes" for an entry | `show` with `page` and `period` | The notes in order, as the tool lists them |
| "What happened on X?", "who changed that?", "show me the log", a client's activity | `activity` | The lines as the tool gives them, newest first. If it is long, show the first 20 and offer the rest |
| Several clients at once, e.g. "who is submitted?" | none | [reports.md](reports.md) |

It writes nothing.

## Human check
None, nothing is written.
