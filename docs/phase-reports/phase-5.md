# Phase 5 report: check, migrate and import (2026-12-10)

Phase 5 adds the three provider commands. They run from the provider's Mac, never in a staff chat. Committed on `phase-5-maintenance`. Every name below is made up.

## Where the build stands

```mermaid
flowchart LR
  P1["1 · Ticks, save check,<br/>deploy, setup"]:::done --> P2["2 · Notes, profile,<br/>new client, merge"]:::done --> P3["3 · Bulk + undo"]:::done --> P4["4 · Card, reports,<br/>activity"]:::done --> P5["5 · check, migrate,<br/>import"]:::done --> P6["6 · Rules tidied,<br/>live test, release"]
  classDef done fill:#0f7a4d,color:#fff,stroke:#0f7a4d
```

## The import, step by step

```mermaid
flowchart TD
  A["Old CRM export<br/>~/crm-import/clients.csv"] --> B["request.json<br/>mapping + values"]
  B --> C{"crm import<br/>(dry run)"}
  C -->|rows to fix| D["Fix the export or the values"] --> C
  C -->|clean| E["confirm: true<br/>into a test folder"] --> F["Spot-check 10 cards,<br/>office counts, check"]
  F --> G["confirm: true<br/>into CLAUDE WORKSPACE FILES"]
```

## The three commands

| Command | Does | Writes |
|---|---|---|
| `import` | Loads clients from the old CRM's CSV. `mapping` pairs columns with fields; `values` turns old values into options. A dry run lists every row to fix: a value that isn't an option or is only close to one, a missing name, tax number, provisional tax or sign-up, a repeated name. Clients already on the Drive are skipped | Only with `"confirm": true`, and only when no row needs fixing. Each client gets a folder, profile, `Log – Import` with "Imported from the old CRM", and the page folders (Provisional Tax only if Yes) |
| `check` | Lists duplicate copies, files that aren't `.md`, folders that aren't a year or period, profile values that aren't options, tick lines the tool can't read, entries with no Version line, entries still in the old notes format, and batch records older than 90 days | Nothing |
| `migrate` | Turns old-format `###` notes into timeline lines, in time order, keeping the time, user, text and status snapshot ("statuses then: …") | Only with `"confirm": true`, each entry through the save check; one that changes meanwhile is left and listed |

## Example: a migrated entry

```
## Notes

- 2025-06-01 09:00 — Thandi Mokoena — Note: Client phoned, sending docs Friday. / Will chase if not. (statuses then: none)
- 2025-06-02 10:00 — Thandi Mokoena — Ticked Docs Received
- 2025-06-03 08:00 — Thandi Mokoena — Note: Second call. (statuses then: Docs Received)
```

## Guides updated

`setup/population-guide.md` steps 4–7 now use `crm import` with a `request.json` in the private `~/crm-import/` folder. `setup/onboarding.md` gains the migrate step in updates and a monthly `check`. `workspace/shared/tool.md` says the three are provider-only.

## Checks

| Check | Result |
|---|---|
| Tests | 78 in 9 files, all passing (6 new) |
| Scan | Clean |
| Planted bug: import loads despite rows to fix | 1 test fails |
| `check` on 300 clients | 0.33 s |
| Found while testing | `check` missed broken tick lines (a doubled `.md` in the file name). Fixed, and a test covers it |

## Decisions taken, for Ross to confirm

1. **Import is strict.** "Harbour" is refused where the option is "Harbour office", even though it's the only close match. The fix goes in `values` or the export, so nothing is guessed.
2. **The import log is `<Client> – Log – Import.md`**, the same per-user shape as every other log, in place of the plan's unnamed `Log.md`.
3. **Every imported client needs an income tax number, provisional tax and sign-up.** Status defaults to Active unless mapped.
4. **Migrate keeps the old status snapshot** inside the note text, so nothing is lost.
5. **The work-pages import is still not built.** It waits for the old CRM's page export, as the data-load plan says.
