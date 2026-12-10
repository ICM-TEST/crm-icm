# Phase 6 report: rules tidied, live test kit, release dry run (2026-12-10)

Phase 6 brings the rules in line with the tool and gets the release ready. Committed on `phase-6-release`. The live test and the release itself are Ross's: nothing has been released or pushed.

## Where the build stands

```mermaid
flowchart LR
  P1["1 · Ticks, save check,<br/>deploy, setup"]:::done --> P2["2 · Notes, profile,<br/>new client, merge"]:::done --> P3["3 · Bulk + undo"]:::done --> P4["4 · Card, reports,<br/>activity"]:::done --> P5["5 · check, migrate,<br/>import"]:::done --> P6["6 · Rules tidied,<br/>test kit, dry run"]:::done --> L["Live test<br/>round 3"]:::ross --> R["Release 0.2.0<br/>and deploy"]:::ross
  classDef done fill:#0f7a4d,color:#fff,stroke:#0f7a4d
  classDef ross fill:#a1462b,color:#fff,stroke:#a1462b
```

## What every command does now

```mermaid
flowchart TB
  subgraph Staff chat
    F[find-client] --- S[show] --- C[card] --- R[report] --- A[activity]
    P[plan] --> AP[apply]
  end
  subgraph Changes through plan and apply
    E[entry] --- FN[fix-note] --- PR[profile] --- NC[new-client] --- M[merge] --- B[bulk] --- U[undo]
  end
  subgraph Provider only
    SE[setup] --- CH[check] --- MI[migrate] --- IM[import] --- V[version]
  end
  P -.-> E
```

## Rules tidied

| File | Now says |
|---|---|
| `CLAUDE.md` rules 4–11 | Client data changes only through the tool; never create, edit, move, delete, search or open client files yourself. The tool stamps and checks every save. Still 71 lines |
| `shared/drive-layout.md` | The save check is described once, as the tool runs it (`Base:` then `apply`) |
| `shared/work-pages.md` | Slots, "for me" and stamps are worked out by the tool |
| `shared/client-fields.md` | The tool writes the log; `activity` shows it |
| `templates/CONTEXT.md` | Templates are the shape of what the tool writes. Never write a file from one by hand |

## Live test kit, round 3

`output/live-test/test-kit.md` (outside the repo, made-up data). It covers:
- set-up by deploy, `setup` and `import` from a made-up CSV;
- 19 single-Mac steps: version, card, ticks with a note, bulk and undo, both report filters, activity, saving a report, two Error 500s;
- the two-Mac test: a stale read-back refused, a conflict copy merged, and "the system is updating" during a deploy.

The kit's set-up steps were run here on scratch data. They work, and running them caught one mistake in the kit: the data folder must be named exactly `CLAUDE WORKSPACE FILES`.

## Checks

| Check | Result |
|---|---|
| Tests | 78 in 10 files, all passing |
| Scan | Clean |
| `release.py --dry-run --bump minor` | "10 test file(s) pass; would release 0.2.0" |
| Deploy of HEAD to a scratch `CRM System` | 57 files, all fingerprints match; `card` and `activity` run from the deployed copy |

## Note on deploying

`deploy.py` deploys the latest tag by default. The latest tag is v0.1.6, from before the tool existed, so a deploy today would fail with "pathspec 'crm' did not match". After release 0.2.0 is tagged, a plain deploy works.

## For Ross

1. Push the three new branches and fast-forward `main` (commands in the chat).
2. Run live test round 3.
3. If it is clean, release 0.2.0 and deploy.
4. Confirm the open decisions in the phase 2–5 reports.
