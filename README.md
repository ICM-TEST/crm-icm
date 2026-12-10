# crm-icm

A client CRM for a South African tax practice, run entirely through Claude. This repo is the **system provider's private source**: the rules, the `crm` tool, the setup guides and the release tools. It holds **no client data** and names no practice or person. Practices never connect to it.

Each practice runs the system from two Google shared drives, synced to each staff Mac by Google Drive for desktop and linked to Claude Cowork as local folders. No Google connectors are used.

| Shared drive | Owned by | Holds |
|---|---|---|
| `CRM System` | The system provider | A deployed release: `workspace/` (the rules), `crm/` (the tool), `deployed.md` (a fingerprint of every file). Read only for staff |
| `CLAUDE WORKSPACE FILES` | The practice | All client data. Every save goes through the tool |

## What's in here

| Folder | Holds |
|---|---|
| `workspace/` | The rules Claude reads. Markdown only. Starts at `workspace/CLAUDE.md` |
| `crm/` | The tool Claude runs for every read and write it covers: `python3 -B crm/crm.py <command>`, the request as JSON on standard input |
| `setup/` | How to set up a practice: questionnaire, onboarding, the Project instructions, loading clients from the old CRM |
| `tools/` | `release.py` (scan, tests, version, tag, push), `deploy.py` (copy a release into a `CRM System` drive), `scan.py`, and the tests |

## The fingerprint check

`deploy.py` copies a tagged release into `CRM System` and writes `deployed.md`: the version, and a sha256 of every file. Before every command except `probe`, the tool checks every file against it. If one is missing or different (an update still syncing, or a hand edit), it refuses with "The system is updating. Try again in a minute." and saves nothing. A copy with no `deployed.md` runs only inside this repo.

## Setting up a new practice

1. Answer [setup/questionnaire.md](setup/questionnaire.md) with the practice, and have the licence agreement signed.
2. Follow [setup/onboarding.md](setup/onboarding.md).
3. Load their existing clients once: [setup/population-guide.md](setup/population-guide.md).

## Changing the live system

Make the change here, release it with `python3 tools/release.py --note "what changed"`, then deploy it with `python3 tools/deploy.py --to "<path of CRM System>"`. Google Drive syncs it to every Mac. Staff change their records by chat; any change to the system is answered with Error 500 and the system provider's contact line.
