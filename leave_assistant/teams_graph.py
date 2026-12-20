"""Read your Teams chats directly from Microsoft Graph (standard library only, read-only).

Sign in once with a device code, then sync your chats into the exports/ folder.
Needs a client id (environment variable GRAPH_CLIENT_ID) for an Entra app registered as a public client with the
delegated permission Chat.Read, and an organisation whose policies allow it: see docs/ADMIN_CHECKLIST.md.

From a terminal:   python leave_assistant/teams_graph.py login | sync | logout
"""
import datetime
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAPH = "https://graph.microsoft.com/v1.0"
GRAPH_HOST = "graph.microsoft.com"
SCOPE = "https://graph.microsoft.com/Chat.Read offline_access"
NO_CLIENT = ("No client id set. Set GRAPH_CLIENT_ID to the Application (client) ID of an app registration (public client, "
             "delegated permission Chat.Read). See docs/ADMIN_CHECKLIST.md.")
RETRY_STATUS = (429, 503, 504)


class GraphError(Exception):
    """Something went wrong talking to Microsoft; the message is safe to show the user."""


def default_home():
    """Where the sign-in token lives: in your profile folder, outside the repository."""
    return Path(os.environ.get("TEAMS_ASSISTANT_HOME") or Path.home() / ".teams_assistant")


def _http(method, url, data=None, headers=None, timeout=30):
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode("utf-8"))
        except ValueError:
            payload = {}
        if isinstance(payload, dict) and e.headers.get("Retry-After"):
            payload["_retry_after"] = e.headers.get("Retry-After")
        return e.code, payload
    except (urllib.error.URLError, OSError) as e:
        raise GraphError(f"Could not reach Microsoft ({e.__class__.__name__}). Check your network.")


def _ms_error(d):
    """Microsoft's own error text, so you (and your IT team) can see why something was refused."""
    if not isinstance(d, dict):
        return ""
    err = d.get("error")
    if isinstance(err, dict):
        return f"{err.get('code', '')}: {err.get('message', '')}".strip(": ")
    return f"{err or ''} {d.get('error_description', '')}".strip()


