# Teams Assistant (MCP server)

A **read-only** MCP server that lets an AI agent (for example Copilot in VS Code) show what is unread in your Microsoft Teams
chats, find mentions and follow-ups, and summarise any chat. It cannot send messages and it does not touch mail or calendars.
It uses only the Python standard library: nothing to `pip install`.

## What each feature needs (read this first)

| You want | You need | Admin involved? |
|---|---|---|
| Try it on **fictional sample chats** | Python 3.10+ | No |
| Summarise a chat you **paste in** | Python 3.10+ | No |
| Use your **real Teams chats**, synced directly | An app registration with the `Chat.Read` permission, and an organisation that allows device-code sign-in | **Usually yes**: see [docs/ADMIN_CHECKLIST.md](docs/ADMIN_CHECKLIST.md) |
| Use real chats from **export files** | Files in the format described in [docs/CONFIGURATION.md](docs/CONFIGURATION.md) (for example from the optional flow in `flows/`) | Depends on how you export |

Out of the box the server shows the sample chats and says **SAMPLE DATA** in every answer. It has not been tested against a
real Microsoft tenant: the Microsoft sign-in and download code is tested against a simulation only.

## 1. Install Python
Python 3.10 or newer from python.org (Windows: tick **Add python.exe to PATH**). Check: `python --version` (on macOS and Linux use `python3`).

## 2. Get the files
`git clone` this repository, or download the ZIP and extract it somewhere **outside OneDrive** (cloud-synced folders upload your chat files).

## 3. Check it works
```
cd AI-assistant-for-your-teams
python -m unittest discover -s tests
```
The last line must say `OK`.

## 4. Connect it to VS Code (Copilot Agent mode)
1. Copy `examples/mcp.windows.json` (or `mcp.macos-linux.json`) to a file named `.mcp.json` in the repository folder.
2. Edit it: put the **real full path** to `teams_server_lite.py` in `args`, and your name as Teams shows it in `MY_NAME`.
   In JSON, Windows paths need doubled backslashes (`\\`).
3. In VS Code open the repository folder, open the MCP servers list, and start **teams-assistant**.
4. In Copilot Chat choose **Agent** mode and ask: `Give me my daily Teams brief.`
   You should get the sample chats, labelled SAMPLE DATA.

Use one config file only. `examples/vscode-mcp.json` is the alternative for `.vscode/mcp.json`. Both are git-ignored, because they hold your paths.

## 5. Use your own chats
**A. Paste a chat (no setup).** Copy a conversation from Teams and ask: `Import this chat as "Team Sync":` followed by the text. Pasted chats have no read state, so nothing counts as unread.

**B. Direct sync from Teams (needs approvals).** Complete [docs/ADMIN_CHECKLIST.md](docs/ADMIN_CHECKLIST.md) first, then add `"GRAPH_CLIENT_ID": "<the id you were given>"` to `env` and restart the server.
Ask `Call connect_teams`, open the address it shows, enter the code, then ask `Call sync_teams_chats`. Your chats are saved into `exports/`.
Terminal alternative: `python leave_assistant/teams_graph.py login`, then `sync`. When finished: `python leave_assistant/teams_graph.py logout`.

**C. Export files.** Put `.json` chat files directly in `exports/` (no subfolders). The format is in [docs/CONFIGURATION.md](docs/CONFIGURATION.md); `flows/README.md` shows one way to produce them.

Once `exports/` has files the server uses them instead of the samples. Check with `Call list_teams_chats`: `data_source` says **live exports**.

## Troubleshooting
| What you see | What to do |
|---|---|
| `Python was not found` | Install Python, reopen VS Code and the terminal |
| Server log: `spawn ... ENOENT` | The `command` or the path in `.mcp.json` is wrong: use the full path to `teams_server_lite.py` |
| "Migrate MCP Server" notice | Keep the server in `.mcp.json` only and remove it from `.vscode/mcp.json` |
| Still SAMPLE DATA | Your `.json` files are in a subfolder: move them directly into `exports/` |
| `MY_NAME is not set` warning | Set `MY_NAME` in the MCP config: mentions of you cannot be found without it |
| `No client id set` | Set `GRAPH_CLIENT_ID` (step 5B) and restart |
| Sign-in refused or `Chat.Read` error | Show the error text to your administrator: see docs/ADMIN_CHECKLIST.md |
| A chat is marked `truncated` | Older messages were not saved, so its unread count may be too low |

## Privacy
Chat text is sent to the AI model behind your client: follow your organisation's data policy. Exports hold real conversations
(git-ignored; delete them when finished). The sign-in token is stored in your profile folder (`~/.teams_assistant/`), not in this repository. Run `logout` to delete it.

## Learn more
[Architecture](docs/ARCHITECTURE.md) · [Tools](docs/TOOLS.md) · [Configuration, security and limits](docs/CONFIGURATION.md) · [Admin checklist](docs/ADMIN_CHECKLIST.md)
