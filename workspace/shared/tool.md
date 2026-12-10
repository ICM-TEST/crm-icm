# The crm tool

The tool that reads and writes the CRM. It sits in the `CRM System` folder next to these rules, at `crm/crm.py`. Skills say which command to run. Where a skill uses a command, the tool does the reading, the checks and the saving: never edit those files yourself.

## How to run it

Every command is one Bash call, with the request as JSON between the two `END` lines:

```
python3 -B "<CRM System folder>/crm/crm.py" <command> <<'END'
{"data": "<CLAUDE WORKSPACE FILES folder>", "user": "<user name>", ...}
END
```

- `<CRM System folder>` and `<CLAUDE WORKSPACE FILES folder>` are the full paths of the two linked folders. `<user name>` is the name in the Project instruction.
- Put what the person typed into the JSON as it is. Never put it on the command line itself, and never change the `<<'END'` line.
- Run only this tool, only these commands. Never write, change or install a script.

## Commands

| Command | Does | Fields |
|---|---|---|
| `find-client` | Matches a typed name to a client | `data`, `name` |
| `show` | A client's summary, or one entry with its timeline | `data`, `client`, optional `page`, `period` |
| `card` | The client card, as finished HTML: [../skills/client-card.md](../skills/client-card.md) | `data`, `user`, `client` |
| `report` | A report, as finished HTML: [../skills/reports.md](../skills/reports.md) | `data`, `user`, `type`, and that type's fields |
| `activity` | Everything that happened on one client, newest first: ticks, notes and profile changes | `data`, `client` |
| `plan` | Checks a change and returns the read-back and a `Base:` line. Saves nothing | `data`, `user`, `change`, and the fields of that change |
| `apply` | Saves the change in `plan`, only if nothing changed since the read-back | the same fields as `plan`, plus `base` |
| `version` | This system's version, and whether every file matches | none: send `{}` |
| `setup` | First run only: [../skills/setup.md](../skills/setup.md) | `data`, `user`, `staff`, `practitioners`, `offices`, `confirm` |

Provider only, run from the provider's Mac, never in a staff chat: `check` (finds what doesn't match the format), `migrate` (moves data to a new format), `import` (loads clients from the old CRM). A staff member asking for one gets Error 500.

## Changes

`change` says which. `client` is always the exact name from `find-client`.

| `change` | For | Fields |
|---|---|---|
| `entry` | Ticks, unticks, Set As Complete and a new note, on one entry | `client`, `page`, `period`, any of `tick`, `untick`, `complete`, `note` |
| `fix-note` | Correcting or removing a note | `client`, `page`, `period`, `at`, then `text` or `"remove": true`, optional `starts` |
| `profile` | Changing profile fields | `client`, `fields` |
| `new-client` | Adding a client | `client`, `fields` |
| `merge` | Merging a duplicate copy | `client`, `file` (`log`, `profile` or `entry`, with `page` and `period`), optional `pick` |
| `bulk` | The same ticks for many clients: [../skills/bulk.md](../skills/bulk.md) | `page`, `period`, any of `tick`, `untick`, `complete`, and `clients` or `where`, optional `ticked`, `not_ticked` |
| `undo` | Undoing a bulk change | optional `batch` |

- `tick` and `untick` are lists of statuses as the person said them, for example `["Docs Received", "Prep In Progress for me"]`. `complete` is `true` to Set As Complete, `false` to untick it.
- `period` is a year such as `2026`, or `1st Provisional 2027` on Provisional Tax.
- `fields` maps each field to its value as said, for example `{"Office": "Harbour office"}`. `pick` does the same for the answers to a merge's questions.
- A read-back that ends in questions has no `Base:` line: ask them, then plan again with the answers.

## Reports

`report` and `card` return a whole HTML page. Show it as an HTML artifact exactly as it came: never change, shorten or add to it. After `"save": true`, the first line is `Saved as <file>`, and the HTML follows a blank line.

| `type` | Fields |
|---|---|
| `status` | `page`, `period`, then `status` (a list) or `complete`; optional `without`, `where`, `set_by`, `note_has`, `save` |
| `history` | `client`; optional `pages` (a list), `open_only`, `save` |
| `page` | `page`; optional `where`, `save` |
| `clients` | optional `where`, `save` |

`where` maps profile fields to values as said, the same as `fields` in a profile change.

## What comes back

| Exit code | Means | What you do |
|---|---|---|
| 0 | Done | Use the output. After `plan`, show the read-back word for word, but never the `Base:` line |
| 1 | The file changed after the read-back. Nothing was saved | Say who changed it and when, from the output, show the new read-back, and wait for a new yes. Then `apply` with the new `Base:` |
| 2 | Refused: the output says why (not an option, a duplicate copy to merge first, bad input) | Say it in plain words. Nothing was saved |
| 3 | The system is updating, or a system file doesn't match | Say "The system is updating. Try again in a minute." and stop. If it keeps happening, contact the system provider |

Any other failure: say it didn't work, show nothing technical, and stop.
