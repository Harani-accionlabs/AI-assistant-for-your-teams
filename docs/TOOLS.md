# Tool reference

All results are JSON with `data_source` ("SAMPLE DATA ..." or "live exports from ...") and `server_ms`. Results carry a `safety_note` (chat text is untrusted) and, where relevant, `warnings`.

| Tool | Arguments | Returns |
|---|---|---|
| `list_teams_chats` | none | Chats with message count, unread count, truncation flag, last message and export time |
| `triage_unread` | none | Chats with unread messages and the signals found (mentions of you, questions, requests, urgent words, dates). The ranking is a hint |
| `get_all_unread` | `max_chars=12000`, `per_chat=40` | All unread messages of all chats in one call, most urgent first. The newest messages are kept; `omitted_older` says how many were left out |
| `get_chat_messages` | `chat`, `scope=unread\|read\|all`, `limit=50`, `offset=0` | One chat's messages, paged |
| `prepare_chat_summary` | `chat`, `scope=all`, `chunk=1`, `chunk_chars=20000` | Chunk N of M of one chat, participants, date range, detected items |
| `import_pasted_chat` | `name`, `text` | Saves a chat copied from Teams; pasted chats have no read state |

Only when `GRAPH_CLIENT_ID` is set: `connect_teams` (shows a sign-in code for the user), `sync_teams_chats(max_chats=20)` (saves chats and read state into `exports/`), `disconnect_teams` (deletes the stored sign-in).
Prompts: `daily_brief`, `summarize_chat`.

**Signals.** A message counts as mentioning you when Microsoft's mention list names you, or your first name appears. URLs are ignored when looking for questions and dates. Score = unread (max 5) + 5 per mention + 2 per question + 2 per request + 4 per urgent word + 1 per date, each part capped.
Priority is **high** for an urgent message that mentions you or asks something of you (or a score of 15+), **medium** for any mention, request or urgent word (or a score of 7+), otherwise **low**.
