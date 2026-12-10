# templates/

Each template is the shape of a data file the `crm` tool writes, or of the HTML it returns. They are here so you know what a file holds. Never write a file from a template yourself: the tool makes every file, with the exact name given in [../shared/drive-layout.md](../shared/drive-layout.md).

| File | Becomes |
|---|---|
| [client-profile.md](client-profile.md) | `<Client Name> – Profile.md` |
| [client-log.md](client-log.md) | `<Client Name> – Log – <user name>.md` |
| [page-entry.md](page-entry.md) | The entry file of a year or period, for any page. Leave out the KPI section for pages without a KPI box |
| [client-card.md](client-card.md) | Not a file: the HTML card shown in the chat for a client, never saved to the Drive |
| [report-dashboard.md](report-dashboard.md) | Not a file: the HTML dashboard for a status report or client list |
| [client-history.md](client-history.md) | Not a file: the HTML report of one client's full history |
| [page-years.md](page-years.md) | Not a file: the HTML report of one page across all years |
| [names.md](names.md) | `lists/names.md`, made at setup. Claude never edits it |
| [drive-context/](drive-context/) | The `CONTEXT.md` of each Drive folder, one template per level (listed in [../shared/drive-layout.md](../shared/drive-layout.md)) |

The three reports are shown in the chat; only a markdown copy is ever saved, and only when asked ([../skills/reports.md](../skills/reports.md), "Saving").

## HTML templates

The card and the three reports. The `crm` tool fills them and returns finished HTML ([../shared/tool.md](../shared/tool.md), "Reports"), so every card and report looks the same and every count is exact. Never fill, copy or change one by hand. A change to the look is a system change, made by the system provider.
