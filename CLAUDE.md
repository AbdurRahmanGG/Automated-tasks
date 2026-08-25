# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Purpose

This repository is a personal daily task automation workspace. Scripts and tools here are built to automate repetitive workflows for the user.

## Global availability

Everything in this folder is meant to be usable from **any** directory, not just here. That is done
with **symlinks** into `~/.claude/` (same pattern as the `pr-review-skills` repo):

```
~/.claude/commands/standup.md -> <this repo>/.claude/commands/standup.md
```

Because they are symlinks, **editing a file here takes effect immediately** — no sync step.

After **adding or deleting** a command/skill/agent, run:

```sh
./link-global.sh          # link everything new, prune links whose source was deleted
./link-global.sh --dry    # preview, change nothing
```

Then restart Claude Code so it re-scans `~/.claude/`.

Where new things go:

| New item | Path here | Invoked as |
|---|---|---|
| Slash command | `.claude/commands/<name>.md` | `/<name>` |
| Skill | `.claude/skills/<name>/SKILL.md` | `/<name>` |
| Subagent | `.claude/agents/<name>.md` | delegated by name |

> Names are global, so keep them distinctive enough not to collide with a project's own commands.

## Conventions

- Secrets and credentials go in `.env` (already gitignored — never commit them)
- Keep each automation self-contained in its own file or subfolder
- Prefer scripts that are runnable directly (e.g. `python script.py` or `node script.js`) with no hidden global dependencies
- **Never depend on the shell's cwd** — these run from anywhere:
  - Python: `load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))`. A bare `load_dotenv()`
    silently finds no `.env` when invoked from another directory and the script then fails with empty
    tokens. Anchor state files on `os.path.dirname(__file__)` the same way.
  - Command markdown: use absolute paths (`python3 /Users/abdurrahman/Public/Automated-tasks/x.py`),
    never bare `x.py`.
- Anything that posts outward (Slack, Jira) must preview and ask for confirmation before writing

## Integrations: MCP vs REST

**Prefer MCP over `.env` tokens** — fewer secrets on disk. Where that isn't possible, the reason is
recorded here so it isn't re-litigated:

| Need | Use | Why |
|---|---|---|
| Read Jira | `mcp__claude_ai_Atlassian__searchJiraIssuesUsingJql` | MCP is authenticated as Abdur (`abdurrahman@greatergoods.com`), so `currentUser()` resolves to him. No token needed. |
| Send a **new** Slack message | Slack MCP *or* REST | Either works. `mcp__claude_ai_Slack__slack_send_message` supports `thread_ts` + `reply_broadcast`, but converts **standard markdown** — it will not render Slack mrkdwn (`_*bold*_`, `<url\|label>`). |
| **Edit** an existing Slack message | REST `chat.update` + `SLACK_USER_TOKEN` | **No Slack MCP can edit a message.** Checked both: `send_message`, `send_message_draft`, `schedule_message`, `update_canvas` (canvases only), reactions, reads — none edit. This is why `/standup evening` stays on REST. |

Known MCP wart: the Atlassian JQL tool returns **every** field per issue regardless of the `fields`
parameter, so a ~43-issue query is ~225 KB and gets spilled to a file. `responseContentFormat:
"markdown"` does not shrink it. Extract with `jq` rather than retrying.

JQL gotcha: filter on **`statusCategory`, not status names**. Abdur is assigned across MOB / MA /
WG4 / PHASE2 / GSB and several distinct status ids share a name, so `status NOT IN (Done, Closed,
Cancelled)` silently kept MOB-575 (name `Cancelled`, id 11332, category `done`). Use
`statusCategory != Done`.

## Automations

### Daily Standup (`/standup`)

Composes and previews the daily Jira → Slack standup message. Two modes:

- `/standup` or `/standup morning` — fetches your open sprint tickets **via the Atlassian MCP**, asks you to categorize them (Foreground / Background / Pending) and set time estimates, previews, then posts to Slack as a broadcast reply to the standing standup thread.
- `/standup evening` — takes your free-form log of the day's actual work and edits the morning message in place via `chat.update`.

