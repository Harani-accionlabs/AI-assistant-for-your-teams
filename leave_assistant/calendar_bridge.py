"""Sends 'block my calendar' requests to the Power Automate flow, with guard rails.

Guard rails (the server enforces them, not the LLM):
  - dates are validated (ISO, end >= start, at most MAX_DAYS long); show_as is one of SHOW_AS
  - nothing is sent until the caller passes confirm=True (preview first)
  - the same request is never sent twice (fingerprint log)
  - webhook URL configured -> POSTed to the flow's Teams webhook trigger
  - otherwise the request is written as a JSON file into the outbox folder. When that folder is a synced
    OneDrive folder, a flow with the trigger "When a file is created" picks it up (no HTTP, no premium).
  - the "already sent" log lives in log_path, never in the synced folder
"""
import datetime
import hashlib
import json
import pathlib

import os
import subprocess
import sys
import urllib.error
import urllib.request

MAX_DAYS = 60
SHOW_AS = ("oof", "busy", "free", "tentative", "workingElsewhere")  # oof = Out of office


def _post(url, payload):
    """POST JSON with the standard library. Returns (http_status, error_text)."""
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, None
    except urllib.error.HTTPError as e:
        return e.code, None
    except (urllib.error.URLError, OSError) as e:
        return None, e.__class__.__name__


_BUSY = {"oof": "OOF", "busy": "BUSY", "free": "FREE", "tentative": "TENTATIVE", "workingElsewhere": "WORKINGELSEWHERE"}


def _ics(payload, d1, d2):
    """An all-day calendar file. Double-click it and Outlook adds the event: no flow, no account setup."""
    nxt = d2 + datetime.timedelta(days=1)  # all-day events end on the following day
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//teams-assistant//EN", "BEGIN:VEVENT",
             f"UID:{payload['request_id']}@teams-assistant", f"DTSTAMP:{stamp}",
             f"DTSTART;VALUE=DATE:{d1:%Y%m%d}", f"DTEND;VALUE=DATE:{nxt:%Y%m%d}",
             f"SUMMARY:{payload['label']}", f"TRANSP:{'TRANSPARENT' if payload['show_as'] == 'free' else 'OPAQUE'}",
             f"X-MICROSOFT-CDO-BUSYSTATUS:{_BUSY[payload['show_as']]}", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"


_OL_BUSY = {"free": 0, "tentative": 1, "busy": 2, "oof": 3, "workingElsewhere": 4}   # Outlook's BusyStatus values
_PS_OUTLOOK = ("$ErrorActionPreference='Stop'; $ol = New-Object -ComObject Outlook.Application; $a = $ol.CreateItem(1); "
               "$c=[Globalization.CultureInfo]::InvariantCulture; $a.Subject=$env:BLOCK_SUBJECT; $a.AllDayEvent=$true; "
               "$a.Start=[datetime]::ParseExact($env:BLOCK_START,'yyyy-MM-dd',$c); "
               "$a.End=[datetime]::ParseExact($env:BLOCK_END,'yyyy-MM-dd',$c); "
               "$a.BusyStatus=[int]$env:BLOCK_BUSY; $a.ReminderSet=$false; $a.Save()")


def _outlook(payload, d1, d2):
    """Create the event in the Outlook desktop app on this PC (Windows, classic Outlook). No flow, no account setup.
    Returns (True, None) or (False, reason). Values travel as environment variables, never inside the command."""
    if sys.platform != "win32":
        return False, "Outlook direct mode only works on Windows"
    env = {**os.environ, "BLOCK_SUBJECT": payload["label"], "BLOCK_START": d1.isoformat(),
           "BLOCK_END": (d2 + datetime.timedelta(days=1)).isoformat(), "BLOCK_BUSY": str(_OL_BUSY[payload["show_as"]])}
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_OUTLOOK], env=env,
                           capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"could not start PowerShell ({e.__class__.__name__})"
    if r.returncode != 0:
        return False, "classic Outlook could not be controlled (the new Outlook app does not allow it)"
    return True, None


