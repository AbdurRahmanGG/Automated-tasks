#!/usr/bin/env python3
"""Slack side of the daily standup.

Jira fetching lives in the /standup command itself, via the Atlassian MCP — this script no longer
talks to Jira, so .env needs only SLACK_USER_TOKEN.

Slack stays on the Web API because neither Slack MCP can edit an existing message, and the evening
flow edits the morning message in place (chat.update).

    python3 standup.py post   "<message>" ['{"foreground":[...],"background":[...],"pending":[...]}']
    python3 standup.py update "<message>"

`post` replies to the standing standup thread with reply_broadcast, then records slack_ts in state.
`update` edits that message in place. Both read the thread coordinates from .standup_state.json and
never overwrite the standup_* keys.
"""
import json
import os
import sys
import datetime
import requests
from dotenv import load_dotenv

# Anchored on __file__, not cwd — /standup runs from any directory.
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

SLACK_TOKEN = os.getenv("SLACK_USER_TOKEN")
STATE_FILE = os.path.join(os.path.dirname(__file__), ".standup_state.json")


def _require_token():
    if not SLACK_TOKEN:
        sys.exit(
            "SLACK_USER_TOKEN missing. Expected it in "
            f"{os.path.join(os.path.dirname(__file__), '.env')}"
        )


def load_state():
    try:
        with open(STATE_FILE) as fh:
            return json.load(fh)
    except FileNotFoundError:
        sys.exit(f"No state file at {STATE_FILE} — cannot find the standup thread to post into.")


def save_state(state):
    with open(STATE_FILE, "w") as fh:
        json.dump(state, fh, indent=2)


def _slack(method, payload):
    resp = requests.post(
        f"https://slack.com/api/{method}",
        headers={
            "Authorization": f"Bearer {SLACK_TOKEN}",
            "Content-Type": "application/json; charset=utf-8",
        },
        json=payload,
    )
    data = resp.json()
    if not data.get("ok"):
        sys.exit(f"Slack {method} failed: {data.get('error')}")
    return data


def post(text, buckets=None):
    """Reply to the standing standup thread, broadcast to channel, and record the new ts."""
    _require_token()
    state = load_state()
    channel = state.get("standup_channel")
    thread_ts = state.get("standup_thread_ts")
    if not channel or not thread_ts:
        sys.exit("standup_channel / standup_thread_ts missing from state — cannot target the thread.")

    data = _slack(
        "chat.postMessage",
        {
            "channel": channel,
            "thread_ts": thread_ts,
            "reply_broadcast": True,
            "text": text,
            "unfurl_links": False,
            "unfurl_media": False,
        },
    )

    state.update(
        {
            "date": datetime.date.today().isoformat(),
            "slack_ts": data["ts"],
            "slack_channel": data["channel"],
        }
    )
    if buckets:
        parsed = json.loads(buckets)
        for key in ("foreground", "background", "pending"):
            state[key] = parsed.get(key, [])
    save_state(state)

    print(json.dumps({"ok": True, "ts": data["ts"], "channel": data["channel"]}))


def update(text):
    """Edit the morning message in place — no new reply."""
    _require_token()
    state = load_state()
    ts = state.get("slack_ts")
    if not ts:
        sys.exit("No slack_ts in state — run the morning post first, or there is nothing to edit.")
    channel = state.get("slack_channel") or state.get("standup_channel")

    data = _slack("chat.update", {"channel": channel, "ts": ts, "text": text})
    print(json.dumps({"ok": True, "ts": data["ts"]}))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "post" and len(sys.argv) > 2:
        post(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif cmd in ("update", "evening") and len(sys.argv) > 2:
        update(sys.argv[2])
    else:
        sys.exit(__doc__)
