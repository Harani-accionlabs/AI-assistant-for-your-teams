# Teams Assistant (MCP server)

An MCP server that lets an AI agent (for example Copilot in VS Code) summarise your Microsoft Teams chats, show what is unread,
and pick out mentions and follow-ups. The agent then writes the summaries, replies and meeting recaps from what the server returns.
It uses only the Python standard library: nothing to `pip install`.

## What this version does, and what it does not
**This version (Option 1) is read-only.** The server lists, reads, ranks and summarises chats. It has no tool that sends a message,
schedules a meeting, or changes anything in Teams, mail or calendars. Replies and meeting recaps are *drafted* by the AI agent for you
to read and send yourself.

**Option 2: action tools (not built, needs access I do not have).** Sending messages or scheduling meetings through this server needs
write permissions in Microsoft 365 that only an administrator can approve (for example `ChatMessage.Send` and `Calendars.ReadWrite`;
the administrator confirms the exact names). I do not have that access. With it, action tools can be added on top of this server
without redesigning it, so the assistant can do the work directly. See [Option 2](#option-2-action-tools-needs-administrator-access) below.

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

## Option 2: action tools (needs administrator access)
Not built, because it needs permissions I do not have. What it would take:
1. **Administrator approval** of write permissions on the app registration, for example `ChatMessage.Send` (send a chat message) and `Calendars.ReadWrite` (create, update or cancel a meeting). The administrator confirms the exact names and whether users may consent themselves.
2. **New tools** in this server (for example send a message, schedule a meeting), built with the safeguards a security review asked for:
   a preview first, then a confirm step that needs a one-time token issued by the server for those exact contents; the client's own approval prompt on every action; limits on how many actions one session can take; a log of what was done; and no action ever triggered by text inside a chat.
3. **A test in an approved tenant** before saying it works.

Without that access, there was a workaround: the server writes a request file to `MCPCommands`, and a Power Automate flow under your own sign-in carries it out. I removed it from this version because it was slow (one to three minutes), hard to make safe, and I decided not to automate calendar changes. With the proper permissions, actions can be done directly, which is simpler and faster to implement.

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
