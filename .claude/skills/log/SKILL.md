---
name: log
description: Log work time to a Jira issue with a short, plain-language (non-technical) worklog description. Use when the user types /log with a duration — e.g. "/log 2h", "/log 30m MOB-1592", "/log 1h MOB-2118 finished the BLE batch". Builds the description from the current session's work, else from the task's notes file on this laptop, else from the Jira title/description plus any text the user typed. Always previews and asks for approval before posting.
---

# /log

Add a **worklog** to a Jira issue — the time, plus a short note in **plain, non-technical language**
describing what was done.

Invocation: `/log <time> [JIRA-ID] [free text]`

```
/log 2h                                    # issue + work from this session's context
/log 30m MOB-1592                          # issue named; work read from its notes file
/log 1h 30m MOB-2118                       # multi-unit time
/log 1h MOB-2052 addressed the PR comments # free text steers the description
```

Time accepts Jira's own format: `30m`, `2h`, `1h 30m`, `1d`. Pass it through verbatim — do not
convert it.

> Runs from any directory. Never rely on the shell's cwd; use the absolute paths below.

---

## Step 1 — Resolve the issue

In order:

1. **Explicit id in the command** (`MOB-1592`, `FW-652`, `MA-3276`) — always wins.
2. **The issue this session has been working on** — only if it is unambiguous. If the session
   touched several, list them and ask which.
3. **The current branch name** — many branches here are named `MOB-1592-...`. Only use this if the
   cwd is a git repo and the branch yields exactly one id.

If none of these produce a single confident id, **stop and ask**. Never guess an issue key — a
worklog on the wrong ticket is annoying to unpick (Jira keeps no delete trail the team will notice).

---

## Step 2 — Gather what was actually done

Three sources, in priority order. Use the **first** one that yields real content; fall through only
when it is empty.

### Source A — this session's context

If the conversation already contains the work (we ran the tests, wrote the specs, fixed the bug),
summarize **that**. This is the best source because it reflects what really happened, not what was
planned. Prefer it over the notes file even when a notes file exists.

### Source B — the task's notes file on this laptop

When an id was given and the session has no relevant work, look for a markdown file about that task.
Search these roots **in priority order**, filename match first:

```sh
ID=MOB-1592                                              # the resolved key
SQ=$(printf '%s' "$ID" | tr 'A-Z' 'a-z' | tr -d '-')     # -> mob1592 (memory-file naming)

for root in \
  "$HOME/.claude/projects"/*/memory \
  "$HOME/GG Project/meAppTest/docs" \
  "$HOME/GG Project/meAppTest/zephyr-testcases" \
  "$HOME/GG Project/meApp/docs" \
  "$HOME/GG Project/meApp/docs/plans" \
  "$HOME/GG Project/meApp/iOS/docs" \
  "$HOME/Desktop" ; do
  [ -d "$root" ] || continue
  find "$root" -maxdepth 2 -type f -iname '*.md' \
       \( -iname "*$ID*" -o -iname "*$SQ*" \) 2>/dev/null
done
```

If the filename search finds nothing, retry by **content** over the same roots:

```sh
grep -rl --include='*.md' -i "$ID" "$HOME/.claude/projects"/*/memory \
  "$HOME/GG Project/meAppTest/docs" "$HOME/GG Project/meAppTest/zephyr-testcases" \
  "$HOME/GG Project/meApp/docs" "$HOME/GG Project/meApp/iOS/docs" "$HOME/Desktop" 2>/dev/null
```

Root 1 is the richest — `~/.claude/projects/*/memory/` holds ~30 files already named per task
(`project_mob1353_r4_scale_batch4.md`, `project_mob2118_a6_ble_batch4.md`, …), each a written record
of how that task went.

- **One match** → read it and summarize.
- **Several matches** → show the paths and ask which to use. Do not silently merge them.
- **No match** → fall through to Source C.

### Source C — Jira + the user's text

Fetch the issue and combine it with whatever free text was typed on the command line:

```
mcp__claude_ai_Atlassian__getJiraIssue
  cloudId: greatergoods.atlassian.net
  issueIdOrKey: <ID>
  fields: ["summary", "description", "status"]
  responseContentFormat: "markdown"
```

The user's free text is the **stronger** signal here — the Jira title says what the task *is*, the
typed text says what was *done*. Lean on the text and use the title only for context.

