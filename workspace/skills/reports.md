# Reports

A report is a live view: it is looked at, not kept. The tool pulls it and fills its HTML; you show it. Nothing is saved unless the person asks.

## Inputs
- Read: [../shared/tool.md](../shared/tool.md) ("Reports"), [../shared/work-pages.md](../shared/work-pages.md) (pages, options, workflow order), [../shared/client-fields.md](../shared/client-fields.md) (fields a filter can use).

## Report types

| `type` | Asked as | Needs |
|---|---|---|
| `status` | A list or count across clients on one page and year, e.g. "all provisional clients that are submitted" | `page`, `period`, and `status` (a list, any of them), or `complete` (`true` or `false`); `"without": true` for "not submitted" |
| `history` | "The full report" or "the history" of one client: every page, every year | `client`; optional `pages`, `"open_only": true` |
| `page` | One page for all clients, every year or period on file | `page` |
| `clients` | Clients by profile data, e.g. "all clients in one office" | nothing more |

A single card of the latest year is [client-card.md](client-card.md), not `history`.

## Filters

Any report but `history` takes `where`: profile fields and values as said, for example `{"Office": "harbour", "Practitioner": "Anika"}`. A `status` report also takes `set_by` (who last ticked something on the entry) and `note_has` (words in the latest note). Filters combine.
- **Filters carry forward.** Keep them for follow-ups and narrower versions until the person changes them or says "clear filters". A new report starts with none, unless the person says "same filters".
- A filter by year range or date isn't available yet: say so and offer the nearest report.

## Steps
1. Work out the type and filters from the request. If a `status` report has no page, or no year or period, ask.
2. For `history`, run `find-client` first, as [statuses.md](statuses.md) step 1 says.
3. Run `report` with the type and filters.
4. Exit 2: say what the output says, in plain words. A value that isn't an option comes back with the options: give them as written.
5. Exit 0: show the output as an HTML artifact, exactly as the tool gave it, shown open (see [../CLAUDE.md](../CLAUDE.md), "How you talk to people"). Never change, shorten or add to the HTML. Nothing else in the reply but one line saying what was understood: "Here's <the report's title>."

## Follow-up questions
Questions about a shown report are read only.
- A number or a few names from what is shown: answer in a plain line from the report.
- "Those" or "them" means the most recent list shown, narrowed ones included.
- A narrower or different list: run `report` again with the filters, and show the new one.
- A change asked for from a report goes through its own skill, with its own read-back: [update-profile.md](update-profile.md), [statuses.md](statuses.md), [notes.md](notes.md), [bulk.md](bulk.md).

## Saving
Only when the person asks ("save this report"). First say the name it will be saved under (`<yyyy-mm-dd hh-mm> <report title>`) and wait for a yes. Then run `report` again, the same request with `"save": true`. The first line of the output says where it was saved: tell the person in one plain line, then show the HTML from the rest of the output.

Saved reports are never edited or deleted through chat: reply `Saved reports are kept as they are. Your administrator can remove them from the Drive.`

## Output
The report in the chat. After a save, one plain line saying it was saved.

## Human check
None, unless saving: the person confirms the save, with the file name, before it is written.
