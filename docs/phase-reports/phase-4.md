# Phase 4 report: card, reports and activity through the tool (2026-12-10)

Phase 4 moves every read-only view onto the tool. Claude no longer opens client files to build a card or a report. The tool reads them, counts and fills the HTML template, and Claude shows the page it returns. Committed on `phase-4-reports`. Every name below is made up.

## Where the build stands

```mermaid
flowchart LR
  P1["1 · Ticks, save check,<br/>deploy, setup"]:::done --> P2["2 · Notes, profile,<br/>new client, merge"]:::done --> P3["3 · Bulk + undo"]:::done --> P4["4 · Card, reports,<br/>activity"]:::done --> P5["5 · check, migrate,<br/>import"] --> P6["6 · Rules tidied,<br/>live test, release"]
  classDef done fill:#0f7a4d,color:#fff,stroke:#0f7a4d
```

## How a report runs now

```mermaid
sequenceDiagram
  actor Thandi
  participant Claude
  participant Tool as crm report
  participant T as templates/report-dashboard.md
  participant Drive as clients/
  Thandi->>Claude: All Income Tax 2026 clients that are submitted, main office
  Claude->>Tool: type status, page, period, status [Submitted], where {Office: main}
  Tool->>Drive: profiles and the 2026 entries only
  Tool->>T: fills the HTML block with exact counts and rows
  Tool-->>Claude: finished HTML
  Claude-->>Thandi: shows it as an artifact, untouched
```

## New commands

| Command | Returns |
|---|---|
| `card` | The client card as HTML: profile plus the latest year on each page |
| `report` | One of four reports as HTML: `status`, `history`, `page` (one page across years), `clients` (client list). `"save": true` also writes a markdown copy to `outputs/reports/` |
| `activity` | One client's whole timeline, newest first: every tick, untick and note from every entry, and every profile change from the logs |

`show` now lists all of an entry's notes, not the last five.

## The templates stay the one home for the look

The four HTML templates keep their styles, layout and script exactly. Only the placeholders changed, from wording meant for Claude (`{{latest note text, or –}}`) to names the tool fills (`{{note}}`, `{{#rows}}…{{/rows}}`). A change to the look is still a change to the template only.

## Skills rewritten

`reports.md`, `client-card.md` and `look-up.md` now run the tool. `drive-layout.md` "Finding things" now says: never search or open client files yourself.

## Checks

| Check | Result |
|---|---|
| Tests | 72 in 8 files, all passing (9 new) |
| Scan | Clean |
| Planted bug: "not submitted" turned around | 2 tests fail |
| 300 clients: status report (60 matches) | 0.24 s, 27 KB of HTML |
| 300 clients: Income Tax across years | 0.16 s; table left out over 200 clients, as the template says |
| 300 clients: client list | 0.10 s, 40 KB of HTML |

## Decisions taken, for Ross to confirm

1. **The tool fills the HTML, Claude only shows it.** Counts can't drift and the look can't wander. The cost: a 300-row list is about 40 KB that Claude repeats into the artifact.
2. **Filters not built yet:** a date range on "last set", and "open only" on the page-across-years report. The skill says so and offers the nearest report.
3. **"Not complete"** counts entries that exist without Set As Complete, as the spec says. Clients with no entry that year aren't in it.
4. **The gap line lists every earlier main-path step not ticked.** On Income Tax that often names New Clients, Await Access and Access Received, which many clients skip. It follows `work-pages.md` exactly; a shorter rule (only steps from Docs Received on) would be a rules change.
5. **The card has no "recent activity" lines** yet, though the plan mentioned them. Adding them changes the card's look, so it waits for your preview.
