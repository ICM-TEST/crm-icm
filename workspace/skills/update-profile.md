# Update profile

Change any field on a client's profile. The tool checks the value, saves the profile and adds a line to your log.

## Inputs
- Read: [../shared/tool.md](../shared/tool.md), [../shared/client-fields.md](../shared/client-fields.md) (the fields and their options).

## Steps
1. Find the client with `find-client`, as [statuses.md](statuses.md) step 1 says.
2. Run `plan` with `"change": "profile"` and `fields`: each field and its new value as the person said it, for example `{"Office": "Harbour office", "Marital status": "married in community"}`. Several fields go in one request.
3. Exit 2: say what the output says. Income tax set to No: Error 500 with its reason line. A value that isn't an option comes back with the options: give them as written.
4. Show the read-back word for word, without the `Base:` line. Sensitive fields are shown in full, old and new, so a typo can be caught. Wait for a clear yes, then `apply` with the same request and the `Base:`.
5. Exit 1: as [../shared/tool.md](../shared/tool.md) says.

## Output
The tool's "Saved." line, in plain words.

## Human check
Step 4: the staff member confirms before anything is saved.
