# Run the Teams Assistant on your own computer

An AI assistant for Microsoft Teams, built as an MCP server. Ask your AI agent (Copilot in VS Code) for a daily brief of
your unread chats, a summary of any chat, or to block your calendar. It works **without admin access** and needs
**nothing to install except Python**. It starts on fictional sample chats, so you can try it before connecting anything.

## What you need
- Windows 10 or 11 (macOS and Linux work too: only the example paths differ)
- **Python 3.10 or newer**: download from python.org, tick **Add python.exe to PATH**. A per-user install needs no admin rights.
- **VS Code with GitHub Copilot** in Agent mode (or any other MCP client)
- Power Automate is **optional**. Your real chats and calendar also work without it (see steps 6 and 7)

## 1. Get the files
- On GitHub choose **Code, Download ZIP** and extract it, or run `git clone <repository address>`.
- Put the folder at `C:\AI_assistant_test`, **outside OneDrive** (anything inside OneDrive uploads to that account).
- You should now have `C:\AI_assistant_test\leave_assistant\teams_server_lite.py`.

## 2. Check Python
```
python --version
```
It must print 3.10 or newer. If you see "Python was not found", install Python, then close and reopen VS Code and the terminal.

## 3. Check the code (optional)
```
cd C:\AI_assistant_test
python -m unittest tests.test_teams_assistant
```
The last line should be `OK`. Some tests are skipped if you have not installed optional packages. That is fine.

## 4. Connect it to VS Code
1. Copy `examples\mcp.windows.json` to a new file named `.mcp.json` in `C:\AI_assistant_test` (note the dot).
2. Open `.mcp.json` and set `MY_NAME` to your name as Teams shows it. If you used another folder, fix the path in `args`, keeping the doubled backslashes (`\\`).
3. In VS Code choose **File, Open Folder** and open `C:\AI_assistant_test`.
4. Open the MCP servers list, find **teams-assistant**, and start it. Its output should say `teams-assistant (no dependencies) starting`.
5. Open Copilot Chat, switch to **Agent** mode, and check the tools list shows the seven tools.

Prefer the older file? `examples\vscode-mcp.json` goes in `.vscode\mcp.json`. For Claude Desktop use `examples\claude_desktop_config.json`.
Use only one config file, or VS Code will see the server twice.

## 5. Try it on the sample chats
Ask Copilot:
- `Give me my daily Teams brief.` (the answer says SAMPLE DATA)
- `Use get_all_unread to summarise my unread messages.`
- `Summarise the whole Weekly Standup Archive chat.`

## 6. Use your own chats (Power Automate not needed)
Pick one route. The server reads whatever is in the `exports` folder and shows `live exports` once it has files.

**A. Direct from Teams (needs a client id).**
1. Get a client id: an app registration (public client, delegated permission `Chat.Read`), or one your IT team approved. Steps are in `docs/CONFIGURATION.md`.
2. Add `"GRAPH_CLIENT_ID": "paste-your-client-id-here"` to `env` in `.mcp.json`, and restart the server. Two new tools appear.
3. Ask: `Call connect_teams.` It shows a code and a web address. Open the address, enter the code, and sign in.
4. Ask: `Call sync_teams_chats.` Your chats and read state are saved into `exports`. Run it again whenever you want fresh data.
   (Without Copilot: `python leave_assistant\teams_graph.py login`, then `python leave_assistant\teams_graph.py sync`.)
5. If sign-in says approval is required, your organisation has not allowed you to consent to `Chat.Read`. Use B or C.

**B. Paste a chat.** Copy a conversation from Teams and ask: `Import this chat as "Team Sync":` followed by the pasted text. Pasted chats have no read state, so nothing counts as unread.

**C. Power Automate export (optional).** Build the export flow in `flows/README.md`, download its JSON files from OneDrive, and put them directly in `exports`.

Then ask `Call list_teams_chats and show me the raw result.` and set `MY_NAME` correctly so mentions of you are found.

## 7. Block your calendar (Power Automate not needed)
Ask: `Block my calendar as out of office from <start date> to <end date>.` You get a preview. Say yes. Then:
- **Direct in Outlook:** add `"CALENDAR_MODE": "outlook"` to `env`. The event is created in the Outlook desktop app on this PC (Windows, classic Outlook; the new Outlook app does not allow it). If that fails, it falls back to the file below.
- **File:** the default. Two files appear in `commands`. Double-click the `.ics` and Outlook adds the all-day event.
- **Power Automate (optional):** upload the `.json` to the OneDrive folder `MCPCommands` (flow steps in `flows/README.md`) and wait one to three minutes.

## Troubleshooting
| What you see | What to do |
|---|---|
| `Python was not found` | Install Python, tick Add to PATH, reopen VS Code |
| Server log says `spawn ... ENOENT` | The `command` or path in `.mcp.json` is wrong: use `python` and the full path to `teams_server_lite.py` |
| "Migrate MCP Server" notice | Use `.mcp.json` as in step 4, and remove the same server from `.vscode\mcp.json` |
| Still says SAMPLE DATA | The `.json` files are in a subfolder or the wrong folder: put them directly in `exports` |
| Chat not found | Run `list_teams_chats` and use the name exactly as listed; one-to-one chats are named after both people |
| Agent says it cannot connect to Teams | It only knows the chat files. Check `data_source` in the tool result |
| Flow error "must be of type JSON ... octet-stream" | Use `base64ToString(body('Get_file_content')?['$content'])` in Parse JSON |
| Sign-in says approval is required | Your organisation needs an admin to approve `Chat.Read`: use pasting (6B) or the export flow (6C) |
| `No client id set` | Set `GRAPH_CLIENT_ID` in the MCP config `env` and restart the server |
| Calendar request says `already_sent` | Delete `state\sent.json` to repeat the same dates |

## Privacy and cleanup
Exports hold real conversations, and `state\\graph_token.json` holds your sign-in (a credential). Delete both when you finish. The text you summarise goes to your AI model, so follow your organisation's data policy.
When you finish testing, delete the files in `exports` and `commands`, and the `state` and `pasted` folders if they exist.

## More
`docs/ARCHITECTURE.md` how it works · `docs/TOOLS.md` the seven tools · `docs/CONFIGURATION.md` settings, security, limits · `flows/README.md` the two flows
