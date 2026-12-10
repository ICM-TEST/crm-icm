# Phase 1 report: the tool can tick, safely (2026-12-10)

Phase 1 of the script-store build: the `crm` tool reads and writes entries, and checks every save. `deploy.py` puts a release into a practice's read-only `CRM System` shared drive. Nothing is committed yet: it waits for Ross's review. Every name below is a made-up sample.

## Where the build stands

```mermaid
flowchart LR
  P0["0 · Cowork probe<br/>PASS 2026-12-10"]:::done --> P1["1 · Formats, ticks,<br/>save check, deploy"]:::done --> P2["2 · Notes timeline,<br/>profile, new client"] --> P3["3 · Bulk + undo"] --> P4["4 · Reports, cards,<br/>activity"] --> P5["5 · check, migrate,<br/>import, setup"] --> P6["6 · Rules rewritten,<br/>live test, release"]
  classDef done fill:#0f7a4d,color:#fff,stroke:#0f7a4d
```

## What exists now

```mermaid
flowchart TB
  subgraph Repo["GitHub repo (provider)"]
    REL["tools/release.py<br/>scan · tests · tag · push"]
    DEP["tools/deploy.py<br/>new"]
    subgraph CRM["crm/ (the tool)"]
      MAIN["crm.py<br/>commands, request checks,<br/>deployment check"]
      RULES["rules.py<br/>pages, options, slots,<br/>name and period checks"]
      FILES["files.py<br/>read entries, names, profiles,<br/>duplicates, save"]
      TICKS["ticks.py<br/>read-back, edit lines,<br/>timeline lines"]
      PROBE["probe.py<br/>Phase 0 probe"]
    end
  end
  subgraph SYS["Shared drive: CRM System (staff: Viewer)"]
    WS["workspace/ (rules)"]
    TOOL["crm/ (tool)"]
    MAN["deployed.md<br/>version + sha256 per file"]
  end
  subgraph DATA["Shared drive: CLAUDE WORKSPACE FILES (staff: Content manager)"]
    ENTRY["clients/…/Income Tax/2026/<br/>entry .md"]
  end
  REL -->|tag vX.Y.Z| DEP -->|exact copy of the tag| SYS
  TOOL -->|plan / apply| ENTRY
  MAN -.->|checked on every run| TOOL
```

## How a tick runs

```mermaid
sequenceDiagram
  actor Staff
  participant Claude
  participant Tool as crm.py
  participant Entry as entry .md (Drive)
  Staff->>Claude: Mark Johan as submitted for 2026
  Claude->>Tool: find-client {"name": "Johan"}
  Tool-->>Claude: Found: Johan Pretorius
  Claude->>Tool: plan {client, page, period, tick}
  Tool->>Entry: read
  Tool-->>Claude: read-back + Base: <sha256 of the file>
  Claude->>Staff: read-back, word for word
  Staff->>Claude: yes
  Claude->>Tool: apply {same request, base}
  Tool->>Entry: read again
  alt file unchanged (same sha256)
    Tool->>Entry: save in one step: tick line, timeline line, Version line
    Tool-->>Claude: Saved. … now has …
  else changed since the read-back (even one character)
    Tool-->>Claude: Not saved. Last saved <time> by <name>. New read-back + new Base
  end
```

## Commands built

| Command | Does | Writes? |
|---|---|---|
| `find-client` | Matches a typed name: exact, closest, several, or none | No |
| `show` | A client summary (status, practitioner, office, latest entry per page), or one entry with its stamps and latest notes | No |
| `plan` | Checks the request and returns the read-back and the file's fingerprint (`Base`) | No |
| `apply` | Re-reads the file; saves only if the fingerprint still matches | Yes |
| `probe` | The Phase 0 check | A test file, removed again |

`plan` and `apply` take `tick`, `untick` and `complete` together, for one client, page and year or period.

## What the tool now enforces

- **Fixed options.** Statuses and KPIs come from the page's list only. A slot option takes a full name, a first name, or "for me" (`Prep In Progress Pieter` is stored as `Prep In Progress – Staff 2 (Pieter van Wyk)`). An unknown status gets `"<it>" is not an option.` with the page's real options, named, never as slots.
- **The save check.** It compares the whole file's sha256, so one changed character counts, as does a file someone else created after the read-back. When it refuses, it says who last saved the file and when, from the Version line, and gives a fresh read-back.
- **Atomic saves.** The tool writes a temporary file, then renames it over the entry. No half-written entries.
- **Duplicate copies block changes.** `… (1).md`, or a name with "conflict" in it, stops `plan` and `apply` until merged. The merge itself is Phase 2.
- **Timeline.** Every tick, untick and complete adds a line to the entry's Notes, in the same save. An untick records who originally set it: `Unticked Docs Received (set by Pieter van Wyk, 2026-11-18 09:12)`.
- **Create on first use.** The year folder, its `CONTEXT.md` and the entry are created on the first tick. A Provisional Tax page is refused when the client's provisional tax is No.
- **Safe input.** Requests are JSON on standard input. Unknown fields are refused. Clients must match an existing folder name exactly. Names are checked: no `/`, `\` or `..`. Every path must resolve inside the data folder.
- **Deployment check.** Before any command, the tool checks every file in `CRM System` against `deployed.md`. A half-synced update, a hand edit or a missing manifest stops it: "The system is updating. Try again in a minute." In the repo, which has `.git`, the check is skipped.

## Sample run (scratch folder)

```
$ crm plan   {"client": "Johan Pretorius", "page": "Income Tax", "period": "2026", "tick": ["Docs Received", "Prep In Progress for me"], …}
Johan Pretorius · Income Tax 2026
Nothing is ticked yet. This change will start the entry.
I'll tick: Docs Received, Prep In Progress – Thandi Mokoena.
Go ahead?

