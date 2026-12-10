# Bulk changes and undo

Tick or untick the same status on one page and year or period for many clients at once, and undo it. The tool does every check and the save, and keeps a record of each bulk change so it can be undone.

## Inputs
- Read: [../shared/tool.md](../shared/tool.md), [../shared/work-pages.md](../shared/work-pages.md) (pages and options), [../shared/client-fields.md](../shared/client-fields.md) (fields for choosing clients).

## A bulk change
1. Work out which clients from what the person said: a list of names (each checked with `find-client`), profile conditions such as office, practitioner, status or client type, and statuses that must already be ticked or not ticked on that entry. If it isn't clear which clients, ask.
2. Run `plan` with `"change": "bulk"`, `page`, `period`, the statuses in `tick`, `untick` or `complete`, and the clients: `clients` (exact names), `where` (for example `{"Office": "Main office", "Status": "Active"}`), `ticked`, `not_ticked`.
3. Show the read-back word for word, without the `Base:` line: how many entries change, which ones (the first ten), which are already as asked and which are skipped. Wait for a clear yes, then `apply` with the same request and the `Base:`.
4. Exit 1: one of the entries changed since the read-back. Show the new read-back and ask again.

## Undo
5. "Undo the last bulk change": run `plan` with `"change": "undo"`. It finds this person's latest bulk change that hasn't been undone. To undo a particular one, give `batch`: its date and time from the "Saved." line, as `yyyy-mm-dd hh:mm:ss`.
6. Show the read-back word for word: which entries go back, and which are left because someone changed them since. Wait for a clear yes, then `apply`.
7. Entries left as they are need fixing one at a time, with [statuses.md](statuses.md). Say which.

## Output
The tool's "Saved." line, in plain words, with the batch's date and time so it can be undone.

## Human check
Steps 3 and 6: the staff member confirms before anything is saved.