If all three sources are thin, say so and ask what to write. **Never invent work.** A worklog is a
record; padding it with plausible-sounding activity makes it a false one.

---

## Step 3 — Write the description, plain and non-technical

The audience is a manager skimming a worklog list — not an engineer reading a PR.

**Rules**
- **1–3 sentences**, or a few short lines. Longer than that is the wrong format.
- Say **what was done**, **on what**, and **how it went**. Plain past tense.
- Numbers are welcome and are *not* "technical" — how many test cases, which platforms, how many
  passed, how many bugs raised.
- **No code identifiers**: no file names, class names, method names, selectors, flags, or API names.
- **No process jargon** unless the process *is* the work. "Raised the PR" is fine; "rebased onto
  develop and force-pushed" is not.
- **No filler and no sign-offs** — no "sharing for visibility", no "let me know if anything else is
  needed". End on the last fact.

**Examples**

| ✗ Too technical | ✓ Plain |
|---|---|
| Refactored the tile-count helper to poll until two consecutive reads agree, fixing the `$$` over-count race; added 7 `expectedRed()` wrappers. | Automated 22 test cases for the A3 BLE scale. 15 passed; 7 failed because the written steps describe the iOS screens rather than Android — flagged those for review. |
| Resolved PR review comments: replaced `toBeDisplayed()` with `isInViewport`, removed the phantom Allure binder, re-ran the suite. | Addressed the review comments on the R4 scale test cases and re-ran everything to confirm it still passes. |
| Executed partner validation scripts against 0696 firmware over BLE on iOS, captured 15 defects. | Ran the iOS validation tests for the 0696 blood pressure cuff and raised 15 issues found during testing. |

---

## Step 4 — Preview and get approval — MANDATORY

Show the exact worklog before writing anything:

```
Issue:       MOB-1592 — Automate A3 BLE Scale Test Cases — Batch 3 of 3
Time spent:  4h
Description:
  Automated 22 test cases for the A3 BLE scale. 15 passed; 7 failed because the
  written steps describe the iOS screens rather than Android — flagged those for
  review.
Source:      notes file — ~/.claude/projects/.../discovery_mob1592_a3ble_batch3_android_blocker.md
```

Always name the **Source** line so it's obvious where the wording came from and whether it's
trustworthy.

Then ask: **"Post this worklog? (yes / edit / no)"**

- `edit` → take the user's rewrite and re-preview.
- Never post without an explicit yes. This holds even if the user seems in a hurry — it is the one
  rule this command does not bend.

**Double-log guard.** Before previewing, check whether this issue already has a worklog from today:

```
mcp__claude_ai_Atlassian__getJiraIssue
  cloudId: greatergoods.atlassian.net
  issueIdOrKey: <ID>
  fields: ["worklog"]
```

If one exists, say so in the preview (`⚠ Already logged today: 2h at 11:04`) and let the user decide.
Several tasks have been double-logged before; a one-line warning is cheap.

---

## Step 5 — Post

```
mcp__claude_ai_Atlassian__addWorklogToJiraIssue
  cloudId:        greatergoods.atlassian.net
  issueIdOrKey:   <ID>
  timeSpent:      <time, verbatim>
  commentBody:    <the approved description>
  contentFormat:  "markdown"
```

The Atlassian MCP is OAuth-connected as **Abdur** (`abdurrahman@greatergoods.com`), so the worklog
author is correct. No `.env` token is needed.

To book against an earlier day, add `started` as ISO 8601, e.g.
`started: "2026-08-05T09:00:00.000+0000"`. Omit it to book now.

Confirm with the issue key, the time, and a link:
`Logged 4h to MOB-1592 — https://greatergoods.atlassian.net/browse/MOB-1592`

---

## Boundaries

- **Worklog only.** The note goes in the worklog's own description — do **not** also add an issue
  comment. Only comment if explicitly asked.
- **Do not transition the ticket, and do not offer to.** If the user's message asks for it
  (`/log 2h MOB-1592 and move it to done`), do it after the worklog, following the workflow chain
  with no skipping: In Progress → In Review → In QA → Done. Reaching Done from In Review is two
  hops: transition `5` (Hand off to QA), then transition `6` (Mark as Done). Otherwise the ticket's
  status is not this command's business.
- **No @mentions.** Plain markdown is enough. (Real @mention tags would require ADF — not used here.)
- **One issue per invocation.** For several tickets, run `/log` several times.
