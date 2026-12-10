# New client

Add a client. The tool builds the client's folder, profile, log and page folders.

## Inputs
- Read: [../shared/tool.md](../shared/tool.md), [../shared/client-fields.md](../shared/client-fields.md) (the fields and their options).

## Steps
1. Run `find-client` with the name. "Found" or "Closest match" on the same person: say the client exists and stop.
2. Ask the fields one group at a time: personal and contact, bank details, classification. Offer the fixed options for client type, and the practitioner and office names the tool gives. Ask Provisional tax and Sign-up every time: they have no default. Don't ask Income tax or Status: the tool sets them.
3. Run `plan` with `"change": "new-client"`, `client`: the full name, and `fields`: every answer as the person gave it.
4. Exit 2: say what the output says, ask again for that field, and plan again.
5. Show the read-back word for word, without the `Base:` line. Wait for a clear yes, then `apply` with the same request and the `Base:`.

## Output
The tool's "Saved." line, in plain words.

## Human check
Step 5: the staff member confirms every field before anything is saved.
