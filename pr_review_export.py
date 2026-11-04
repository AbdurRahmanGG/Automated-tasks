#!/usr/bin/env python3
"""Export the review history of meAppTest PRs (326 → newest) to .claude-review/PR-<n>.md.

Read-only on GitHub: uses `gh api graphql` with gh's own sign-in. A file is rewritten
only when its content changed. Run by launchd at 09:00 and 13:00.
"""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

GH = "/opt/homebrew/bin/gh"
OWNER, REPO = "gg-engineering", "meAppTest"
FIRST_PR = 326
ME = "AbdurRahmanGG"
OUT_DIR = "/Users/abdurrahman/GG Project/meAppTest/.claude-review"

PR_QUERY = """
query($owner:String!, $repo:String!, $num:Int!, $reviews:String, $threads:String, $comments:String, $commits:String, $files:String) {
  repository(owner:$owner, name:$repo) {
    pullRequest(number:$num) {
      number title state url createdAt mergedAt closedAt
      author { login } mergedBy { login }
      headRefName baseRefName changedFiles additions deletions
      reviewRequests(first:50) { nodes { requestedReviewer { ... on User { login } ... on Team { name } } } }
      reviews(first:100, after:$reviews) {
        pageInfo { hasNextPage endCursor }
        nodes { author { login } state submittedAt body url }
      }
      reviewThreads(first:100, after:$threads) {
        pageInfo { hasNextPage endCursor }
        nodes {
          isResolved isOutdated path line originalLine
          comments(first:100) { nodes { author { login } body createdAt url } }
        }
      }
      comments(first:100, after:$comments) {
        pageInfo { hasNextPage endCursor }
        nodes { author { login } body createdAt url }
      }
      commits(first:100, after:$commits) {
        pageInfo { hasNextPage endCursor }
        nodes { commit { oid committedDate messageHeadline } }
      }
      files(first:100, after:$files) {
        pageInfo { hasNextPage endCursor }
        nodes { path additions deletions }
      }
      lastCommit: commits(last:1) {
        nodes { commit { statusCheckRollup { contexts(first:50) { nodes {
          ... on CheckRun { name conclusion status }
          ... on StatusContext { context state }
        } } } } }
      }
    }
  }
}
"""

PAGED = ["reviews", "reviewThreads", "comments", "commits", "files"]
CURSOR_VAR = {"reviews": "reviews", "reviewThreads": "threads", "comments": "comments",
              "commits": "commits", "files": "files"}