`standup.py` is the **Slack half only** — it no longer touches Jira:

```sh
python3 standup.py post   "<message>" ['{"foreground":[...],"background":[...],"pending":[...]}']
python3 standup.py update "<message>"
```

`post` replies to the standing thread with `reply_broadcast` and records `slack_ts` / `slack_channel`
/ `date` / the buckets in `.standup_state.json`, preserving the `standup_*` thread coordinates.
`update` edits that message in place. Called with no or bad arguments it prints usage and posts
nothing.

Secrets: only `SLACK_USER_TOKEN`. The `JIRA_BASE_URL` / `JIRA_EMAIL` / `JIRA_API_TOKEN` keys in
`.env` are **no longer used by anything in this folder** — safe to delete if nothing outside uses them.

**Dependency:** `pip3 install requests python-dotenv`

### Jira worklog (`/log`)

`/log <time> [JIRA-ID] [free text]` — adds a worklog to a Jira issue with a short, **plain,
non-technical** description. No script; the skill drives the Atlassian MCP directly
(`addWorklogToJiraIssue`, authenticated as Abdur, so the author is correct — no `.env` token).

Where the description comes from, first non-empty wins:

1. **This session's context** — what we actually did, if the conversation contains the work.
2. **The task's notes file** — searched by filename then content across, in order:
   `~/.claude/projects/*/memory/` → `meAppTest/docs/` + `zephyr-testcases/` → `meApp/docs/` +
   `docs/plans/` + `iOS/docs/` → `~/Desktop/`. Ids are matched both as written (`MOB-1921-…md`) and
   squashed (`mob1921` — the memory-file convention).
3. **Jira title/description + whatever text was typed** on the command line.

Boundaries: worklog only — no issue comment, no @mentions, and **it never transitions the ticket or
offers to** unless the invocation explicitly asks. Always previews with a `Source:` line and a
same-day double-log warning, and posts only on an explicit yes.

### Create a worktree (`/worktree`)

`/worktree <branch name>` — creates a meAppTest worktree that actually runs, adds it to the VS Code
workspace, and starts its Jira ticket.

- **Location: `GG Project/meAppTest-worktrees/<folder>` — OUTSIDE the main repo.** They used to sit
  in `meAppTest/.claude/worktrees/`, where git collapsed them into one `?? .claude/worktrees/` entry
  and files edited inside got no per-file git status. Moved out 2026-08-07; don't put them back.
- **Folder name** = feature abbreviation + ticket number (`a3ble-1592`, `r4cp-2275`, `rp-2308`) — a
  judgement call, so it's proposed for approval, not auto-slugged. Branches cut from `develop`.
- **Four symlinks or nothing runs:** `node_modules`, `apps`, `.env`, `config/capabilities.json`
  (that last one is a level down and is the one always forgotten). Absolute, so they survive a move.
- **Workspace:** `~/Desktop/Me-app-test.code-workspace`, folder paths relative to the Desktop.
- **Jira:** the `MOB-\d+` in the branch → In Progress. Transition read by matching `to.name`, never
  by id — on a Task in To Do it's `3`, but on a Bug in Triage `3` means "Move to To Do".
- **After a merge:** `git worktree remove` (never `rm -rf`) + drop the workspace entry.

### Raise an app bug (`/raise-bug`)

`/raise-bug [overrides]` — files a MOB **app** bug found during mobile testing, routed by the
platform it was actually verified on. No script; drives the Atlassian MCP (authenticated as Abdur, so
the reporter is right).

| Platform | Epic | Assignee | Jira accountId | Slack |
|---|---|---|---|---|
| Android | `MOB-557` | Rengadevi V | `61ad4c8f6d002b006b1cc6ad` | `U02P1KDG55G` |
| iOS | `MOB-269` | Kiruthikayini S | `6279725493111000689f9d6b` | `U03EJMPC2UA` |

After the bug is filed and moved to To Do, it **DMs the assignee on Slack** with the key, link and a
one-line description. Sent immediately, no second confirmation — the Step 5 approval of the bug
covers it, and the DM adds no information beyond the key and link.

