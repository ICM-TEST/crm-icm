# Client card

Show one client as the standard card when someone asks to "show me" or open a client, or see their profile. The card shows the **latest year** on each page. "The full report" or "the history" of a client is [reports.md](reports.md), type `history`.

## Inputs
- Read: [../shared/tool.md](../shared/tool.md).

## Steps
1. Run `find-client`, as [statuses.md](statuses.md) step 1 says.
2. Run `card` with the exact client name.
3. Show the output as an HTML artifact titled `<Client Name>`, exactly as the tool gave it, shown open. Nothing else in the reply but one short line, for example "Here's <Client Name>'s card."

## After the card
A change asked for from the card goes to its own skill ([update-profile.md](update-profile.md), [statuses.md](statuses.md), [notes.md](notes.md)), with its own read-back. Show a fresh card only if asked.

## Human check
None: nothing is written.
