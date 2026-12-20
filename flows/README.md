# Optional: produce chat files with Power Automate

You do not need this. It is one way to create the files in `exports/` if direct sync is not allowed for you.
The flow runs under your own sign-in and uses standard connectors only.

1. Test first: an instant cloud flow with *Microsoft Teams, Send a Microsoft Graph HTTP request*: `GET https://graph.microsoft.com/v1.0/me/chats?$top=1`. A 200 with a chat and a `viewpoint` means chats can be exported. A 403 means they cannot.
2. Export flow: `GET https://graph.microsoft.com/v1.0/me/chats?$expand=members&$top=20` (rename the step `List chats`); *Apply to each* over `outputs('List_chats')?['body']?['value']`; inside, `GET https://graph.microsoft.com/v1.0/me/chats/@{items('Apply_to_each')?['id']}/messages?$top=50` (rename it `Get messages`); then OneDrive *Create file* (`/TeamsExports`, name `@{guid()}.json`) with content
   `concat('{"exported_at":"', utcNow(), '","chat":', string(items('Apply_to_each')), ',"messages":', string(outputs('Get_messages')?['body']?['value']), '}')`
3. Download the files and put them directly in `exports/`. Delete old files now and then: the newest file of each chat is used.

This flow saves only the newest 50 messages per chat and cannot mark a chat as truncated, so unread counts for busy chats may be too low.
