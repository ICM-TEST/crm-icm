# Phase 3 report: bulk changes and undo (2026-12-10)

Phase 3 adds bulk changes: the same tick or untick on one page and year for many clients at once. Every bulk change writes a batch record, so it can be undone. Uncommitted, on the branch `phase-3-bulk` (built on `phase-2-records`), waiting for Ross's review. Every name below is made up.

## Where the build stands

```mermaid
flowchart LR
  P0["0 · Cowork probe"]:::done --> P1["1 · Ticks, save check,<br/>deploy, setup"]:::done --> P2["2 · Notes, profile,<br/>new client, log, merge"]:::done --> P3["3 · Bulk + undo"]:::done --> P4["4 · Reports, cards,<br/>activity"] --> P5["5 · check, migrate,<br/>import"] --> P6["6 · Rules tidied,<br/>live test, release"]
  classDef done fill:#0f7a4d,color:#fff,stroke:#0f7a4d
```

## How a bulk change and its undo run

```mermaid
sequenceDiagram
  actor Thandi
  participant Claude
  participant Tool as crm
  participant Drive as entries + CRM batches
  Thandi->>Claude: Tick Submitted for every active client, Income Tax 2026
  Claude->>Tool: plan bulk, where {Status: Active}
  Tool-->>Claude: 300 entries to change (first ten named) + Base
  Thandi->>Claude: yes
  Claude->>Tool: apply
  Tool->>Drive: 300 entries saved, each with a timeline line naming the batch
  Tool->>Drive: Batch – 2026-12-10 12-46-30 – Thandi Mokoena.md (every entry as it was)
  Note over Drive: Pieter ticks Invoiced on 4 of them
  Thandi->>Claude: That should have been 2025. Undo it.
  Claude->>Tool: plan undo
  Tool-->>Claude: 296 go back, 4 left: Pieter saved them after the batch
  Thandi->>Claude: yes
  Claude->>Tool: apply
  Tool->>Drive: 296 entries back, each with an "Undid Batch …" line, and a new batch record for the undo
```

## Choosing the clients

| Field | Chooses | Example |
|---|---|---|
| `clients` | Exact names, each from `find-client` | `["Anna Botes", "Ben Cele"]` |
| `where` | Profile values, all must match | `{"Office": "Main office", "Status": "Active"}` |
| `ticked` | Statuses already ticked on that entry | `["Docs Received"]` |
| `not_ticked` | Statuses not ticked on that entry | `["Invoiced"]` |

`clients` or `where` is required, so "every client" can't happen by leaving the selection out. `where` takes the same short forms and names as profile changes ("main", "Anika"). The read-back says how many entries change and names the first ten, plus those already as asked and those skipped: a duplicate copy to merge, or Provisional Tax on a client whose provisional tax is No.

## The batch record

`CRM batches/<user name>/Batch – <yyyy-mm-dd hh-mm-ss> – <user name>.md`. Each person writes only in their own folder, so records never clash.

```
# Batch – 2026-12-10 12:46:30 – Thandi Mokoena
- Batch: 2026-12-10 12:46:30
- By: Thandi Mokoena
- Page: Income Tax
- Period: 2026
- Request: Tick Submitted on Income Tax 2026, for clients with Status: Active
- Undoes: nothing
- Files: 300

## Files

### clients/Anna Botes/Income Tax/2026/Anna Botes – Income Tax 2026.md
- Client: Anna Botes
- Before: <fingerprint of the entry before, or "new">
- After: <fingerprint of the entry the batch saved>
~~~~
<the whole entry as it was before>
~~~~
```

## Undo rules

- **Unchanged since the batch** (its fingerprint is still the one the batch saved): the ticks go back exactly as they were, with their original names and times. A line `Undid Batch <time>: unticked Submitted` is added. The batch's own timeline lines stay, so the history shows both the mistake and the undo.
- **Changed since:** left alone and listed, with who saved it and when.
- **An undo is a batch too,** so it can be undone. "Undo the last bulk change" skips undos and batches already undone. To redo, name the undo's batch.
- **Undone twice:** refused, naming the undo that did it.
- **A damaged record** (someone edited it, so its text no longer matches its fingerprint): refused.

## The 300-client run (scratch folder)

| Step | Result | Time |
|---|---|---|
| Plan: tick Submitted for every active client | 300 entries to change, 60 of them with Docs Received already | 0.1 s |
| Apply | 300 entries saved, 240 of them new; a batch record of 76 KB | 0.4 s |
| Pieter ticks Invoiced on 4 entries | | |
| Plan undo | 296 go back; 4 left, each naming Pieter and the time | |
| Apply undo | 296 back. Submitted is still on only Pieter's 4, Docs Received kept on all 60 | 0.2 s |

## Tests

63 tests in 7 files, all passing (6 new). The scan is clean. With undo's "changed since" guard switched off, the undo test fails.

New tests cover: choosing by office with a read-back of who's affected; the batch record; undo that puts back untouched entries, restores ticks with their original stamps and lists changed ones; undo of an undo; already undone; the save check on a bulk change (nothing saved, no record written); selection refusals; filtering on what's ticked; skipping a duplicate copy; a damaged record.

## Found and fixed while testing

Two batches by the same person in the same second clashed. A batch now takes the next free second for its name.

## Decisions taken, for Ross to confirm

1. **Undo is per person.** Each person undoes only their own bulk changes. An administrator undoing someone else's would need a provider command.
2. **Entries a bulk change created stay after an undo,** with nothing ticked and their timeline. Deleting files is never done by the tool.
3. **Bulk changes ticks only:** not notes, profile fields or new clients.
4. **Batch records are kept until deleted.** The plan's 90-day clean-up comes with `check` in Phase 5.
5. **If something stops a bulk change halfway** (the Mac sleeps, Drive fails), the entries already saved stay saved but no record is written, so they can't be undone together. Each one still shows the batch in its timeline. Writing the record as it goes would fix this; I'd add it if you want it.

## Not in this phase

Reports, the client card, `activity` (4). `check`, `migrate`, `import` (5). The rules' final tidy and the live test (6).
