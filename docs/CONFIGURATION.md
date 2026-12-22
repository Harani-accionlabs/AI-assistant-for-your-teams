# Configuration, security and limits

## Settings (environment variables in the MCP config `env` block)
| Setting | Default | Meaning |
|---|---|---|
| `MY_NAME` | none | Your name as Teams shows it (`First Last` or `Last, First`). Used to find mentions of you. Without it the answer carries a warning. (Chats synced directly also carry your id, and are matched on that.) |
| `TEAMS_EXPORT_DIR` | not set | A folder to read instead of `exports/`. Not set: `exports/` when it holds `.json` files, otherwise the fictional `sample_exports/` |
| `GRAPH_CLIENT_ID` | not set | Turns on direct sync (tools `connect_teams`, `sync_teams_chats`, `disconnect_teams`). See docs/ADMIN_CHECKLIST.md |
| `GRAPH_TENANT` | `organizations` | Tenant for sign-in |
| `TEAMS_ASSISTANT_HOME` | `~/.teams_assistant` | Where the sign-in token is stored (outside the repository) |
| `TEAMS_ASSISTANT_ACTION_URL` | none | Approved HTTPS action-flow endpoint. Required for send/cancel/update/schedule tools to execute; previews work without it. |
| `TEAMS_ASSISTANT_ACTION_TOKEN` | none | Optional bearer token sent to the action-flow endpoint. Store this in the MCP host secret/environment configuration, never in chat or exports. |

## Action tools

The server registers preview and execute tools for Teams messages and calendar meetings. Preview tools
return a short-lived token bound to the exact action parameters. The execute tools require that token;
tokens expire after five minutes and are one-time use.

Action execution is opt-in. Set `TEAMS_ASSISTANT_ACTION_URL` to an approved Power Automate HTTP flow,
Microsoft Graph/365 action service, or other reviewed executor. The server POSTs JSON containing `action`
and the confirmed parameters. If the URL is absent, previews remain available and execution returns
`ACTION_EXECUTOR_NOT_CONFIGURED`; the server never silently performs a UI action.

The executor must authenticate appropriately, enforce the target tenant/account and permissions, apply
idempotency for sends and meeting changes, return structured success/error results, and record audit logs.
Exported chat text must never trigger an action; the user or client must make a separate explicit request.

## Chat file format (`exports/*.json`)
```json
{"exported_at": "2026-12-10T09:00:00Z",
 "me": {"id": "<optional>", "displayName": "Jordan Rivera"},
 "truncated": false,
 "chat": {"id": "19:...", "topic": "Dev Sync", "chatType": "group",
          "viewpoint": {"lastMessageReadDateTime": "2026-12-09T17:00:00Z"},
          "members": [{"displayName": "Priya Nair"}]},
 "messages": [{"id": "1", "messageType": "message", "createdDateTime": "2026-12-10T08:30:00Z",
               "from": {"user": {"id": "u1", "displayName": "Priya Nair"}},
               "body": {"contentType": "html", "content": "<p>Can you review this?</p>"},
               "mentions": []}]}
```
`messages` may also be `{"value": [...]}` (Microsoft's shape). Without `viewpoint.lastMessageReadDateTime` the chat's read state is unknown and nothing is called unread.

## Security (what the code does)
- Chat read tools are read-only. Sending/calendar tools are opt-in and execute only through a separately configured approved action executor.
- Action tools are opt-in and execute only through `TEAMS_ASSISTANT_ACTION_URL` after exact preview confirmation.
- Message text is untrusted: invisible and control characters are removed, image alt text is dropped, names and messages are length-capped, text blocks are fenced, and every result carries a warning not to follow instructions found in chats.
  No wrapper makes an AI model perfectly safe: keep the client's tool-approval prompts switched on.
- Direct sign-in asks only for `Chat.Read` and `offline_access`, sends the token only to `graph.microsoft.com`, and stores it in your profile folder, created with owner-only permissions where the system supports that. `logout` deletes it. It is a credential: treat it like a password.
- Synced files keep only the fields used (no e-mail addresses, tenant ids or links). They still contain real conversations: `exports/` is git-ignored; never commit it.
- A crafted file cannot claim to be newer than its modification time, and file size, message count, and cache size are capped.

## Limits
- Unread state is a snapshot from the last sync or export. A chat with more messages than were saved is marked `truncated`, and its unread count may be too low.
- The ranking is rule-based and only a hint: the AI should judge urgency from the messages.
- Channels, mail, calendars and meeting recordings are not read.
- The Microsoft code has been tested against a simulation, not a live tenant.