def gh_json(args):
    out = subprocess.run([GH] + args, capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def graphql(num, cursors):
    args = ["api", "graphql", "-f", f"query={PR_QUERY}",
            "-F", f"owner={OWNER}", "-F", f"repo={REPO}", "-F", f"num={num}"]
    for var, cur in cursors.items():
        args += ["-f", f"{var}={cur}"]
    return gh_json(args)["data"]["repository"]["pullRequest"]


def fetch_pr(num):
    """One PR with every paged connection fully read."""
    pr = graphql(num, {})
    if pr is None:
        return None
    for conn in PAGED:
        page = pr[conn]
        while page["pageInfo"]["hasNextPage"]:
            page = graphql(num, {CURSOR_VAR[conn]: page["pageInfo"]["endCursor"]})[conn]
            pr[conn]["nodes"] += page["nodes"]
    return pr


def latest_pr_number():
    rows = gh_json(["pr", "list", "-R", f"{OWNER}/{REPO}", "--state", "all",
                    "--limit", "1", "--json", "number"])
    return rows[0]["number"]


def who(node):
    login = (node.get("author") or {}).get("login") or "ghost"
    return f"**{login}** (me)" if login == ME else f"**{login}**"


def ts(iso):
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%d %H:%M UTC") if iso else ""


def day(iso):
    return iso[:10] if iso else ""


def quote(body):
    body = (body or "").strip()
    if not body:
        return "> _(no text)_"
    return "\n".join("> " + line if line else "> " for line in body.splitlines())


def render(pr):
    num = pr["number"]
    reviews = pr["reviews"]["nodes"]
    threads = pr["reviewThreads"]["nodes"]
    comments = pr["comments"]["nodes"]
    out = [f"# PR {num} — {pr['title']}", ""]

    state = pr["state"]
    if state == "MERGED":
        by = f" by {pr['mergedBy']['login']}" if pr.get("mergedBy") else ""
        state += f" (merged {day(pr['mergedAt'])}{by})"
    elif state == "CLOSED":
        state += f" (closed {day(pr['closedAt'])})"
    out += [
        f"- **State:** {state}",
        f"- **Author:** {(pr.get('author') or {}).get('login', 'ghost')}",
        f"- **Branch:** `{pr['headRefName']}` → `{pr['baseRefName']}`",
        f"- **Created:** {day(pr['createdAt'])}",
        f"- **Size:** {pr['changedFiles']} files, +{pr['additions']} / −{pr['deletions']}",
        f"- **Link:** {pr['url']}",
        "",
    ]

    latest = {}
    for r in reviews:
        if r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[(r.get("author") or {}).get("login")] = r["state"]
    approved = sorted(k for k, v in latest.items() if v == "APPROVED")
    changes = sorted(k for k, v in latest.items() if v == "CHANGES_REQUESTED")
    requested = [n["requestedReviewer"].get("login") or n["requestedReviewer"].get("name")
                 for n in pr["reviewRequests"]["nodes"] if n.get("requestedReviewer")]
    unresolved = sum(1 for t in threads if not t["isResolved"])
    out += [
        "## Summary", "",
        f"- **Approved by:** {', '.join(approved) or 'nobody'}",
        f"- **Changes requested (latest review):** {', '.join(changes) or 'none outstanding'}",
        f"- **Review still requested from:** {', '.join(requested) or 'nobody'}",
        f"- **Inline threads:** {len(threads)} ({unresolved} unresolved)",
        f"- **Conversation comments:** {len(comments)}",
        "",
        "## Reviews", "",
    ]
    if not reviews:
        out += ["_No reviews._", ""]
    for r in reviews:
        out += [f"### {who(r)} — {r['state']} — {ts(r['submittedAt'])}", "", quote(r["body"]), ""]

    out += ["## Requested changes", ""]
    cr = [r for r in reviews if r["state"] == "CHANGES_REQUESTED"]
    if not cr:
        out += ["_No review requested changes._", ""]
    else:
        for r in cr:
            out.append(f"- {who(r)} · {ts(r['submittedAt'])} · [link]({r['url']})")
        out += ["", "_The inline threads below carry the detail of each request._", ""]

    out += ["## Inline review threads", ""]
    if not threads:
        out += ["_No inline review comments._", ""]
    for i, t in enumerate(threads, 1):
        line = t.get("line") or t.get("originalLine")
        where = f"`{t['path']}:{line}`" if line else f"`{t['path']}`"
        flags = ["resolved" if t["isResolved"] else "**unresolved**"]
        if t["isOutdated"]:
            flags.append("outdated")
        out += [f"### Thread {i} — {where} — {', '.join(flags)}", ""]
        for j, c in enumerate(t["comments"]["nodes"]):
            arrow = "" if j == 0 else "↳ "
            out += [f"{arrow}{who(c)} · {ts(c['createdAt'])} · [link]({c['url']})", "", quote(c["body"]), ""]

    out += ["## Conversation comments", ""]
    if not comments:
        out += ["_No conversation comments._", ""]
    for c in comments:
        out += [f"### {who(c)} — {ts(c['createdAt'])} · [link]({c['url']})", "", quote(c["body"]), ""]

    out += ["## Commits", ""]
    for n in pr["commits"]["nodes"]:
        c = n["commit"]
        head = c["messageHeadline"]
        head = head if len(head) <= 70 else head[:69] + "…"
        out.append(f"- `{c['oid'][:8]}` {day(c['committedDate'])} — {head}")
    out += ["", "## Files changed", ""]
    for f in pr["files"]["nodes"]:
        out.append(f"- `{f['path']}` (+{f['additions']} / −{f['deletions']})")

    last = pr["lastCommit"]["nodes"]
    rollup = last[0]["commit"]["statusCheckRollup"] if last else None
    if rollup:
        out += ["", "## CI checks", ""]
        for c in rollup["contexts"]["nodes"]:
            name = c.get("name") or c.get("context")
            result = c.get("conclusion") or c.get("state") or c.get("status") or "pending"
            out.append(f"- {name} — {result.lower()}")
    return "\n".join(out).rstrip() + "\n"


def write_if_changed(path, text):
    if os.path.exists(path) and open(path, encoding="utf-8").read() == text:
        return False
    fd, tmp = tempfile.mkstemp(dir=OUT_DIR, prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return True


def export(num):
    try:
        pr = fetch_pr(num)
    except subprocess.CalledProcessError as e:
        return num, f"error: {e.stderr.strip()[:200]}"
    if pr is None:
        return num, "missing (an issue number, not a PR)"
    changed = write_if_changed(os.path.join(OUT_DIR, f"PR-{num}.md"), render(pr))
    return num, "updated" if changed else "unchanged"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    last = latest_pr_number()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(export, range(FIRST_PR, last + 1)))
    counts = {}
    for _, status in results:
        key = status.split(":")[0].split(" ")[0]
        counts[key] = counts.get(key, 0) + 1
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    print(f"[{stamp}] PRs {FIRST_PR}–{last}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for num, status in results:
        if status not in ("updated", "unchanged"):
            print(f"  PR {num}: {status}")
    return 1 if counts.get("error") else 0


if __name__ == "__main__":
    sys.exit(main())
