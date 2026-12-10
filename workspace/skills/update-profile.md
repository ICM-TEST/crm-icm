# Update profile

## Inputs
- Read: [../shared/client-fields.md](../shared/client-fields.md), [../shared/error-500.md](../shared/error-500.md), [../shared/work-pages.md](../shared/work-pages.md) ("Slots and names"), [../shared/drive-layout.md](../shared/drive-layout.md) ("Conflict copies"), [../templates/client-log.md](../templates/client-log.md), [../templates/drive-context/page.md](../templates/drive-context/page.md).
- Data: `<Client Name> – Profile.md` and your log file in `clients/<Client Name>/`; `lists/names.md` for practitioner and office names.

## Steps
1. Find the client. If several match, ask which. If the client's folder holds a conflict copy, merge it first: [../shared/drive-layout.md](../shared/drive-layout.md) ("Conflict copies").
2. Check the request against [client-fields.md](../shared/client-fields.md). Income tax set to No: Error 500 with its reason line. Any value that isn't an option: answer as [error-500.md](../shared/error-500.md) "A value that isn't an option" says. Store practitioner and office as [work-pages.md](../shared/work-pages.md) says.
3. Read back: field, old value, new value. Sensitive fields too are shown in full, old and new, so a typo can be caught. (The log line still hides them.) Wait for a clear yes.
4. Run the save check on the profile ([../shared/drive-layout.md](../shared/drive-layout.md), "Versions and the save check"). Then write the change and set its Version line.
5. Append one line to your own log file, `<Client Name> – Log – <user name>.md` (from the log template if it's new): date and time, user name, Google account, description, worded as [client-fields.md](../shared/client-fields.md) says ("The client log"). Never edit or delete an earlier line. Set the log's Version line.
6. Provisional tax No to Yes: if `Provisional Tax/` doesn't exist, create it with its `CONTEXT.md` from the page template. Yes to No: change only the field; keep the folder and its history.
7. Several fields in one request: one read-back, one log line per field.

## Output
One plain line saying what changed.

## Human check
Step 3: the staff member confirms the change before the profile or log is written.
