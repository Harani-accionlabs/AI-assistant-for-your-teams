# Configuration, security and limits

## Settings (all optional except your name)
| Setting | Where | Default |
|---|---|---|
| `MY_NAME` | `env` in the MCP config | `Alex Morgan` (set it to your name as Teams shows it, used to detect mentions) |
| `TEAMS_EXPORT_DIR` | `env` | Not set: `exports/` when it holds `.json` files, otherwise `sample_exports/` |
| `OUTBOX_DIR` | `env` | `commands/` |
| `FLOW_WEBHOOK_URL` | `env` | Not set. Only for tenants that offer the Teams webhook trigger |

The exports folder is checked on every call, so new files are picked up without restarting the server.

## Security
- Read-only on chats; no passwords, keys or tokens anywhere in the code.
- Chat text is untrusted data. Calendar changes need an explicit `confirm=true`, enforced by the server, and identical requests are never written twice.
- Exports contain real conversations. They are git-ignored; never commit them, and delete them when you finish testing.
- Chat text you ask the agent to summarise goes to the AI model behind your client. Follow your organisation's data policy.

## Limits
- Unread status is a snapshot from the last export.
- The OneDrive route takes one to three minutes (sync plus the flow's check).
- The ranking is rule-based and can miss subtle urgency.
- The calendar `.json` request is only acted on when the calendar flow exists in your account.
