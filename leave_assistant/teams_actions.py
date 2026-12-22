"""Optional action executor for Teams Assistant.

When TEAMS_ASSISTANT_ACTION_URL is configured, action tools POST to that URL.
A Power Automate HTTP flow or another approved action service may perform the
operation.  This module deliberately does not assume Graph credentials or UI
automation.
"""
import json
import os
import urllib.request
import urllib.parse


def execute(action):
    url = os.environ.get("TEAMS_ASSISTANT_ACTION_URL", "").strip()
    if not url:
        return {
            "executed": False,
            "error": "ACTION_EXECUTOR_NOT_CONFIGURED",
            "message": "Set TEAMS_ASSISTANT_ACTION_URL to an approved action-flow endpoint.",
        }
    parsed_url = urllib.parse.urlparse(url)
    if parsed_url.scheme.lower() != "https" or not parsed_url.hostname:
        return {
            "executed": False,
            "error": "ACTION_EXECUTOR_INSECURE_URL",
            "message": "TEAMS_ASSISTANT_ACTION_URL must be an absolute HTTPS URL.",
        }

    token = os.environ.get("TEAMS_ASSISTANT_ACTION_TOKEN", "").strip()
    data = json.dumps(action, ensure_ascii=True).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
            status = response.status
    except Exception as e:
        return {
            "executed": False,
            "error": "ACTION_EXECUTOR_FAILED",
            "message": f"{e.__class__.__name__}: {e}",
        }

    try:
        parsed = json.loads(body) if body else {}
    except ValueError:
        parsed = {"body": body}
    return {
        "executed": 200 <= status < 300,
        "status": status,
        "response": parsed,
    }
