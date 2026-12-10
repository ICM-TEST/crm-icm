# Phase 2 report: every client record goes through the tool (2026-12-10)

Phase 2 moves notes, profile changes, new clients, the client log and merging duplicate copies into the `crm` tool. Claude no longer edits a client file itself for any of them. Uncommitted, on the branch `phase-2-records`, waiting for Ross's review. Every name below is made up.

## Where the build stands

```mermaid
flowchart LR
  P0["0 · Cowork probe"]:::done --> P1["1 · Ticks, save check,<br/>deploy, setup"]:::done --> P2["2 · Notes, profile,<br/>new client, log, merge"]:::done --> P3["3 · Bulk + undo"] --> P4["4 · Reports, cards,<br/>activity"] --> P5["5 · check, migrate,<br/>import"] --> P6["6 · Rules tidied,<br/>live test, release"]
  classDef done fill:#0f7a4d,color:#fff,stroke:#0f7a4d
```

## One route for every change

Every change is now `plan` then `apply`, with a `change` field saying which kind. Each kind has the same shape: read the files, build the read-back and a fingerprint (`Base`), then save only if the fingerprint still matches.

```mermaid
flowchart TB
  REQ["plan / apply<br/>change: …"] --> E["entry<br/>ticks, unticks, complete, note"]
  REQ --> F["fix-note<br/>correct or remove"]
  REQ --> P["profile<br/>any field"]
  REQ --> N["new-client"]
  REQ --> M["merge<br/>log, profile, entry"]
  E & F --> ENTRY["entry .md<br/>status boxes + timeline"]
  P --> PROF["Profile .md"] --> LOG["your Log .md<br/>one line per field"]
  N --> FOLDER["client folder, profile,<br/>log, page folders"]
  M --> SPARE["spare copy → merged/"]
```

## The timeline in each entry

The Notes section is the entry's timeline. A note given with a tick shares its time, so it reads as the reason.

```
## Notes

- 2026-12-10 12:37 — Pieter van Wyk — Ticked Docs Received
- 2026-12-10 12:37 — Pieter van Wyk — Note: Client emailed the logbook.
- 2026-03-05 10:42 — Thandi Mokoena — Note: Waiting for the new IRP5. (edited 2026-03-06 09:10 by Pieter van Wyk)
- 2026-03-07 11:00 — Thandi Mokoena — Note removed by Thandi Mokoena, 2026-03-07 11:05
```

- Status lines are locked: `fix-note` only finds notes.
- Old-format notes (`### date — user` with "Statuses at the time") stay where they are. The timeline starts below them, after a blank line. The tool won't change an old note; Phase 5's `migrate` can convert them.
- Multi-line notes are kept on one line, with ` / ` where the line breaks were, so a note can never look like a heading, a tick or a Version line.

## Merging a duplicate copy

```mermaid
sequenceDiagram
  actor Staff
  participant Claude
  participant Tool as crm
  Staff->>Claude: Make Sam inactive
  Claude->>Tool: plan profile
  Tool-->>Claude: Refused: the profile has a duplicate copy
  Claude->>Tool: plan merge, file: profile
  Tool-->>Claude: Office: Main office in one copy, Harbour office in the other. Which is right?
  Claude->>Staff: the question
  Staff->>Claude: Main office
  Claude->>Tool: plan merge, pick: {Office: Main office}
  Tool-->>Claude: read-back + Base
  Staff->>Claude: yes
  Claude->>Tool: apply
  Tool-->>Claude: Saved. Spare copy in merged/, log line added
  Claude->>Tool: plan profile (the original request)
```

Logs merge without questions: every line of both is kept. An entry merge asks only about ticks that differ, and keeps every timeline line of both copies.

## Sample run (scratch folder)

```
New client: Sam Naidoo
- Marital status: Married out of community of property      ← typed "married out"
- Income tax number: 9876543210
- Assigned tax practitioner: Anika Botha                      ← typed "Anika"
- Office: Harbour office                                      ← typed "harbour"
Pages: Income Tax, Provisional Tax, Admin Penalty, FICA, Tax Clearance.
→ Saved. Sam Naidoo is set up with Provisional Tax.

Sam Naidoo · Profile
- Office: Harbour office → Main office
- Income tax number: 9876543210 → 9876543211
→ Saved.  Pieter's log: "Office changed from Harbour office to Main office", "Income tax number changed"
```

The log never holds a sensitive value. The read-back shows it in full, so a typo can be caught.

## What the tool now refuses

| Asked | Answer |
|---|---|
| Income tax: No | Income tax is always Yes for every client. (Claude replies with Error 500) |
| Marital status: engaged | "engaged" is not an option, with the five options |
| Marital status: married | "married" could mean … Which one? |
| Office: Durban | Office: Main office or Harbour office |
| Name: a new spelling | A client's name can't be changed through chat. Contact your system provider. |
| A field that doesn't exist | It is not a profile field, with the list |
| A new client without Provisional tax or Sign-up | Ask for them: they have no default |
| A client that already exists | A client named … already exists |
| Any change while a copy exists | Merge it first |

## Rules updated

- `skills/notes.md`, `skills/update-profile.md`, `skills/new-client.md` now only run the tool. `skills/statuses.md` adds `"change": "entry"` and notes.
- `shared/tool.md` lists the five kinds of change and their fields.
- `shared/work-pages.md` describes the timeline; the note snapshot is gone, as the plan said.
- `shared/drive-layout.md` "Conflict copies" now runs `merge` through the tool.
- The folder `CONTEXT.md` text is read from `templates/drive-context/`, so it has one home. Phase 1's copy in the code is gone.
- Additional contact numbers and emails are kept on one line, separated by commas.

## Tests

57 tests in 6 files, all passing (13 new). The scan is clean. With the save check switched off, 5 tests fail.

| New tests cover |
|---|
| New client: full read-back, folder, profile, log line with the Google account, page folders, CONTEXT text |
| New client refusals: no Provisional tax or Sign-up, an existing client |
| Profile: one log line per field, sensitive values hidden, refusals, short forms, the save check, Provisional tax Yes adds the page |
| Notes: a note with a tick shares the time; a note that looks like a tick stays a note; correct; remove; status lines locked; old-format notes kept |
| Merges: log without questions, profile asks which value, entry asks about ticks and keeps every note |

## Found and fixed in the scratch run

1. "married out of community" was refused. A choice now accepts any start that fits exactly one option, and asks when it fits several.
2. On an old-format entry the first timeline line sat straight under the old note. It now starts after a blank line.

## Decisions taken, for Ross to confirm

1. **`plan`/`apply` take a `change` field** for every kind of change, instead of a new command per kind. Phase 1's tick requests now send `"change": "entry"`.
2. **A client's name can't be changed through chat.** Renaming moves the folder and every file name: it waits for a provider command, unless you want it now.
3. **Short forms count only when they fit one option.**
4. **The new-client read-back lists every field, blank ones too,** so staff see what wasn't given.
5. **Old-format notes are left as they are** until `migrate` (Phase 5).

## Not in this phase

Bulk changes and undo (3). Reports, the client card, `activity` (4). `check`, `migrate`, `import` (5). `look-up.md`, `client-card.md` and `reports.md` still read the files directly: they move in Phase 4.