class TeamsGraph:
    def __init__(self, client_id=None, tenant=None, state_dir=None, http=_http, sleep=time.sleep, now=time.time):
        self.client_id = client_id if client_id is not None else os.environ.get("GRAPH_CLIENT_ID", "")
        self.tenant = tenant or os.environ.get("GRAPH_TENANT", "organizations")
        self.token_file = Path(state_dir or default_home()) / "graph_token.json"
        self.http, self.sleep, self.now = http, sleep, now

    # ---- token storage (a refresh token is a credential: it lives in your profile folder, never in the repo)
    def _load(self):
        try:
            return json.loads(self.token_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.token_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # restricted from the start
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data))

    def sign_out(self):
        """Delete the stored sign-in. Returns True if there was one."""
        try:
            self.token_file.unlink()
            return True
        except OSError:
            return False

    def _auth(self, path):
        return f"https://login.microsoftonline.com/{self.tenant}/oauth2/v2.0/{path}"

    def _need_client(self):
        if not self.client_id:
            raise GraphError(NO_CLIENT)

    # ---- sign-in (device code)
    def start_login(self):
        self._need_client()
        state = self._load()
        pending = state.get("pending")
        if pending and self.now() < pending["expires_at"]:               # never replace a sign-in that is under way
            return {"user_code": pending["user_code"], "url": pending["url"], "already_started": True,
                    "message": f"A sign-in is already in progress: open {pending['url']} and enter {pending['user_code']}."}
        status, d = self.http("POST", self._auth("devicecode"), {"client_id": self.client_id, "scope": SCOPE})
        if status != 200 or "user_code" not in d:
            raise GraphError(f"Sign-in could not start: {_ms_error(d) or status}")
        url = d.get("verification_uri", "https://microsoft.com/devicelogin")
        interval = int(d.get("interval", 5))
        state["pending"] = {"device_code": d["device_code"], "user_code": d["user_code"], "url": url,
                            "interval": interval, "next_poll_at": self.now() + interval,
                            "expires_at": self.now() + int(d.get("expires_in", 900))}
        self._save(state)
        return {"user_code": d["user_code"], "url": url,
                "message": d.get("message", f"Open {url} and enter the code {d['user_code']}")}

    def finish_login(self):
        """True when signed in, False while still waiting for you to finish in the browser."""
        self._need_client()
        state = self._load()
        pending = state.get("pending")
        if not pending:
            if state.get("refresh_token"):
                self._access_token()                                      # proves the stored sign-in still works
                return True
            raise GraphError("Not signed in. Start sign-in first (connect_teams, or: python leave_assistant/teams_graph.py login).")
        if self.now() > pending["expires_at"]:
            state.pop("pending", None)
            self._save(state)
            raise GraphError("The sign-in code expired. Start sign-in again.")
        if self.now() < pending.get("next_poll_at", 0):                   # respect the polling interval
            return False
        status, d = self.http("POST", self._auth("token"), {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code", "client_id": self.client_id,
            "device_code": pending["device_code"]})
        if status == 200 and "access_token" in d:
            self._store_tokens(state, d)
            state.pop("pending", None)
            self._save(state)
            return True
        err = d.get("error")
        if err in ("authorization_pending", "slow_down"):
            if err == "slow_down":
                pending["interval"] = int(pending.get("interval", 5)) + 5   # the OAuth rules say: slow down by 5 s
            pending["next_poll_at"] = self.now() + int(pending.get("interval", 5))
            state["pending"] = pending
            self._save(state)
            return False
        raise GraphError(f"Sign-in failed: {_ms_error(d) or status}")

    def _store_tokens(self, state, d):
        state["access_token"] = d["access_token"]
        state["expires_at"] = self.now() + int(d.get("expires_in", 3600)) - 60
        if d.get("refresh_token"):
            state["refresh_token"] = d["refresh_token"]

    def _access_token(self):
        self._need_client()
        state = self._load()
        if state.get("access_token") and self.now() < state.get("expires_at", 0):
            return state["access_token"]
        if not state.get("refresh_token"):
            raise GraphError("Not signed in. Start sign-in first.")
        status, d = self.http("POST", self._auth("token"), {
            "grant_type": "refresh_token", "client_id": self.client_id,
            "refresh_token": state["refresh_token"], "scope": SCOPE})
        if status != 200 or "access_token" not in d:
            raise GraphError(f"Sign-in expired or was refused: {_ms_error(d) or status}. Sign in again.")
        self._store_tokens(state, d)
        self._save(state)
        return state["access_token"]

    # ---- reading
    def _get(self, url):
        parts = urllib.parse.urlparse(url)
        if parts.scheme != "https" or parts.hostname != GRAPH_HOST:
            raise GraphError("Refusing to send your sign-in to an unexpected address.")
        for attempt in range(4):
            status, d = self.http("GET", url, headers={"Authorization": f"Bearer {self._access_token()}"})
            if status == 200:
                return d
            if status in RETRY_STATUS and attempt < 3:
                try:
                    wait = float(d.get("_retry_after", 2 ** attempt))
                except (TypeError, ValueError):
                    wait = 2 ** attempt
                self.sleep(min(max(wait, 0), 30))
                continue
            text = _ms_error(d)
            if status in (401, 403):
                raise GraphError(f"Microsoft refused access ({status}). {text} If this is about the Chat.Read permission, "
                                 "your organisation may need to approve it: see docs/ADMIN_CHECKLIST.md.")
            if status in RETRY_STATUS:
                raise GraphError(f"Microsoft is busy or throttling requests ({status}). {text} Try again in a minute.")
            raise GraphError(f"Microsoft answered {status}. {text}")
        raise GraphError("Microsoft did not answer.")

    def me(self):
        d = self._get(f"{GRAPH}/me?$select=id,displayName")
        return {"id": d.get("id", ""), "displayName": d.get("displayName", "")}

    def list_chats(self, max_chats=20):
        top = min(max_chats, 50)
        url = (f"{GRAPH}/me/chats?$expand=members,lastMessagePreview&"
               f"$orderby=lastMessagePreview/createdDateTime%20desc&$top={top}")        # most recently active first
        try:
            d = self._get(url)
        except GraphError as e:
            if "answered 400" not in str(e):
                raise
            d = self._get(f"{GRAPH}/me/chats?$expand=members&$top={top}")              # fall back without ordering
        out = list(d.get("value", []))
        while d.get("@odata.nextLink") and len(out) < max_chats:
            d = self._get(d["@odata.nextLink"])
            out += d.get("value", [])
        return out[:max_chats]

    def list_messages(self, chat_id, max_messages=100):
        """(messages newest first, truncated). truncated is True when Microsoft had more than we kept."""
        d = self._get(f"{GRAPH}/me/chats/{urllib.parse.quote(chat_id, safe='')}/messages?$top={min(max_messages, 50)}")
        out = list(d.get("value", []))
        while d.get("@odata.nextLink") and len(out) < max_messages:
            d = self._get(d["@odata.nextLink"])
            out += d.get("value", [])
        truncated = len(out) > max_messages or bool(d.get("@odata.nextLink"))
        return out[:max_messages], truncated

    def sync(self, export_dir, max_chats=20, messages_per_chat=100):
        """Write one JSON file per chat into export_dir (the same name each time, so files are replaced, not piled up).
        A chat that cannot be read is skipped and reported; it does not stop the others."""
        export_dir = Path(export_dir)
        export_dir.mkdir(parents=True, exist_ok=True)
        me = self.me()
        chats = self.list_chats(max_chats)
        saved = total = 0
        skipped, cut = [], []
        for chat in chats:
            label = _label(chat)
            try:
                msgs, truncated = self.list_messages(chat["id"], messages_per_chat)
            except GraphError as e:
                skipped.append({"chat": label, "reason": str(e)})
                continue
            data = {"exported_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "me": me,
                    "truncated": truncated, "chat": _slim_chat(chat), "messages": [_slim_msg(m) for m in msgs]}
            name = hashlib.sha1(chat["id"].encode()).hexdigest()[:16] + ".json"
            tmp = export_dir / (name + ".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, export_dir / name)
            saved += 1
            total += len(msgs)
            if truncated:
                cut.append(label)
        return {"chats_saved": saved, "messages_saved": total, "folder": str(export_dir),
                "chats_truncated": cut, "chats_skipped": skipped,
                "note": "A truncated chat has older messages that were not saved, so its unread count may be too low."
                        if cut else ""}


def _label(chat):
    names = [m.get("displayName") for m in chat.get("members") or [] if isinstance(m, dict) and m.get("displayName")]
    return chat.get("topic") or ", ".join(names[:3]) or str(chat.get("id", ""))[:20]


def _slim_chat(chat):
    """Keep only what the assistant uses: no e-mail addresses, tenant ids or links."""
    return {"id": chat.get("id"), "topic": chat.get("topic"), "chatType": chat.get("chatType"),
            "lastUpdatedDateTime": chat.get("lastUpdatedDateTime"),
            "viewpoint": {"lastMessageReadDateTime": (chat.get("viewpoint") or {}).get("lastMessageReadDateTime")},
            "members": [{"displayName": m.get("displayName")} for m in chat.get("members") or [] if isinstance(m, dict)]}


def _slim_msg(m):
    frm = m.get("from") or {}
    user = frm.get("user") or {}
    out = {"id": m.get("id"), "messageType": m.get("messageType"), "createdDateTime": m.get("createdDateTime"),
           "deletedDateTime": m.get("deletedDateTime"),
           "from": {"user": {"id": user.get("id"), "displayName": user.get("displayName")}} if user else
                   {"application": {"displayName": (frm.get("application") or {}).get("displayName")}},
           "body": {"contentType": (m.get("body") or {}).get("contentType"), "content": (m.get("body") or {}).get("content")},
           "mentions": []}
    for x in m.get("mentions") or []:
        u = (x.get("mentioned") or {}).get("user") or {}
        out["mentions"].append({"id": x.get("id"), "mentionText": x.get("mentionText"),
                                "mentioned": {"user": {"id": u.get("id"), "displayName": u.get("displayName")}}})
    return out


def main(argv):
    g = TeamsGraph()
    try:
        if argv[:1] == ["login"]:
            info = g.start_login()
            print(info["message"])
            while not g.finish_login():
                time.sleep(2)
            print("Signed in. Now run: python leave_assistant/teams_graph.py sync")
        elif argv[:1] == ["sync"]:
            print(json.dumps(g.sync(os.environ.get("TEAMS_EXPORT_DIR") or ROOT / "exports"), indent=1))
        elif argv[:1] == ["logout"]:
            print("Signed out: stored sign-in deleted." if g.sign_out() else "Nothing to delete.")
        else:
            print(__doc__)
    except GraphError as e:
        sys.exit(f"Error: {e}")


if __name__ == "__main__":
    main(sys.argv[1:])