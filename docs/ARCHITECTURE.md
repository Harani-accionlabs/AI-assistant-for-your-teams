# Architecture

```mermaid
flowchart LR
    U[You] --> A[AI agent<br/>Copilot in VS Code]
    A <--> S[MCP server<br/>read-only, standard library]
    T[Teams] -- optional direct sync<br/>Chat.Read, device code --> X[(exports folder<br/>JSON files)]
    P[Paste a chat] --> X
    F[Export file] --> X
    X --> S
```

1. The **agent** takes your request, picks a tool and writes the answer or draft. It is the only part that uses an AI model.
2. The **server** (`teams_server_lite.py`) speaks the MCP protocol over stdin/stdout and calls the tools in `teams_tools.py`.
3. Chats arrive as JSON files in `exports/`: by direct sync (`teams_graph.py`), by pasting, or from an export file.
4. `teams_store.py` parses and sanitises the files and finds unread messages from each chat's last-read time. `insights.py` finds signals, builds the one-call unread digest and splits long chats into chunks.

The server has no write tools. Importing the optional direct-sync module happens only when `GRAPH_CLIENT_ID` is set, so it can never stop the core server from starting.
