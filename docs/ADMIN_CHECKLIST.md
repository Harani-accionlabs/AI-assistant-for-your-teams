# Getting real Teams chats: what to ask your administrator

Microsoft does not let a program read someone's chats just because that person asks. Several decisions are made by your
organisation, and no change to this code can replace them.

## Questions to take to the administrator
1. Can I register an app for this (or can you)? It should be **single-tenant** and a **public client**.
2. Please add the **delegated** Microsoft Graph permission **Chat.Read** (read-only, signed-in user only).
3. Do our user-consent settings let me approve it myself, or does an admin need to consent for me? (`Chat.Read` does not need admin consent by default, but each organisation sets its own consent rules.)
4. Do any Conditional Access policies block the **device-code** sign-in flow? Microsoft recommends blocking it in many organisations. If yes, is there an approved alternative?
5. Is it acceptable under our data policy to send the text of Teams chats to an AI model? Which model, and which chats are off-limits?

## App registration steps (Microsoft Entra admin center)
1. App registrations, New registration. Name it, choose "Accounts in this organizational directory only", and register.
2. Authentication: set **Allow public client flows** to **Yes** (needed for the device-code sign-in). No redirect URI is needed.
3. API permissions: Add a permission, Microsoft Graph, **Delegated permissions**, `Chat.Read`. Grant consent if your organisation requires it.
4. Copy the **Application (client) ID**. That is the value of `GRAPH_CLIENT_ID`.

## Test
Set `GRAPH_CLIENT_ID`, restart the server, then run `python leave_assistant/teams_graph.py login` and `sync`.
If Microsoft refuses, the error shows Microsoft's own wording: send that exact text to your administrator.

## What this does not cover
Channel messages need a different permission (`ChannelMessage.Read.All`) that always needs an administrator, and the assistant does not read channels.
This code has not been run against a real tenant. Test it once with an approved app before relying on it.