⚠️ **Kiruthikayini's Slack and Jira are on different domains** — Slack `@dmdbrands.com`, Jira
`@greatergoods.com` — so searching Slack by her Jira email returns nothing. Search by name, or use
the id above. Her name is also frequently misspelled; Jira user search fails on any variant.

An assignee or epic named in the invocation overrides the table. An **automation** bug (stale
selector, wrong expected value) is not this command — that's epic `MOB-1806`.

**A new MOB Bug lands in `Triage`, so it must be transitioned to To Do — via transition `3`, not
`2`.** On this workflow `2` is "Move to Backlog". Landing status and transition ids differ by issue
type (Tasks land in `Backlog`), so the skill reads `getTransitionsForJiraIssue`, picks the one whose
`to.name` is "To Do", and reads the issue back to confirm rather than trusting the call.

Required-but-invisible fields: `customfield_10673` (PHI), `10674` (Bug Severity), `10676`
(Environment Found) — the last two never appear in createmeta and only surface as a 400.

### Fix PR review findings (`/fix-pr-findings`, `pr_findings.sh`)

`/fix-pr-findings [PR URL or number]` — fixes every open review finding on a PR (all severities,
nits included), then commits once, pushes, replies to each thread, resolves the threads, and posts a
summary comment. Consumes what `/review-pr` produces.

`pr_findings.sh` is the sweep half — one JSON blob over all four surfaces a finding can hide on:

```sh
./pr_findings.sh 162                                              # repo from cwd
./pr_findings.sh https://github.com/gg-engineering/meAppTest/pull/162
./pr_findings.sh 162 gg-engineering/meAppTest                     # explicit repo, cwd-independent
```

Threads come from **GraphQL**, not REST — REST reports neither `isResolved` nor the `threadId` that
`resolveReviewThread` needs, and it cannot resolve a thread at all. GitHub nulls `line` on outdated
threads, so the script falls back to `originalLine`; that points at the *pre-change* location, so
locate code by context rather than trusting the number.

The command's whole purpose is **not fixing partially** — a re-review returns `⚠️ Partially` and
costs a round. Three steps target the three causes: decompose multi-part comments into atomic
requirements, sweep the PR's changed files for other instances of each cited pattern, then self-audit
against the reviewer's own rubric before committing.

**A finding is not a thread.** Learned on PR #162 (2026-08-06): the reviewer raised one P2 inline and
one Nit *top-level* — because the Nit's line was unchanged inside a renamed file, so GitHub would not
anchor it. A thread-shaped work list never saw the Nit, and the run reported "1 P2". So the skill
builds **one numbered ledger across all four surfaces** before fixing anything, with rows markable
`Thread? none` (answered in the summary comment, since there is nothing to reply to or resolve).

**Counting your own ledger against itself proves nothing — PR #170 (2026-08-11) proved it.** That
reviewer posted 2 inline threads *and* 2 top-level P2s inside 48 seconds; the run fixed the 2 inline
and reported "the reviewer's **two** findings addressed". Two equalled two, so a total-based check
passed while half the round was never seen — and the review body said "4 P2 findings" a minute later.
Both `StillOpen:2` findings were logged with the same two words: *"no reply."* Hence:

- **Count what the reviewer POSTED, per author and per surface, in timestamp order** — findings arrive
  in bursts, and the `StillOpen:N` figure counts prior rounds that are still work.
- **No finding may end in silence.** Every ledger row gets exactly one of: fixed / deferred with a
  real ticket key / pushed back / already-correct. A reply-less finding scores `❌ Still open`
  regardless of what happened to the code.
- **Deferring is legitimate — silence isn't.** `/review-pr` accepts `✅ Accepted` on a verified ticket
  ID, but scores a deferral with no ID as `🎫 Awaiting ticket`.
- **The diff bounds the sweep, not the fix.** A finding that names `CLAUDE.md`/an ADR must be fixed
  *in that file*; "it wasn't in my diff" was literally the reviewer's evidence that it was still open.
