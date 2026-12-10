# Notes

Add, correct or remove a note on a page entry. Not for the profile's own Notes section (that is a profile field: [update-profile.md](update-profile.md)). The tool does every check and the save.

## Inputs
- Read: [../shared/tool.md](../shared/tool.md), [../shared/work-pages.md](../shared/work-pages.md) ("Notes").

## Steps
1. Find the client with `find-client`, as [statuses.md](statuses.md) step 1 says.
2. **Add:** run `plan` with `"change": "entry"`, the page, year or period, and `note`: the note exactly as the person gave it. If they also tick or untick something, put it in the same request, so the note sits beside the change.
3. **Correct or remove:** run `show` for the entry to see its notes. Run `plan` with `"change": "fix-note"`, `at`: the note's date and time as shown, and either `text` (the corrected note) or `"remove": true`. Several notes at that time: add `starts` with the note's first words.
4. Show the read-back word for word, without the `Base:` line. Wait for a clear yes, then `apply` with the same request and the `Base:`.
5. Exit 1 or 2: as [../shared/tool.md](../shared/tool.md) says.

## Output
The tool's "Saved." line, in plain words.

## Human check
Step 4: the staff member confirms before anything is saved.
