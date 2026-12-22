# Teams Assistant (MCP server)

An MCP server that lets an AI agent (for example Copilot in VS Code) summarise your Microsoft Teams chats, show what is unread,
and pick out mentions and follow-ups. The agent then writes the summaries, replies and meeting recaps from what the server returns.
It uses only the Python standard library: nothing to `pip install`.

## What this version does, and what it does not
**Chat read tools are read-only.** The server lists, reads, ranks and summarises chats. Replies and meeting recaps can be drafted by
the AI agent. **Action tools are opt-in:** preview tools and execute tools are registered, but execution requires a separately
configured approved action executor. With no executor, confirmed execute calls return `ACTION_EXECUTOR_NOT_CONFIGURED`.

Sending messages or scheduling meetings needs write permissions or flow connections in Microsoft 365 that require
administrator/tenant approval. The administrator confirms the exact permissions. See [Option 2](#option-2-action-tools-opt-in-executor-and-administrator-access) below.

Your AI client may also have its own abilities (other connectors, or "computer use" that reads and clicks through the Teams and Outlook windows).
Those belong to the client, not to this server. They depend on your environment, and they are not covered by this project's tests or safeguards.

## Read this first: where do the chats come from?
**This server reads chat files. It cannot read Teams by itself.** Teams has no local interface a program can use, so chats must reach
the server in one of three ways:

| Route | What you need | Setup |
|---|---|---|
| **A. Paste a chat** | Python only | Copy a conversation from Teams and paste it into Copilot Chat (5 minutes) |
| **B. Chat files** | `.json` files in the `exports/` folder | Produced by the optional Power Automate export flow (uses the `TeamsExports` folder, below) or by you |
| **C. Direct sync from Teams** | An app registration with `Chat.Read`, approved by your organisation | Usually needs an administrator: [docs/ADMIN_CHECKLIST.md](docs/ADMIN_CHECKLIST.md) |

Until you use one of these, every answer says **NO CHAT DATA YET** and explains how to add chats. Only B and C carry read state,
which is what makes "unread" and the daily brief work. Pasted chats can be summarised but are never "unread".
The Microsoft sign-in code (C) is tested against a simulation only, not a real tenant.

## The folders, and why each one exists
| Folder | Where it lives | Why it is used | Do you need it? |
|---|---|---|---|
| `exports/` | In this project | The server reads chat `.json` files from here. New files are picked up without a restart | **Always** (ships with the download) |
| `pasted/` | In this project, created automatically | Chats you paste in are saved here | Automatic |
| `TeamsExports` | **OneDrive** (you create it) | The optional Power Automate flow saves each chat there as a `.json` file, because a flow cannot write straight into your project folder. You then download or sync those files into `exports/` | Only for route B with Power Automate |
| `MCPCommands` | **OneDrive** (you create it) | Reserved for Option 2. A flow watches this folder, and a future action tool would drop a small request file here (for example "create this calendar event") for the flow to carry out under your own sign-in | **Not used by this version.** Create it only if you later build the action flow |

### Creating `TeamsExports` and `MCPCommands`
1. Open OneDrive (office.com, then OneDrive, or the OneDrive app).
2. In the top folder choose **New, Folder**, name it exactly `TeamsExports`, and create it. Repeat for `MCPCommands`.
   Spell and capitalise them exactly: the flows refer to `/TeamsExports` and `/MCPCommands`.
3. Optional: if you sync them to a PC, right-click the folder and choose **Always keep on this device**, so the files are really there when the server reads them.
4. Build the flow that uses them: the export flow is in [flows/README.md](flows/README.md).

Cloud-synced folders upload everything inside them to that account. Never sync these folders on someone else's laptop: download the files in a private browser window instead, and delete them afterwards.

## First ten minutes (Windows)
**1. Install Python 3.10 or newer** from python.org. Tick **Add python.exe to PATH**, then close and reopen VS Code and PowerShell.
Check: `python --version`. If you see *"Python was not found; run without arguments to install from the Microsoft Store"*,
that is a Store shortcut, not Python: install from python.org, or switch the shortcut off in Settings, Apps, Advanced app settings, App execution aliases.

**2. Get the files.** `git clone` this repository, or Download ZIP and extract it **outside OneDrive**.
Open PowerShell in the project folder (the one that contains `leave_assistant`) and run the self-check. It must end with `OK`:
```
python -m unittest discover -s tests
```

**3. Find your Python's full path.** Run `where.exe python` or `py -0p`. A typical answer:
`C:\Users\YOU\AppData\Local\Programs\Python\Python312\python.exe`

**4. Create `.mcp.json`** in the project folder (the name starts with a dot). It is not in the download, on purpose: it holds your paths.
Copy `examples/mcp.windows.json` and replace the three values. **JSON needs doubled backslashes:**
```json
{
  "mcpServers": {
    "teams-assistant": {
      "type": "stdio",
      "command": "C:\\Users\\YOU\\AppData\\Local\\Programs\\Python\\Python312\\python.exe",
      "args": ["C:\\Users\\YOU\\AI-assistant-for-your-teams\\leave_assistant\\teams_server_lite.py"],
      "env": { "MY_NAME": "Your Name As Shown In Teams" },
      "tools": ["*"]
    }
  }
}
```
If plain `python` works on your PC (step 1), `"command": "python"` is enough. On macOS or Linux use `examples/mcp.macos-linux.json` (`python3`).

**5. Start it.** Open the project folder in VS Code. In the MCP servers list start **teams-assistant** and trust it. Its log should say `teams-assistant starting`.
In Copilot Chat choose **Agent** mode. **Ask for the server's tools by name:** saying "connect to Teams" makes Copilot hunt for other connectors instead.

**6. Try it with a pasted chat.** Ask Copilot:
```
Use import_pasted_chat to save this chat as "Release chat", then use prepare_chat_summary on it.

Priya Nair 9:15 AM
Can you review the release notes before Friday?
Marcus Lee 9:20 AM
Yes, I will do it today.
Priya Nair 9:25 AM
Thanks. Is the staging build still blocked?
```
You should get a short summary, and `list_teams_chats` should now show the chat. That proves the whole path works.

## Using your real chats
- **B. Files:** put `.json` chat files directly in `exports/` (no subfolders). Ask `Call list_teams_chats`: unread counts appear.
  Set `MY_NAME` so mentions of you are found. Format: [docs/CONFIGURATION.md](docs/CONFIGURATION.md).
- **C. Direct sync:** after the approvals in [docs/ADMIN_CHECKLIST.md](docs/ADMIN_CHECKLIST.md), add `"GRAPH_CLIENT_ID": "<the Application (client) ID>"` to `env`
  (it must be a real ID: anything else is ignored), restart the server, ask `Call connect_teams`, enter the code at the address shown, then ask `Call sync_teams_chats`.
  Terminal alternative: `python leave_assistant\teams_graph.py login`, then `sync`. To finish: `python leave_assistant\teams_graph.py logout`.

## What you can ask it (Option 1)
- "Give me my daily Teams brief." (unread chats with mentions, questions, requests and dates)
- "Use get_all_unread to summarise my unread messages."
- "Which messages mention me, and what do I need to follow up on?"
- "Summarise the whole <chat name> chat."
- "Draft a reply to <person> about <topic>. Do not send it." (the agent writes the draft; you send it)
- "Write a recap of the <meeting chat name> chat with decisions and action items." (from the chat messages, not from a recording)

## Option 2: action tools (opt-in executor and administrator access)
The server exposes preview/confirmed action tool surfaces: `preview_send_message`, `send_message`,
`preview_schedule_meeting`, `schedule_meeting`, `preview_update_meeting`, `update_meeting`,
`preview_cancel_meeting`, and `cancel_meeting`. Execution is disabled until
`TEAMS_ASSISTANT_ACTION_URL` is configured; confirmed actions are POSTed to an approved Power Automate
flow, Microsoft Graph/365 action service, or other reviewed executor. Previews and confirmation tokens
do not themselves perform any action.

A live deployment still needs:
1. **Administrator approval** of the write permissions or flow connections required for Teams chat and calendar operations.
2. **A reviewed action executor** that authenticates appropriately, applies idempotency, records audit logs, and handles failures.
3. **Client approval and exact-action confirmation:** preview tools issue five-minute, one-time tokens bound to exact parameters.
4. **Tests in an approved tenant** before saying the integration works.

The old MCPCommands file workaround is not used. Exported chat text must never trigger an action; the
user or client must make a separate explicit request.

## Troubleshooting
| What you see | What to do |
|---|---|
| `Python was not found` | See step 1: install from python.org, or switch off the Store shortcut |
| Log says `spawn ... ENOENT`, or the server never starts | `command` or the path in `.mcp.json` is wrong: use the full paths from step 3 and the real project folder |
| Copilot says it cannot connect to a Teams server | The server is not registered: check `.mcp.json` exists in the folder VS Code has open, start it from the MCP servers list, and ask for the tools by name |
| Answers say `NO CHAT DATA YET` | Nothing has been added yet: use A, B or C above |
| Still `NO CHAT DATA YET` after adding files | The `.json` files are in a subfolder: move them directly into `exports/` |
| `MY_NAME is not set` warning | Add `MY_NAME` to the `env` block of `.mcp.json` |
| "Migrate MCP Server" notice | Keep the server in `.mcp.json` only; remove it from `.vscode/mcp.json` |
| Copilot summarises by clicking through windows | That is its "computer use" feature, not this server. Ask it to use the server's tools by name |
| `No client id set` or sign-in refused | See docs/ADMIN_CHECKLIST.md and show your administrator the exact error text |
| A chat is marked `truncated` | Older messages were not saved, so its unread count may be too low |

## Privacy
Chat text is sent to the AI model behind your client: follow your organisation's data policy. Files in `exports/` and `pasted/` hold real
conversations (git-ignored; delete them when finished). The sign-in token lives in your profile folder (`~/.teams_assistant/`), not in this
repository: `logout` deletes it. Keep the client's tool-approval prompts switched on.

## Learn more
[Architecture](docs/ARCHITECTURE.md) · [Tools](docs/TOOLS.md) · [Configuration, security and limits](docs/CONFIGURATION.md) · [Admin checklist](docs/ADMIN_CHECKLIST.md) · [Power Automate export flow](flows/README.md)
