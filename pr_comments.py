#!/usr/bin/env python3
"""Poll for new comments and approvals on open PRs and notify Slack channel."""
import json
import os
import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
SLACK_TOKEN = os.getenv("SLACK_BOT_TOKEN")
SLACK_CHANNEL = "C0BCCT7K64V"
GITHUB_USER = "AbdurRahmanGG"
STATE_FILE = os.path.join(os.path.dirname(__file__), ".pr_comments_state.json")

GH_HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json",
}


def load_state():
    if os.path.exists(STATE_FILE):
        return json.load(open(STATE_FILE))
    return {}


def save_state(state):
    json.dump(state, open(STATE_FILE, "w"), indent=2)


def fetch_open_prs():
    resp = requests.get(
        "https://api.github.com/search/issues",
        headers=GH_HEADERS,
        params={"q": f"is:pr is:open author:{GITHUB_USER}", "per_page": 50},
    )
    resp.raise_for_status()
    return resp.json().get("items", [])


def fetch_pr_comments(owner, repo, pr_number):
    resp = requests.get(
        f"https://api.github.com/repos/{owner}/{repo}/issues/{pr_number}/comments",
        headers=GH_HEADERS,
        params={"per_page": 100},
    )
    resp.raise_for_status()
    return resp.json()


def fetch_pr_review_comments(owner, repo, pr_number):
    resp = requests.get(
        f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/comments",
        headers=GH_HEADERS,
        params={"per_page": 100},
    )
    resp.raise_for_status()
    return resp.json()


def fetch_pr_reviews(owner, repo, pr_number):
    resp = requests.get(
        f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/reviews",
        headers=GH_HEADERS,
        params={"per_page": 100},
    )
    resp.raise_for_status()
    return resp.json()


def post_slack(text):
    resp = requests.post(
        "https://slack.com/api/chat.postMessage",
        headers={"Authorization": f"Bearer {SLACK_TOKEN}", "Content-Type": "application/json"},
        json={"channel": SLACK_CHANNEL, "text": text},
    )
    data = resp.json()
    if not data.get("ok"):
        print(f"Slack error: {data.get('error')}")


def parse_repo(pr):
    url = pr["repository_url"]
    parts = url.rstrip("/").split("/")
    return parts[-2], parts[-1]


def main():
    state = load_state()
    prs = fetch_open_prs()

    for pr in prs:
        pr_number = pr["number"]
        pr_title = pr["title"]
        pr_url = pr["html_url"]
        owner, repo = parse_repo(pr)
        pr_key = f"{owner}/{repo}#{pr_number}"

        seen_ids = set(state.get(pr_key, []))
        new_seen = set(seen_ids)

        # General comments
        for comment in fetch_pr_comments(owner, repo, pr_number):
            cid = str(comment["id"])
            if cid not in seen_ids and comment["user"]["login"] != GITHUB_USER:
                post_slack(
                    f"*New comment on your PR* — <{pr_url}|{pr_key}: {pr_title}>\n"
                    f"*{comment['user']['login']}:* {comment['body'][:300]}\n"
                    f"<{comment['html_url']}|View comment>"
                )
            new_seen.add(cid)

        # Inline review comments
        for comment in fetch_pr_review_comments(owner, repo, pr_number):
            cid = str(comment["id"])
            if cid not in seen_ids and comment["user"]["login"] != GITHUB_USER:
                post_slack(
                    f"*New review comment on your PR* — <{pr_url}|{pr_key}: {pr_title}>\n"
                    f"*{comment['user']['login']}:* {comment['body'][:300]}\n"
                    f"<{comment['html_url']}|View comment>"
                )
            new_seen.add(cid)

        # Reviews (approved, changes requested, commented with body)
        for review in fetch_pr_reviews(owner, repo, pr_number):
            rid = str(review["id"])
            if rid not in seen_ids and review["user"]["login"] != GITHUB_USER and review.get("body", "").strip():
                review_state = review["state"]
                if review_state == "APPROVED":
                    label = ":white_check_mark: *PR Approved!*"
                elif review_state == "CHANGES_REQUESTED":
                    label = ":x: *Changes Requested*"
                else:
                    label = ":speech_balloon: *New Review*"
                post_slack(
                    f"{label} — <{pr_url}|{pr_key}: {pr_title}>\n"
                    f"*{review['user']['login']}:* {review['body'][:300]}\n"
                    f"<{review['html_url']}|View review>"
                )
            new_seen.add(rid)

        state[pr_key] = list(new_seen)

    save_state(state)


if __name__ == "__main__":
    main()
