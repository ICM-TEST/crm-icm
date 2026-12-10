# Statuses

Tick or untick statuses, or Set As Complete, on one page for one client and one year or period. The tool does every check and the save.

## Inputs
- Read: [../shared/tool.md](../shared/tool.md), [../shared/work-pages.md](../shared/work-pages.md) (what pages and options mean).

## Steps
1. Run `find-client` with the name they gave. "Found": use that name. "Closest match" or "Several clients match": ask which client, then go on with the exact name. "No client matches": say so and stop.
2. Run `plan` with `"change": "entry"`, the client, page, year or period, and the statuses to tick or untick as they said them. Use `complete` for Set As Complete. A note given with it goes in `note`.
3. Exit 2: say what the output says, in plain words, and stop. A value that isn't an option comes back with the page's options: give them as written. A duplicate copy: merge it first ([../shared/drive-layout.md](../shared/drive-layout.md), "Conflict copies").
4. Show the read-back word for word, without the `Base:` line. If it says "Nothing to change.", stop there. Otherwise wait for a clear yes.
5. Run `apply` with the same request and the `Base:` from `plan`.
6. Exit 1: someone changed the entry. Say who and when, show the new read-back, wait for a new yes, and `apply` again with the new `Base:`.

## Output
The tool's "Saved." line, in plain words.

## Human check
Step 4: the staff member confirms before anything is saved.
