"""Read your Teams chats directly from Microsoft Graph: no Power Automate, no packages (standard library only).

Sign in once with a device code, then sync your chats into the exports/ folder. Read-only (Chat.Read).
Needs a client id (environment variable GRAPH_CLIENT_ID): an Entra app registered as a public client with the
delegated permission Chat.Read, or one your IT team has approved. Whether your organisation lets you consent to
Chat.Read yourself is its decision: if it does not, sign-in shows an "approval required" message.

From a terminal:   python leave_assistant/teams_graph.py login      then      python leave_assistant/teams_graph.py sync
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
SCOPE = "https://graph.microsoft.com/Chat.Read offline_access"
NO_CLIENT = ("No client id set. Set GRAPH_CLIENT_ID to an app registration (public client, delegated permission "
             "Chat.Read) or one your IT team approved. See docs/CONFIGURATION.md.")


class GraphError(Exception):
    """Something went wrong talking to Microsoft; the message is safe to show the user."""


def _http(method, url, data=None, headers=None, timeout=30):
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8"))
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, OSError) as e:
        raise GraphError(f"Could not reach Microsoft ({e.__class__.__name__}). Check your network.")


class TeamsGraph:
    def __init__(self, client_id=None, tenant=None, state_dir=None, http=_http):
        self.client_id = client_id or os.environ.get("GRAPH_CLIENT_ID", "")
        self.tenant = tenant or os.environ.get("GRAPH_TENANT", "organizations")
        self.token_file = Path(state_dir or ROOT / "state") / "graph_token.json"
        self.http = http

    # ---- token storage (a refresh token is a credential: state/ is git-ignored; delete it when you finish)
    def _load(self):
        try:
            return json.loads(self.token_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(json.dumps(data), encoding="utf-8")
        try:
            os.chmod(self.token_file, 0o600)
        except OSError:
            pass

    def _auth(self, path):
        return f"https://login.microsoftonline.com/{self.tenant}/oauth2/v2.0/{path}"

    def _need_client(self):
        if not self.client_id:
            raise GraphError(NO_CLIENT)

    # ---- sign-in (device code)
    def start_login(self):
        self._need_client()
        status, d = self.http("POST", self._auth("devicecode"), {"client_id": self.client_id, "scope": SCOPE})
        if status != 200 or "user_code" not in d:
            raise GraphError(f"Sign-in could not start: {d.get('error_description', d.get('error', status))}")
        state = self._load()
        state["pending"] = {"device_code": d["device_code"], "interval": int(d.get("interval", 5)),
                            "expires_at": time.time() + int(d.get("expires_in", 900))}
        self._save(state)
        return {"user_code": d["user_code"], "url": d.get("verification_uri", "https://microsoft.com/devicelogin"),
                "message": d.get("message", f"Open {d.get('verification_uri')} and enter the code {d['user_code']}")}

    def finish_login(self):
        """True when signed in, False while still waiting for you to finish in the browser."""
        self._need_client()
        state = self._load()
        pending = state.get("pending")
        if not pending:
            if state.get("refresh_token"):
                return True
            raise GraphError("Not signed in. Start sign-in first (connect_teams, or: python leave_assistant/teams_graph.py login).")
        if time.time() > pending["expires_at"]:
            state.pop("pending", None); self._save(state)
            raise GraphError("The sign-in code expired. Start sign-in again.")
        status, d = self.http("POST", self._auth("token"), {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code", "client_id": self.client_id,
            "device_code": pending["device_code"]})
        if status == 200 and "access_token" in d:
            self._store_tokens(state, d); state.pop("pending", None); self._save(state)
            return True
        if d.get("error") == "authorization_pending" or d.get("error") == "slow_down":
            return False
        raise GraphError(f"Sign-in failed: {d.get('error_description', d.get('error', status))}")

    def _store_tokens(self, state, d):
        state["access_token"] = d["access_token"]
        state["expires_at"] = time.time() + int(d.get("expires_in", 3600)) - 60
        if d.get("refresh_token"):
            state["refresh_token"] = d["refresh_token"]

    def _access_token(self):
        self._need_client()
        state = self._load()
        if state.get("access_token") and time.time() < state.get("expires_at", 0):
            return state["access_token"]
        if not state.get("refresh_token"):
            raise GraphError("Not signed in. Start sign-in first.")
        status, d = self.http("POST", self._auth("token"), {
            "grant_type": "refresh_token", "client_id": self.client_id,
            "refresh_token": state["refresh_token"], "scope": SCOPE})
        if status != 200 or "access_token" not in d:
            raise GraphError(f"Sign-in expired: {d.get('error_description', d.get('error', status))}. Sign in again.")
        self._store_tokens(state, d); self._save(state)
        return state["access_token"]

    # ---- reading
    def _get(self, url):
        status, d = self.http("GET", url, headers={"Authorization": f"Bearer {self._access_token()}"})
        if status in (401, 403):
            raise GraphError("Microsoft refused access to your chats (Chat.Read). Your organisation may require admin "
                             "approval for this permission. Use the export-file or pasted-chat route instead.")
        if status == 429:
            raise GraphError("Microsoft asked us to slow down. Try again in a minute.")
        if status != 200:
            raise GraphError(f"Microsoft answered {status}: {d.get('error', {}).get('message', '') if isinstance(d.get('error'), dict) else ''}")
        return d

    def list_chats(self, max_chats=20):
        url, out = f"{GRAPH}/me/chats?$expand=members&$top={min(max_chats, 50)}", []
        while url and len(out) < max_chats:
            d = self._get(url)
            out += d.get("value", [])
            url = d.get("@odata.nextLink")
        return out[:max_chats]

    def list_messages(self, chat_id, max_messages=50):
        url, out = f"{GRAPH}/me/chats/{urllib.parse.quote(chat_id, safe='')}/messages?$top={min(max_messages, 50)}", []
        while url and len(out) < max_messages:
            d = self._get(url)
            out += d.get("value", [])
            url = d.get("@odata.nextLink")
        return out[:max_messages]

    def sync(self, export_dir, max_chats=20, messages_per_chat=50):
        """Write one JSON file per chat into export_dir. A chat always uses the same file name, so files are replaced, not piled up."""
        export_dir = Path(export_dir)
        export_dir.mkdir(parents=True, exist_ok=True)
        chats, total = self.list_chats(max_chats), 0
        for chat in chats:
            msgs = self.list_messages(chat["id"], messages_per_chat)
            total += len(msgs)
            name = hashlib.sha1(chat["id"].encode()).hexdigest()[:16] + ".json"
            data = {"exported_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "chat": chat, "messages": msgs}
            (export_dir / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return {"chats_saved": len(chats), "messages_saved": total, "folder": str(export_dir)}


def main(argv):
    g = TeamsGraph()
    try:
        if argv[:1] == ["login"]:
            info = g.start_login()
            print(info["message"])
            while not g.finish_login():
                time.sleep(max(2, g._load().get("pending", {}).get("interval", 5)))
            print("Signed in. Now run: python leave_assistant/teams_graph.py sync")
        elif argv[:1] == ["sync"]:
            print(json.dumps(g.sync(os.environ.get("TEAMS_EXPORT_DIR") or ROOT / "exports"), indent=1))
        else:
            print(__doc__)
    except GraphError as e:
        sys.exit(f"Error: {e}")


if __name__ == "__main__":
    main(sys.argv[1:])