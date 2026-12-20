"""Reads Teams chat exports (written by teams_graph.py, an export file, or pasted by hand).

Pure Python, no network. Export files are UNTRUSTED text: they are size-checked, sanitised and parsed
defensively, and a bad file only produces a problem message, it never crashes the server.
"""
import datetime
import difflib
import hashlib
import json
import pathlib
import re
import unicodedata
from html.parser import HTMLParser

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_MESSAGES = 5000          # per chat file
MAX_TEXT = 4000              # characters kept per message
MAX_NAME = 80                # characters kept per sender name
UTC = datetime.timezone.utc
SCOPES = ("unread", "read", "all")


class TeamsError(ValueError):
    """A chat file could not be used."""


# ----------------------------------------------------------------------------- text cleaning
def sanitize(text, limit=MAX_TEXT):
    """Remove invisible and control characters (zero-width, bidi, format characters) and cap the length."""
    out = []
    for ch in str(text or ""):
        cat = unicodedata.category(ch)
        if cat == "Cf" or (cat == "Cc" and ch not in "\n\t"):
            continue
        out.append(ch)
    s = "".join(out)
    return s[:limit]


class _Text(HTMLParser):
    BLOCKS = {"p", "div", "br", "li", "tr", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.skip += 1
        elif tag in self.BLOCKS:
            self.out.append("\n")
        elif tag == "at":
            self.out.append("@")
        elif tag == "img":
            self.out.append("[image]")          # alt text is invisible in Teams, so it is never passed on
        elif tag == "emoji":
            self.out.append(dict(attrs).get("alt") or "")
        elif tag == "attachment":
            self.out.append("[attachment]")

    def handle_endtag(self, tag):
        if tag in ("style", "script") and self.skip:
            self.skip -= 1
        elif tag in self.BLOCKS:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def clean(text):
    lines = [re.sub(r"[ \t\r\f\v\u00a0]+", " ", ln).strip() for ln in str(text).splitlines()]
    return "\n".join(ln for ln in lines if ln)


def html_to_text(html):
    parser = _Text()
    parser.feed(html or "")
    parser.close()
    return clean("".join(parser.out))


_TAG = re.compile(r"<[a-zA-Z/][^<>]{0,200}>")           # bounded: cannot be made slow by crafted input


def parse_time(value):
    if not value:
        return None
    # Python 3.10 only accepts exactly 3 or 6 fractional digits: normalise to 6
    s = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), str(value).strip().replace("Z", "+00:00"), count=1)
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    return (dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt).astimezone(UTC)


def _get(d, *path):
    for key in path:
        if not isinstance(d, dict):
            return None
        d = d.get(key)
    return d


def _sender(raw):
    for path in (("from", "user", "displayName"), ("from", "application", "displayName"),
                 ("from", "displayName"), ("from", "name"), ("sender", "displayName"),
                 ("from",), ("sender",), ("author",)):
        v = _get(raw, *path)
        if isinstance(v, str) and v.strip():
            return sanitize(v.strip(), MAX_NAME)
    return "Unknown"


def _text(raw):
    body = raw.get("body")
    if isinstance(body, dict):
        content = str(body.get("content") or "")
        html = str(body.get("contentType", "html")).lower() == "html"
        return html_to_text(content) if html else clean(content)
    for key in ("html", "text", "content", "message", "body"):
        v = raw.get(key)
        if isinstance(v, str):
            return html_to_text(v) if key == "html" or "<" in v and _TAG.search(v) else clean(v)
    return ""


def _mentions(raw):
    """Microsoft's own list of who a message mentions (ids and names)."""
    out = []
    for m in raw.get("mentions") or []:
        if isinstance(m, dict):
            user = _get(m, "mentioned", "user") or {}
            out.append({"id": str(user.get("id") or ""), "name": sanitize(m.get("mentionText") or user.get("displayName") or "", MAX_NAME)})
    return out


def normalize_message(raw):
    """One message in either the Graph shape or a simple {from, time, text} shape. None = skip it."""
    if not isinstance(raw, dict):
        return None
    kind = raw.get("messageType")
    if kind and str(kind).lower() != "message":          # system messages: someone joined, chat renamed...
        return None
    if raw.get("deletedDateTime"):
        return None
    text = sanitize(_text(raw)).strip()
    if not text:
        return None
    return {"id": str(raw.get("id") or ""), "from": _sender(raw), "from_id": str(_get(raw, "from", "user", "id") or ""),
            "text": text, "mentions": _mentions(raw),
            "time": parse_time(raw.get("createdDateTime") or raw.get("time") or raw.get("created")
                               or raw.get("timestamp"))}


# ----------------------------------------------------------------------------- one export file
def _members_name(chat):
    names = [m.get("displayName") for m in (chat.get("members") or []) if isinstance(m, dict) and m.get("displayName")]
    return ", ".join(sanitize(n, MAX_NAME) for n in names[:4]) or None