- **Refresh the PR description (Step 7.5).** Multi-commit fix rounds make the body stale, which
  `/review-pr` scores as its own P1 — including citations to tickets that have since been Cancelled.

**Three more partial-fix modes, all from one review on PR #179 (`Partial:2`):**

- **A finding's own list IS the checklist — parentheses included.** *"introduces `30000`, `8000`,
  `10000` and `12000` … (and `6000` / `16` as burst defaults in `OcrHelper`)"* is six rows. The fix
  did four and skipped the parenthetical; the verdict quoted *"literals the finding named explicitly."*
- **`grep` every reference before claiming a symbol is fixed.** `totalMs` reached two of three burst
  call sites; the third silently inherited a ~48s default against an 8s signature, leaving the defect
  live on three cases. "Two of three" is an un-run command, not a judgement call. And prefer the
  structural fix where the reviewer points at one — *"making `totalMs` required would stop a call
  site opting out silently."*
- **Don't commit the offence while fixing it.** The magic-numbers fix *added* `maxFrames * 2_500`.
  Re-read your own diff for fresh instances of the class you just removed.

**And round 3 of the same PR — the subtlest set, all one root cause** (`Partial:1 · New P1:1`):
`FRAME_CAPTURE_MS = 300` was treated as exact when it is a typical cost.

- **Naming a constant doesn't verify it.** `16` → `ceil(captureMs / FRAME_CAPTURE_MS)` looks like the
  magic number is gone; at a real 150ms/frame it halved the watch window to 2400ms, under the toast's
  measured ~2.7s life — a **false green on a negative assertion**. Ask: measured, or picked?
- **Prove a new guard can fail.** `Math.min(captureMs, maxFrames * FRAME_CAPTURE_MS)` with
  `maxFrames = ceil(captureMs / FRAME_CAPTURE_MS)` is *always* `captureMs`, so the truncation detector
  could never fire — it reported `watched 4800ms of a requested 4800ms` for a 2400ms read. Substitute
  the algebra and construct a failing input, or it's decoration.
- **A self-check must not share its assumption with what it checks.** Both the guarantee and its
  detector came from the same unmeasured `300`, so neither could catch the other. Measure the real
  quantity (`Date.now()` either side); an independent measurement can disagree with the model, a
  recomputation of it cannot.
- **Timing constants get measured on device or bounded by wall-clock** — they vary up to 3× between
  phone and tablet. If a fix hinges on one, say so and ask for the run.

**Round 4 — the finding that survived because it wasn't code** (`StillOpen:1`, fourth time raised):

- **"Not a commit" is not "not my job."** `MOB-2310 has no sprint` was re-raised four rounds, each
  answered with an accurate explanation that a board action isn't a commit. Its siblings
  MOB-2309/2311/2312 were all on `MOB TEST Sprint 33` (id `6142`, active, board 1088); the fix was one
  `customfield_10020` write, available throughout. For every finding ask *"what would actually close
  this?"* — a Jira field, a transition, a Zephyr status, a doc edit — then do it and read it back.
- **Blockers go FIRST in the report, as a request with an owner and the values filled in**, plus the
  round count ("4th round open"). Both PR #179 survivors were trailing footnotes under "Two things
  left", which is how they survived. **A needed device run is a blocker, not a note.**

