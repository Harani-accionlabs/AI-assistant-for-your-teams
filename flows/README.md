# Power Automate flows (optional: only needed for your real chats and the automatic calendar)

The server runs without these, on the sample chats. Build both flows in your own Microsoft account. They use only
standard connectors, so no premium licence or admin approval is needed. Each is a separate flow: never add steps to
an existing flow you rely on.

## 0. Test first (2 minutes)
New instant cloud flow, action Microsoft Teams, *Send a Microsoft Graph HTTP request*: Method `GET`, URL
`https://graph.microsoft.com/v1.0/me/chats?$top=1`. Run it. A 200 with a chat and a `viewpoint` means you can
export your chats. A 403 means chats are blocked for you: stay on the sample data or `import_pasted_chat`.

## 1. Export Teams chats (instant or scheduled cloud flow)
1. *Send a Microsoft Graph HTTP request*, rename it `List chats`. Method `GET`, URL
   `https://graph.microsoft.com/v1.0/me/chats?$expand=members&$top=20`
2. *Apply to each* over `outputs('List_chats')?['body']?['value']`
3. Inside the loop: *Send a Microsoft Graph HTTP request*, rename it `Get messages`. Method `GET`, URL
   `https://graph.microsoft.com/v1.0/me/chats/@{items('Apply_to_each')?['id']}/messages?$top=50`
   (if the chat id is rejected, wrap it in `uriComponent(...)`)
4. Inside the loop: OneDrive for Business *Create file*. Folder `/TeamsExports`, file name `@{guid()}.json`, content:
   `concat('{"exported_at":"', utcNow(), '","chat":', string(items('Apply_to_each')), ',"messages":', string(outputs('Get_messages')?['body']?['value']), '}')`
5. Download the files from OneDrive (or sync the folder) and put them directly in this project's `exports/` folder.
   The server keeps the newest export of each chat. Delete old files now and then.

## 2. Block calendar (automated cloud flow, optional)
1. Trigger: OneDrive for Business *When a file is created*, folder `/MCPCommands`.
2. OneDrive *Get file content*, File = the trigger's **File identifier**.
3. *Parse JSON*, **Content** = `base64ToString(body('Get_file_content')?['$content'])`
   (using the plain body gives "must be of type JSON ... application/octet-stream"). Schema:
```json
{"type":"object","properties":{"action":{"type":"string"},"start":{"type":"string"},"end":{"type":"string"},
"days":{"type":"integer"},"label":{"type":"string"},"show_as":{"type":"string"},
"request_id":{"type":"string"},"requested_at":{"type":"string"}}}
```
4. *Condition*: `action` equals `block_calendar`. In the Yes branch:
   - Outlook *Create event (V4)*: Subject = `label`; Start = `start` + `T00:00:00`; End = `addDays(end, 1, 'yyyy-MM-dd')` + `T00:00:00`;
     your time zone; Advanced options: All day event = Yes, Show as = Out of office (Away).
   - Optional: Teams *Post message in a chat or channel* as Flow bot to yourself.
5. After you confirm a calendar request in the assistant, upload the `block_*.json` file from `commands/` to the
   OneDrive folder `MCPCommands` and wait one to three minutes.

Test without the assistant: save this as `test.json` (type "All files" in Notepad) into `MCPCommands`:
```json
{"action":"block_calendar","start":"2026-12-28","end":"2026-12-29","label":"TEST - delete me","show_as":"free","request_id":"test1"}
```
