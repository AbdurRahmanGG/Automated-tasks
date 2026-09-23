---
description: Compose, preview and post the daily Jira → Slack standup message (morning plan or evening update)
argument-hint: [morning|evening]
---

# /standup

Daily standup message composer. Two modes: `morning` (default) and `evening`.

Mode argument: $ARGUMENTS

**How the two integrations are split:**
- **Jira → Atlassian MCP.** No tokens needed; the MCP is authenticated as Abdur, so
  `currentUser()` resolves to him.
- **Slack → Web API** via `standup.py` (needs only `SLACK_USER_TOKEN` in `.env`). Slack MCP is
  deliberately *not* used: neither Slack MCP can edit an existing message, and evening mode edits
  the morning message in place. Keeping both Slack calls on one path also keeps the mrkdwn
  formatting identical between morning and evening.

> This command runs from any directory — never rely on the shell's cwd. Use the absolute paths below.

---

## Morning — `/standup` or `/standup morning`

**Step 1 — Fetch tickets (Atlassian MCP)**

Call `mcp__claude_ai_Atlassian__searchJiraIssuesUsingJql` with:
- `cloudId`: `greatergoods.atlassian.net`
- `jql`: `assignee = currentUser() AND sprint in openSprints() AND statusCategory != Done ORDER BY created ASC`

> Filter on **`statusCategory`, not status names.** You're assigned across MOB / MA / WG4 / PHASE2 /
> GSB, each with its own workflow, so several distinct status ids share a name — `status NOT IN
> (Done, Closed, Cancelled)` silently failed to exclude MOB-575 (name `Cancelled`, id 11332,
> category `done`) because the bare name resolved to another project's id. `statusCategory != Done`
> catches every done-type status in one clause. Verified: 50 → 43 tickets, keeping all In QA / To Do /
> Testing / In Review / In Progress.
- `fields`: `["summary", "status"]`
- `maxResults`: `50`

Then display the tickets as a numbered list:
```
1. MOB-827 — Test Weight Gurus 5.0.3 Android ... [In Progress]
2. MOB-880 — Test Weight Gurus 5.0.3 iOS Smoke ... [To Do]
...
```

> **Expect this response to overflow and be spilled to a file — that is normal, not an error.** The
> MCP returns every field per issue regardless of `fields` (the `assignee` and `project` objects
> alone are ~1.8 KB each, mostly avatar URLs), so ~44 issues ≈ 225 KB. `responseContentFormat:
> "markdown"` does not help — verified identical size. Do **not** re-request or retry with a smaller
> `maxResults`; just extract from the saved file:
> ```sh
> jq -r '.issues.nodes[] | "\(.key)\t\(.fields.status.name)\t\(.fields.summary)"' <saved-file>
> ```

**Step 2 — Categorize**

Ask the user:
> Which numbers are **Foreground** tasks? (comma-separated, e.g. `1,3,5`)
> Which are **Background**? (e.g. `2,4`)
> Any **Pending** tasks? (optional — press Enter to skip)

**Step 3 — Time estimates**

For each selected ticket (Foreground first, then Background, then Pending), ask:
> `MOB-827` — how long? (e.g. `1h`, `30m`, `2h`)

**Step 4 — Build & preview**

Build the Slack message using **mrkdwn** (not standard markdown). Rules:
- Header — **bold + italic**: `_*Today's Plan — DD Mon YYYY*_`
- Section labels — **bold + italic**: `_*Foreground:*_` / `_*Background:*_` / `_*Pending:*_`
- Each ticket is a **bullet point**, prefixed with `• ` (U+2022 + one space — Slack mrkdwn has no
  list syntax, so the bullet is a literal character; a leading `- ` or `* ` renders as plain text or
  gets eaten by the bold parser):
  `• <https://greatergoods.atlassian.net/browse/KEY|KEY> — Summary — estimate`
- Non-Jira items (no ticket key) are bullets too, just without the link: `• Verify Bug Fixes — 1h`
- **`(In Review)` or `(address)` after a ticket means "Address PR comments"** — prefix the summary
  with `Address PR comments ` and drop the marker itself. `MOB-2313 — User Profile: … (In Review)`
  becomes `• MOB-2313 — Address PR comments User Profile: …`. Go by **what Abdur typed**, not by the
  ticket's Jira status: an unmarked ticket stays plain even if Jira shows it In Review.
- **Never print a status label** (`In Review`, `In Progress`, `To Do`) in the message itself.
- **Strip the case count from a Jira title.** `[Manual] iOS — Landing (2 cases, MA-R346)` becomes
  `[Manual] iOS — Landing (MA-R346)`. The count is noise in a standup; the MA-R cycle key stays.
- Blank line after each section label; blank line between sections. No blank lines *between*
  bullets — they belong to one list.
- Omit Background and Pending sections entirely if none were selected

Example output:
```
_*Today's Plan — 23 Jun 2026*_

_*Foreground:*_

• <https://greatergoods.atlassian.net/browse/MOB-827|MOB-827> — Summary — 1h
• <https://greatergoods.atlassian.net/browse/MOB-880|MOB-880> — Summary — 30m

_*Background:*_

• <https://greatergoods.atlassian.net/browse/MOB-568|MOB-568> — Summary — 8h
```

Show this preview to the user.

**Step 5 — Confirm & post**

Ask: "Post this to Slack? (yes/no)"

If yes, post as a broadcast reply to the standing standup thread. This also records `slack_ts`,
`slack_channel`, `date` and the three buckets in `.standup_state.json`, preserving the `standup_*`
thread coordinates:
```sh
python3 /Users/abdurrahman/Public/Automated-tasks/standup.py post "<message>" \
  '{"foreground":["MOB-827 — Summary — 1h"],"background":[],"pending":[]}'
```
It prints `{"ok": true, "ts": "..."}`. No separate state-writing step is needed.

---

## Evening — `/standup evening`

**Step 1 — Accept updated log**

The user provides a log of their actual work for the day — updated estimates, added/removed tickets.
The log may differ from the morning state (different estimates, new tickets, fewer tickets). Use the
log as-is; do NOT fall back to the saved morning state.

The log format is free-form text like:
```
MOB-827 — Summary — 1h
MOB-880 — Summary — 30m
```

**Step 2 — Build & preview**

Build the same mrkdwn format as morning — bold + italic header and section labels, `• ` bullets for
every task. Summaries should use action verbs (Tested, Automated, Verified, Validated, Executed,
Rectified, etc.) to reflect completed work — different from the morning's Jira titles. No status
labels, just ticket, summary, and time:
```
_*Today's Plan — 23 Jun 2026*_

_*Foreground:*_

• <https://greatergoods.atlassian.net/browse/MOB-827|MOB-827> — Tested Login Flow — 1h
• <https://greatergoods.atlassian.net/browse/MOB-880|MOB-880> — Verified iOS Smoke — 30m

_*Background:*_

• <https://greatergoods.atlassian.net/browse/MOB-568|MOB-568> — Automated My Weight Test Cases — 8h
```

Show preview to the user.

**Step 3 — Confirm & update**

Ask: "Update morning message on Slack? (yes/no)"

If yes, edit the morning message **in place** (do NOT post a new reply). The script reads `slack_ts`
from state itself:
```sh
python3 /Users/abdurrahman/Public/Automated-tasks/standup.py update "<message>"
```
