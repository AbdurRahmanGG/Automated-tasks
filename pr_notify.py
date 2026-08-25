#!/usr/bin/env python3
"""Fetch open PRs for AbdurRahmanGG and post them to Slack as ONE message.

    python3 pr_notify.py                 # -> default target (see PR_NOTIFY_TARGET)
    python3 pr_notify.py U02P1KDK7B4     # -> DM Kesavan
    python3 pr_notify.py C0847BTJPQT     # -> the team channel

**One message, never one per PR.** Every open PR goes under a single header as a bullet list —
a separate message per PR buries the channel and reads as spam.

A Slack user id in `channel` sends a DM; a channel id posts to the channel. Known targets:
    U02P1KDK7B4  Kesavan
    U02P1KDG55G  Rengadevi
    U03EJMPC2UA  Kiruthikayini
    C0847BTJPQT  #gg_india_tech_meapp
"""
import os
import sys
import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
SLACK_TOKEN = os.getenv("SLACK_USER_TOKEN")
# Override without editing the file: PR_NOTIFY_TARGET=U02P1KDK7B4 python3 pr_notify.py
SLACK_TARGET = os.getenv("PR_NOTIFY_TARGET", "C0847BTJPQT")
GITHUB_USER = "AbdurRahmanGG"
HEADER = "Please review this PR"


def fetch_open_prs():
    resp = requests.get(
        "https://api.github.com/search/issues",
        headers={"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"},
        params={"q": f"is:pr is:open author:{GITHUB_USER}", "per_page": 50},
    )
    resp.raise_for_status()
    return resp.json().get("items", [])


def post_slack(text, target):
    resp = requests.post(
        "https://slack.com/api/chat.postMessage",
        headers={"Authorization": f"Bearer {SLACK_TOKEN}", "Content-Type": "application/json"},
        json={"channel": target, "text": text, "unfurl_links": False, "unfurl_media": False},
    )
    data = resp.json()
    if not data.get("ok"):
        print(f"Slack error: {data.get('error')}", file=sys.stderr)
        sys.exit(1)
    print(f"Posted {data['ts']} to {target}")


def build_message(prs):
    """One header, then one bullet per PR. Newest first, so the list reads top-down."""
    lines = [HEADER, ""]
    for pr in sorted(prs, key=lambda p: p["number"], reverse=True):
        # mrkdwn link so the row shows the short path, not the full URL
        url = pr["html_url"]
        short = url.replace("https://", "")
        lines.append(f"• <{url}|{short}> - {pr['title']}")
    return "\n".join(lines)


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else SLACK_TARGET
    prs = fetch_open_prs()
    if not prs:
        print("No open PRs today.")
        return

    post_slack(build_message(prs), target)


if __name__ == "__main__":
    main()