Base: new

$ crm apply  {…same…, "base": "new"}
Saved. Johan Pretorius – Income Tax 2026 now has Docs Received and Prep In Progress – Thandi Mokoena.
```

The entry it wrote:

```
# Johan Pretorius – Income Tax 2026
Version: 2026-12-10 11:43:49 — Thandi Mokoena
…
## Status box

- Docs Received — set by Thandi Mokoena, 2026-12-10 11:43
- Prep In Progress – Staff 1 (Thandi Mokoena) — set by Thandi Mokoena, 2026-12-10 11:43
…
## Notes

- 2026-12-10 11:43 — Thandi Mokoena — Ticked Docs Received
- 2026-12-10 11:43 — Thandi Mokoena — Ticked Prep In Progress – Staff 1 (Thandi Mokoena)
```

## Tests

38 tests across 5 files, all passing. The personal-data scan is clean. No comments in code, and no cache files left behind.

| File | Tests | Covers |
|---|---|---|
| `test_crm_ticks.py` | 16 | find-client, show, read-back, tick, untick, slots and names, KPI, complete, first-use creation, provisional No, the save check (changed, one-character edit, created by someone else), duplicates, nothing to change, bad input |
| `test_deploy.py` | 5 | exact copy with fingerprints, the deployed tool runs, tamper and half-sync stop it, redeploy repairs and removes stale files, a new release replaces the old, wrong target refused |
| `test_crm_probe.py` | 6 | the Phase 0 probe |
| `test_release.py`, `test_structure.py` | 11 | unchanged |

Mutation check: with the save check switched off, 3 tests fail. The save-check tests catch a broken save check.

## Decisions taken in this phase, for Ross to confirm

1. **The deployment check uses fingerprints, not a version number in the code.** `deployed.md` lists the sha256 of every rules and tool file, and the tool checks them all on each run, which takes milliseconds. This catches a half-synced update and a hand edit too. `release.py` didn't need to change.
2. **`Base` is a fingerprint of the whole file**, passed from `plan` to `apply`. The tool keeps no plan files, so nothing extra lands on the Drive.
3. **Client names: letters only** (with spaces, hyphens, apostrophes, full stops and &). No digits or brackets. If the practice has company clients such as "ABC Trading (Pty) Ltd", this needs widening.
4. **The tool writes year and page `CONTEXT.md` files itself.** The same text still sits in `workspace/templates/drive-context/` for Claude. Phase 6 removes the copy from the rules.
5. **Old-format notes stay as they are.** Timeline lines are added after them. Phase 2 settles the note format.
6. **The uncommitted v0.1.7 work is now only the Version line and the save check.** One-file-per-note is undone. The full earlier diff is kept outside the repo.

## Not in this phase

Notes and their corrections, profile changes, new clients, logs, merging duplicates (Phase 2). Bulk changes and undo (3). Reports, cards, the activity view (4). `check`, `migrate`, `import`, `setup` (5). The skills and `CLAUDE.md` still describe Claude editing files: they are rewritten around the commands in Phase 6, so this phase changes nothing for staff.

## Addendum: rebuilt for the two shared drives (2026-12-10)

Ross settled that the system lives in his own read-only shared drive and the client data in the practice's. The repo is now his private source only.

```mermaid
flowchart LR
  subgraph Ross["Provider"]
    GH["Private repo<br/>source, tests, tags"] -->|deploy.py| SYS["CRM System<br/>rules + tool + deployed.md"]
  end
  subgraph Practice["Practice"]
    MAC["Staff Mac<br/>Cowork + Drive for desktop"]
    DATA["CLAUDE WORKSPACE FILES<br/>client data"]
  end
  SYS -->|Viewer, synced| MAC
  MAC -->|crm tool saves| DATA
```

**Changed:**
- **The tool:** `crm setup` builds the data folder and `names.md`, with a read-back first and `"confirm": true` to write. It runs only on an empty folder, and only once. `crm version` reports the version and whether every file matches its fingerprint.
- **The rules:** `CLAUDE.md` names both folders. The new `shared/tool.md` says how to run the tool and what each exit code means. `skills/statuses.md` and `skills/setup.md` now only run the tool. Mentions of the repo and Sync are gone.
- **Setup docs:** `setup/onboarding.md` (both drives, deploy, staff Macs, updates, ending a licence), `setup/project-instructions.md` (a staff instruction and a provider instruction) and `README.md`.

**Checked:** 44 tests pass, and the scan is clean. A clean copy deployed and ran end to end: version, setup, a tick, a half-synced file refused with exit 3, then a redeploy that repaired it.

**Still Claude-edited until Phase 2:** profile changes, new clients, notes and logs.