def load_export(path):
    p = pathlib.Path(path)
    st = p.stat()
    if st.st_size > MAX_FILE_BYTES:
        raise TeamsError(f"the file is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise TeamsError(f"not valid JSON ({e})")
    if isinstance(data, list):
        data = {"messages": data}
    if not isinstance(data, dict):
        raise TeamsError("expected a JSON object with a chat and its messages")
    chat = data["chat"] if isinstance(data.get("chat"), dict) else {}
    raw_messages = data.get("messages")
    if isinstance(raw_messages, dict):
        raw_messages = raw_messages.get("value")
    if raw_messages is None:
        raw_messages = data.get("value")
    if not isinstance(raw_messages, list):
        raise TeamsError("no message list found (expected 'messages' or 'value')")

    chat_id = str(chat.get("id") or data.get("chat_id") or "") or f"file-{p.stem}"
    name = sanitize(chat.get("name") or chat.get("topic") or _members_name(chat) or data.get("name") or p.stem, MAX_NAME)
    viewpoint = chat.get("viewpoint") if isinstance(chat.get("viewpoint"), dict) else {}
    last_read_raw = viewpoint.get("lastMessageReadDateTime") or chat.get("last_read") or data.get("last_read")
    last_read = parse_time(last_read_raw)
    if last_read is not None and last_read.year < 1990:          # Graph's "never read" marker
        last_read = None
    mtime = datetime.datetime.fromtimestamp(st.st_mtime, UTC)
    claimed = parse_time(data.get("exported_at"))
    exported = min(claimed, mtime) if claimed else mtime         # a file cannot claim to be newer than it is

    messages = [m for m in map(normalize_message, raw_messages[:MAX_MESSAGES]) if m]
    messages.sort(key=lambda m: (m["time"] is None, m["time"] or datetime.datetime.min.replace(tzinfo=UTC)))
    me = data.get("me") if isinstance(data.get("me"), dict) else {}
    return {"id": chat_id, "key": hashlib.sha1(chat_id.encode()).hexdigest()[:8], "name": name,
            "type": str(chat.get("chatType") or chat.get("type") or ""), "last_read": last_read,
            "read_known": last_read_raw is not None, "exported_at": exported, "messages": messages,
            "truncated": bool(data.get("truncated")),
            "me": {"id": str(me.get("id") or ""), "name": sanitize(me.get("displayName") or "", MAX_NAME)},
            "source": p.name}


def is_unread(chat, msg):
    if not chat["read_known"] or msg["time"] is None:
        return False
    return chat["last_read"] is None or msg["time"] > chat["last_read"]


# ----------------------------------------------------------------------------- the folder(s) of exports
class TeamsStore:
    def __init__(self, *directories):
        self.dirs = [pathlib.Path(d) for d in directories if d]
        self._cache = {}  # path -> ((mtime_ns, size), parsed chat or the error) so unchanged files are read once

    def load(self):
        """Returns ({key: chat}, [problems]). The newest export of each chat wins."""
        chats, problems = {}, []
        if len(self._cache) > 500:          # keep memory bounded
            self._cache.clear()
        for d in self.dirs:
            if not d.is_dir():
                continue
            for f in sorted(d.glob("*.json")):
                try:
                    st = f.stat()
                except OSError as e:
                    problems.append(f"{f.name}: {e.__class__.__name__}")
                    continue
                sig = (st.st_mtime_ns, st.st_size)
                hit = self._cache.get(str(f))
                if hit and hit[0] == sig:
                    chat = hit[1]
                else:
                    try:
                        chat = load_export(f)
                    except (TeamsError, OSError) as e:
                        chat = e
                    self._cache[str(f)] = (sig, chat)
                if isinstance(chat, Exception):
                    problems.append(f"{f.name}: {chat}")
                    continue
                old = chats.get(chat["key"])
                if old is None or chat["exported_at"] >= old["exported_at"]:
                    chats[chat["key"]] = chat
        return chats, problems

    def find(self, query):
        """(chat, []) when exactly one chat matches; (None, [candidates]) otherwise."""
        chats = list(self.load()[0].values())
        q = str(query or "").strip().lower()
        if not q:
            return None, []
        exact = [c for c in chats if q in (c["key"], c["id"].lower(), c["name"].lower())]
        if len(exact) == 1:
            return exact[0], []
        subs = [c for c in chats if q in c["name"].lower()]
        if len(subs) == 1:
            return subs[0], []
        if subs:
            return None, subs
        names = {c["name"].lower(): c for c in chats}
        close = [names[n] for n in difflib.get_close_matches(q, list(names), n=3, cutoff=0.6)]
        return (close[0], []) if len(close) == 1 else (None, close)


def last_activity(chat):
    times = [m["time"] for m in chat["messages"] if m["time"]]
    return max(times) if times else None


def tool_list_chats(store):
    chats, problems = store.load()
    rows = []
    for c in sorted(chats.values(), key=lambda c: last_activity(c) or c["exported_at"], reverse=True):
        last = last_activity(c)
        rows.append({"key": c["key"], "name": c["name"], "type": c["type"], "messages": len(c["messages"]),
                     "unread": sum(is_unread(c, m) for m in c["messages"]), "unread_known": c["read_known"],
                     "truncated": c["truncated"], "last_message": last.isoformat() if last else None,
                     "exported_at": c["exported_at"].isoformat()})
    return {"chats": rows, "problems": problems}


def tool_get_messages(store, chat, scope="all", limit=100, offset=0):
    scope = str(scope or "all").lower()
    if scope not in SCOPES:
        return {"error": f"scope must be one of: {', '.join(SCOPES)}"}
    found, candidates = store.find(chat)
    if found is None:
        if candidates:
            return {"error": "Several chats match. Use the full name.", "matches": [c["name"] for c in candidates]}
        return {"error": f"No chat matches '{chat}'. Use list_teams_chats to see the available chats."}
    try:
        limit, offset = max(1, min(int(limit), 200)), max(0, int(offset))
    except (TypeError, ValueError):
        return {"error": "limit and offset must be whole numbers"}
    flagged = [(m, is_unread(found, m)) for m in found["messages"]]
    chosen = [(m, u) for m, u in flagged if scope == "all" or (scope == "unread") == u]
    page = chosen[offset:offset + limit]
    return {"chat": found["name"], "key": found["key"], "scope": scope, "unread_known": found["read_known"],
            "truncated": found["truncated"], "unread_total": sum(u for _, u in flagged),
            "chat_messages": len(flagged), "exported_at": found["exported_at"].isoformat(), "total": len(chosen),
            "offset": offset, "returned": len(page), "has_more": offset + limit < len(chosen),
            "messages": [{"time": m["time"].isoformat() if m["time"] else None, "from": m["from"],
                          "text": m["text"], "unread": u} for m, u in page]}


# ----------------------------------------------------------------------------- pasted chats (no sync needed)
_HEADER = re.compile(r"^(?P<name>[^\W\d_][\w .'\-]{0,60}?)\s+(?P<clock>\d{1,2}:\d{2}(?:\s?[AP]M)?)\s*$", re.I)
_COLON = re.compile(r"^(?P<name>[^\W\d_][\w .'\-]{0,40}?):\s+(?P<text>\S.*)$")
_DATE_LINE = re.compile(r"^(today|yesterday|monday|tuesday|wednesday|thursday|friday|saturday|sunday)$", re.I)


def _header_name(line):
    """'Raktim Dey 9:15 AM' -> 'Raktim Dey'. Returns None for ordinary text such as
    'See you at 3:30 PM': a sender is 1-4 words that all start with a capital letter."""
    m = _HEADER.match(line)
    if not m:
        return None
    words = m["name"].split()
    if 1 <= len(words) <= 4 and all(w[:1].isupper() for w in words):
        return m["name"].strip()
    return None


def parse_pasted(text):
    """Understands Teams copy-paste ('Raktim Dey 9:15 AM' then the message) and 'Name: message' lines.
    A line such as 'Friday' is dropped only when it is a day separator (the next line starts a message),
    never when it is somebody's reply."""
    raw = [ln.strip() for ln in str(text).splitlines() if ln.strip()]
    lines = []
    for i, ln in enumerate(raw):
        if _DATE_LINE.match(ln):
            nxt = raw[i + 1] if i + 1 < len(raw) else ""
            prev = raw[i - 1] if i > 0 else ""
            is_separator = i == 0 or (bool(_header_name(nxt)) and not _header_name(prev))
            if is_separator:
                continue
        lines.append(ln)
    names = [_header_name(ln) for ln in lines]
    out = []
    if any(names):
        for ln, name in zip(lines, names):
            if name:
                out.append({"from": name, "text": ""})
            elif out:
                out[-1]["text"] += ("\n" if out[-1]["text"] else "") + ln
        return [m for m in out if m["text"]]
    colons = [_COLON.match(ln) for ln in lines]
    if sum(bool(c) for c in colons) >= 2:
        for ln, c in zip(lines, colons):
            if c:
                out.append({"from": c["name"].strip(), "text": c["text"]})
            elif out:
                out[-1]["text"] += "\n" + ln
        return out
    return [{"from": "Unknown", "text": ln} for ln in lines]


def save_pasted_chat(directory, name, text, now=None):
    name = str(name or "").strip()
    if not name:
        raise TeamsError("Give the chat a name.")
    messages = parse_pasted(text)
    if not messages:
        raise TeamsError("No messages were found in the pasted text.")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "chat"
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]          # different names never share a file
    path = pathlib.Path(directory) / f"pasted_{slug}_{digest}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"type": "teams_chat", "exported_at": (now or datetime.datetime.now(UTC)).isoformat(),
            "chat": {"id": f"pasted-{digest}", "name": name, "type": "pasted"}, "messages": messages}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path