def _card(payload):
    return {"type": "message", "attachments": [{
        "contentType": "application/vnd.microsoft.card.adaptive", "contentUrl": None,
        "content": {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json", "type": "AdaptiveCard",
                    "version": "1.2", "body": [{"type": "TextBlock", "text": json.dumps(payload)}]}}]}


def request_block(start, end, label, confirm, flow_url, outbox, show_as="oof", now=None, queued=False, log_path=None, calendar_mode=""):
    try:
        d1, d2 = datetime.date.fromisoformat(str(start)), datetime.date.fromisoformat(str(end))
    except ValueError:
        return {"status": "error", "error": "Dates must be YYYY-MM-DD."}
    if d2 < d1:
        return {"status": "error", "error": "end_date is before start_date."}
    if show_as not in SHOW_AS:
        return {"status": "error", "error": f"show_as must be one of: {', '.join(SHOW_AS)}."}
    days = (d2 - d1).days + 1
    if days > MAX_DAYS:
        return {"status": "error", "error": f"That is {days} days; the limit is {MAX_DAYS}."}
    label = " ".join(str(label or "Leave").split())[:60] or "Leave"
    fp = hashlib.sha1(f"{d1}|{d2}|{label.lower()}|{show_as}".encode()).hexdigest()[:10]
    outbox = pathlib.Path(outbox)
    log = pathlib.Path(log_path) if log_path else outbox / "sent.json"
    log.parent.mkdir(parents=True, exist_ok=True)
    sent = json.loads(log.read_text()) if log.exists() else {}
    preview = {"start": d1.isoformat(), "end": d2.isoformat(), "days": days, "label": label, "show_as": show_as, "request_id": fp}
    if fp in sent:
        return {"status": "already_sent", "request": preview, "sent_at": sent[fp]}
    if not confirm:
        return {"status": "needs_confirmation", "request": preview,
                "next_step": "Show this to the user. Only after they agree, call again with confirm=true."}
    now = (now or datetime.datetime.now(datetime.timezone.utc)).isoformat()
    payload = {"action": "block_calendar", **preview, "requested_at": now}
    outbox.mkdir(parents=True, exist_ok=True)
    if flow_url:
        status, err = _post(flow_url, _card(payload))
        if err:
            return {"status": "error", "error": f"Could not reach the flow: {err}"}
        if status is None or not 200 <= status < 300:
            return {"status": "error", "error": f"The flow endpoint answered HTTP {status}.", "request": preview}
        mode, note = "sent_to_flow", f"Flow accepted the request (HTTP {status}). Confirmation arrives in Teams."
    else:
        fallback_reason = None
        if calendar_mode == "outlook":
            ok, why = _outlook(payload, d1, d2)
            if ok:
                mode, note = "created_in_outlook", "The event was created in your Outlook calendar on this PC."
                sent[fp] = now
                log.write_text(json.dumps(sent, indent=1))
                return {"status": mode, "request": preview, "note": note}
            fallback_reason = why
        (outbox / f"block_{fp}.json").write_text(json.dumps(payload, indent=1))
        if queued:
            mode, note = "queued_for_flow", ("Command file written to the synced folder. OneDrive uploads it and the flow "
                                             "runs within a minute or two; the result is posted to you in Teams.")
        else:
            with open(outbox / f"block_{fp}.ics", "w", newline="", encoding="utf-8") as fh:
                fh.write(_ics(payload, d1, d2))
            mode, note = "dry_run", (f"Saved block_{fp}.ics and block_{fp}.json in the commands folder. Double-click the "
                                     ".ics to add the event to Outlook, or upload the .json to the MCPCommands folder "
                                     "in OneDrive to let the calendar flow create it.")
            if fallback_reason:
                note = f"Could not create it directly ({fallback_reason}). " + note
    sent[fp] = now
    log.write_text(json.dumps(sent, indent=1))
    return {"status": mode, "request": preview, "note": note}
