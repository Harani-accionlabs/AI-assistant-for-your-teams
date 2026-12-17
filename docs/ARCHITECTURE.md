# Architecture

```mermaid
flowchart LR
    U[You] --> A[Copilot agent]
    A <--> S[MCP server<br/>7 tools, no AI model]
    T[Teams chats] --> E[Export flow] --> X[(exports folder<br/>JSON files)]
    X --> S
    S -- confirmed request --> C[(commands folder<br/>.ics and .json)]
    C -- .json uploaded to OneDrive --> F[Calendar flow] --> O[Outlook event]
    C -- .ics double-clicked --> O
```

**Layers**
1. **Agent (Copilot in VS Code or any MCP client):** takes your request, picks a tool, writes the answer.
2. **MCP server (this repository):** reads chat files, ranks and chunks them, validates and confirms calendar requests.
3. **Files:** `exports/` holds chats as JSON, `commands/` holds calendar requests.
4. **Power Automate flows (optional):** run under your own sign-in, so they need no admin rights.

**Reading path:** export flow saves each chat with its last-read time; the server compares each message time with it
to find unread messages, scores chats (mentions, questions, requests, urgent words, dates) and returns the evidence.
Long chats are split into chunks so the agent can summarise them one by one and merge the results.

**Calendar path:** `block_calendar` validates the dates and returns a preview. Only a second call with `confirm=true`
writes `block_<id>.ics` and `block_<id>.json` into `commands/`. The `.ics` opens directly in Outlook; the `.json`
triggers the calendar flow when uploaded to OneDrive. A fingerprint log (`state/sent.json`) stops duplicates.

**Why files?** Without admin access the HTTP request trigger (premium) and Graph chat permissions are not available.
OneDrive files and standard connectors are.

**Modules:** `teams_store.py` (parsing, unread, cache) · `insights.py` (ranking, digest, chunking) ·
`calendar_bridge.py` (validation, confirmation, request files) · `teams_tools.py` (the tools) ·
`teams_server_lite.py` (MCP protocol, standard library only).