**Round 5 — prose, stacking, and predicates** (#179 `Partial`, #183 `Partial`+`P1`, both @pkesavangg):

- **Stale prose is a population — grep it.** Four "iOS only / NOT SUPPORTED" claims existed; the fix
  cleaned 2 of 3 docstrings. Same enumerate-and-tick rule as symbols.
- **Correcting a claim means deleting its old justification.** One docstring was rewritten to open
  *"BOTH platforms"* while keeping *"Android's sub-second toast can pass entirely between two OCR
  passes"* in the same sentence — contradicting both its own new opening and the code below. Half-
  corrected prose is worse than the original, which was at least consistent.
- **Deferring to a sibling PR needs a ticket OR a merge-order plan.** The decision was accepted;
  the thread stayed Partial because *"if #179 lands first, develop gets three case-sensitive burst
  gates and nothing forces the follow-up."* Fold into the sibling, reorder the merges, or raise a task.
- **Loosening a predicate gives up rejection power — name what it can no longer reject.** The
  case-folding fix widened a burst gate that accepts on the *title* while the assertion is on the
  *message*, so a title-only frame had nothing to fail on. Remedy: keep the marker weak and require a
  non-empty tail — strengthening the marker would hide the real defect as `[overlay-not-found]`.
- **Branch asymmetry is itself the evidence.** iOS had a half-drawn-frame defence, Android didn't, in
  the same method. The reviewer explicitly had *not* observed the Android case — the gap was enough.
- Board convention: **a task with an open PR belongs In Review**, not In Progress.

**Round 6 — the fix that broke the earlier fix** (#183 ×2, #184; all @pkesavangg):

- **Re-verify every RESOLVED thread at the new HEAD.** An earlier round added `hasComposedToast` to
  reject title-only frames; a later round widened the region and the verdict was *"`hasComposedToast`
  is intact, but `262317d`'s region swap defeats it."* The guard's code never changed — its **input**
  did. "I didn't touch that line" is no defence; nobody touched the guard either.
- **Changing a shared input invalidates everything calibrated to the old value.** One region swap
  (3.6× the band height) produced three findings: the 30s budget (sibling uses 120s for a wide band),
  a 4.5s warm-up latch that became unreachable at ~6.3s/frame, and a body guard that stopped
  discriminating because the email field is now always in-band and `baby@wg.in` contains a `.`.
- **The grep tells you the VALUE, not just the sites** — *"yours is the only wide-band burst read still
  on 30s."* Being the sole outlier among peers is the finding.
- **Clean up what the fix orphaned** — dropping the last `containsAnyMarker` call left a dead import
  and a new ESLint warning charged to the PR. Lint the touched files; own what's newly yours.
- **The stale PR description is the single most-repeated finding** — `P1` on #170, #183 and #184.
  Reconcile `gh pr diff --name-only` **both ways**; verify every negative claim ("X was not changed
  here" — #184 said that of a method it rewrote across ~45 call sites); match symbol names to the code;
  and **move evidence out of thread replies into the body** with the current SHA. Blast-radius claims
  count consumers by *kind* — nine `this.skip()` / control-flow sites weren't covered by "the rest
  assert `true`".
- **A "merge gate" you close a thread on must materially exist** — an unticked `- [ ]` in the other
  PR's body naming this one, or a ticket key. `grep '\[ \]'` returning zero lines is how it was caught.

Invoking it authorizes the commit and push — and nothing else. Running the E2E suite still needs its
own explicit go-ahead, since it touches real devices.

**Dependency:** `gh` (authenticated) + `jq`.

### PR review requests (`pr_notify.py`)

Fetches every open PR authored by `AbdurRahmanGG` and posts them as **one Slack message** — a single
`Please review this PR` header, then one `• ` bullet per PR, newest first.

```sh
python3 pr_notify.py                 # default target (PR_NOTIFY_TARGET, else the team channel)
python3 pr_notify.py U02P1KDK7B4     # DM Kesavan
```

**Never one message per PR.** A separate message each buries the channel and reads as spam — that is
the behaviour this format replaced (2026-08-13).

Recipient is a positional arg, else `PR_NOTIFY_TARGET`, else `C0847BTJPQT`. A **user** id DMs, a
**channel** id posts: `U02P1KDK7B4` Kesavan · `U02P1KDG55G` Rengadevi · `U03EJMPC2UA` Kiruthikayini ·
`C0847BTJPQT` #gg_india_tech_meapp. Link previews are off so a long list stays compact.

⚠️ Needs `SLACK_USER_TOKEN`, which is **currently revoked** — the script will exit on
`token_revoked` until it is re-issued.

### PR comment polling (`pr_comments.py`)

Script only — not yet exposed as a command. State in `.pr_comments_state.json`, logs in
`pr_comments.log` / `pr_notify.log` (all gitignored).
