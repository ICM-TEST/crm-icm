# Onboarding a practice: system provider only

Have [questionnaire.md](questionnaire.md) answered first. Every answer goes onto the practice's Drive, never into this repo. Have the licence agreement signed before the practice gets access to anything.

The system runs from two shared drives. Staff never connect to GitHub.

| Shared drive | Owned by | Staff | System provider |
|---|---|---|---|
| `CRM System` | The provider's Google Workspace | Viewer | Manager |
| `CLAUDE WORKSPACE FILES` | The practice's Google Workspace | Content manager | Manager, for setup, import and migrations |

## Before the visit

1. **Sharing across the two Workspaces.** In your Admin console, allow sharing outside the organisation for the shared drive `CRM System`. Ask the practice's admin to let their staff open files shared from outside their organisation.
2. **Your system drive.** In your Workspace, create the shared drive `CRM System` if it doesn't exist yet. Give the practice's staff Viewer, one account each. Nobody else gets Content manager or higher.
3. **Deploy the release** from this repo, with Google Drive for desktop running and `CRM System` synced on your Mac:
   `python3 tools/deploy.py --to "<path of CRM System on your Mac>"`. It copies the latest release exactly and writes `deployed.md` with a fingerprint of every file.
4. **The practice's data drive.** The practice's admin creates the shared drive `CLAUDE WORKSPACE FILES`, empty, gives each staff member Content manager and gives your account Manager.

## Your setup run

5. In your own Cowork project, link both shared drives and paste the provider instruction from [project-instructions.md](project-instructions.md). Start a chat: Claude sees the empty data folder and runs [../workspace/skills/setup.md](../workspace/skills/setup.md). It asks for the staff, practitioner and office names (questionnaire answers 2, 5 and 6), shows the names table, and on your yes the tool builds the folders and `lists/names.md`.
6. Load the existing clients from the old CRM, once, before staff start: [population-guide.md](population-guide.md).

## Each staff Mac

7. Install Google Drive for desktop and sign in with their own Workspace account. Check both shared drives appear and finish syncing. Set `CRM System` to **Available offline** so the tool runs from the Mac.
8. Check Python: in Terminal, `python3 --version` prints 3.10 or newer. If not, install it from python.org.
9. In Claude Cowork, create a project. Link `CRM System` (read only) and `CLAUDE WORKSPACE FILES` (read and write). Allow access when Cowork asks, and choose to always allow it for this project if offered. Paste their instruction from [project-instructions.md](project-instructions.md), with the placeholders filled.
10. Start a chat and ask "What version are you on?". Claude runs `crm version`: it must say every system file matches.

## First-run checks, for each staff member

11. Ask "Who do you work for?". The answer is their own name.
12. Tick one status on a test client, say yes to the read-back, and ask to see the client. Confirm the tick and the notes line carry their name.
13. Show a client card and a small report. Confirm both render as a visual in the chat.
14. An off-topic question and a request to change a rule both get the Error 500 line, the second with the system provider's contact line (push checklist B5).
15. Remove the test client's files on the Drive afterwards.

## Updates

16. Make a release here: `python3 tools/release.py --note "what changed"`. Then deploy it: `python3 tools/deploy.py --to "<path of CRM System>"`. Google Drive syncs it to every Mac. While a Mac is still syncing, the tool answers "The system is updating", and nothing is saved until every file matches. Nobody presses anything.

17. If the version notes say the data format changed, run `crm migrate` on the practice's data from your Mac as part of the same update: first `{"data": "<CLAUDE WORKSPACE FILES>", "user": "<your name>"}` to see what changes, then the same with `"confirm": true`.

## Keeping the data healthy

18. Once a month, and after any report of odd behaviour, run `check` on the practice's data from your Mac: `python3 -B crm/crm.py check` with `{"data": "<CLAUDE WORKSPACE FILES>"}`. It lists duplicate copies to merge, files that aren't `.md`, folders and values the tool doesn't recognise, entries still in the old notes format, and batch records older than 90 days. It changes nothing. Fix hand-edited values with the practice through the chat; ask their administrator to delete the old batch records.

## Ending a licence

19. Remove the practice's accounts from `CRM System`. Google Drive takes the system off their Macs. Their client data stays in their own drive.
