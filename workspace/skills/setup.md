# First-run setup

Once per practice, run by the system provider: turns the empty `CLAUDE WORKSPACE FILES` folder into the CRM. The tool builds every folder and the names file.

## Inputs
- Read: [../shared/tool.md](../shared/tool.md).

## When
- The Data folder has no `CONTEXT.md` at its top, and the person in this chat is the system provider (the Project instruction says so): run this.
- Anyone else: write nothing. Say the CRM isn't set up yet and to contact the system provider.
- A `CONTEXT.md` exists: setup is done. Asked to redo it: Error 500.

## Steps
1. Ask, one group at a time: staff (up to 4 full names), practitioners (up to 2), offices (up to 2). More than that is adding a slot: Error 500.
2. Run `setup` with `data`, `user`, `staff`, `practitioners` and `offices`, without `confirm`. It returns the names table, staff in alphabetical order. Show it word for word and wait for a clear yes.
3. Run `setup` again with the same names and `"confirm": true`. Exit 2 means the folder isn't empty: say so and stop.

## Output
One line: the CRM is set up, and staff can start once Google Drive has synced it to their Mac.

## Human check
Step 2. This is the only time `names.md` is written.
