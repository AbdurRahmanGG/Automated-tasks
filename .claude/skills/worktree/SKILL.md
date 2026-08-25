---
name: worktree
description: Create a healthy git worktree for a meAppTest branch — correct location, all four symlinks, added to the Me-app-test VS Code workspace, and the branch's Jira ticket moved to In Progress. Use when the user types /worktree with a branch name, or says "make a worktree for MOB-XXXX", "set up a branch to work on". Also handles cleanup after a merge.
---

# /worktree

Create a working worktree for a meAppTest branch — set up so it actually runs, visible in the
workspace, with its Jira ticket started.

Invocation: `/worktree <branch name>`

```
/worktree MOB-2310-automate-a-6-ble-scale-test-cases-batch-5
/worktree MOB-2310                      # id only — I look up the ticket and build the branch name
```

> Runs from any directory. Use the absolute paths below.

---

## Paths and conventions

| Thing | Value |
|---|---|
| Main repo | `/Users/abdurrahman/GG Project/meAppTest` |
| Worktrees live | `/Users/abdurrahman/GG Project/meAppTest-worktrees/<folder>` |
| Branch off | `develop` (not `main`) |
| Workspace | `/Users/abdurrahman/Desktop/Me-app-test.code-workspace` |

**Worktrees go OUTSIDE the main repo.** They used to sit in `meAppTest/.claude/worktrees/`, which
made git collapse them into a single `?? .claude/worktrees/` entry — so files edited inside got no
per-file git status in the editor. Moved out 2026-08-07. Do not recreate them inside the repo.

**Folder name = feature abbreviation + ticket number**, lowercase, no `MOB-` prefix. This is a
judgement call, not a mechanical slug — keep it short:

| Branch | Folder |
|---|---|
| `MOB-1592-automate-a-3-ble-scale-test-cases-batch-3-of-3-22-cases` | `a3ble-1592` |
| `MOB-2275-automate-r-4-scale-complete-profile-set-up-test-cases-batch-7-of-7` | `r4cp-2275` |
| `MOB-2308-automation-reset-password-read-the-reset-toast-copy-via-ocr` | `rp-2308` |

Propose the name, show it, and let the user override before creating anything.

---

## Step 1 — Resolve the branch

Check whether it already exists:

```sh
cd "/Users/abdurrahman/GG Project/meAppTest"
git fetch origin --quiet
git branch -a --list "*<name>*"
```

- **Exists on origin** → create the worktree tracking it (`git worktree add <path> <branch>`).
- **Exists locally only** → use it as-is.
- **Doesn't exist** → create it from `develop` (`-b <branch> origin/develop`).
- **Only a ticket id given** → read the Jira summary and build
  `MOB-<id>-<kebab-summary>`. Show the branch name for approval before creating it — a typo here
  ends up in the PR title and the remote.

---

## Step 2 — Create the worktree

```sh
cd "/Users/abdurrahman/GG Project/meAppTest"
git worktree add "/Users/abdurrahman/GG Project/meAppTest-worktrees/<folder>" <branch>
# ...or for a new branch:
git worktree add "/Users/abdurrahman/GG Project/meAppTest-worktrees/<folder>" -b <branch> origin/develop
```

---

## Step 3 — Make it healthy: the four symlinks

**A fresh worktree runs nothing without these.** They're untracked or git-ignored, so
`git worktree add` never brings them:

```sh
cd "/Users/abdurrahman/GG Project/meAppTest-worktrees/<folder>"
M="/Users/abdurrahman/GG Project/meAppTest"
ln -s "$M/node_modules"             node_modules
ln -s "$M/apps"                     apps
ln -s "$M/.env"                     .env
ln -s "$M/config/capabilities.json" config/capabilities.json
```

Absolute on purpose — they survive the worktree being moved later.

`config/capabilities.json` is the one that gets forgotten; it sits a level down, and without it every
run dies on missing capabilities. Verify all four before moving on:

```sh
for l in node_modules apps .env config/capabilities.json; do
  [ -e "$l" ] && echo "OK   $l" || echo "MISSING $l"
done
```

Then confirm the worktree is real: `git -C <path> status` and `git -C <path> branch --show-current`.

---

## Step 4 — Add it to the workspace

Append a folder entry to `/Users/abdurrahman/Desktop/Me-app-test.code-workspace`. Paths are
**relative to the Desktop**, so the form is `../GG Project/meAppTest-worktrees/<folder>`:

```json
{ "path": "../GG Project/meAppTest-worktrees/<folder>" }
```

Keep the existing entries and the tab indentation. Insert the new worktree after the other
worktrees, leaving `meAppTest`, `ghs-test-plugin` and `Automated-tasks` where they are.

Then verify every path in the file still resolves — a stale entry shows as a dead folder in VS Code:

```sh
cd /Users/abdurrahman/Desktop && python3 -c "
import json,os
w=json.load(open('Me-app-test.code-workspace')); b=os.getcwd()
for f in w['folders']:
    p=os.path.normpath(os.path.join(b,f['path']))
    print(('OK    ' if os.path.isdir(p) else 'BROKEN'), f['path'])"
```

To open it in VS Code: `code "/Users/abdurrahman/Desktop/Me-app-test.code-workspace"`, or
`code -a "<worktree path>"` to add it to the window that's already open. If the workspace is open,
VS Code picks up the new folder on reload.

---

## Step 5 — Move the Jira ticket to In Progress

Extract the ticket id from the branch name — `MOB-\d+` (also handle `MA-`, `FW-`). If the branch has
no id, skip this step and say so; don't guess a ticket.

**Read the transitions rather than hardcoding an id** — they differ by issue type and current
status, and have changed before:

```
mcp__claude_ai_Atlassian__getTransitionsForJiraIssue
  cloudId: greatergoods.atlassian.net
  issueIdOrKey: MOB-XXXX
→ pick the transition whose `to.name` == "In Progress"

mcp__claude_ai_Atlassian__transitionJiraIssue  → that id
```

On a MOB **Task** in `To Do` that is currently **`3` — "Mark as In Progress"** (→ status `3`).

> ⚠️ Transition ids are not stable across issue types. On a MOB **Bug** in `Triage`, id `3` means
> "Move to To Do" — a completely different thing. Always match on `to.name`, never on the number.

**Then read the issue back and confirm `status.name == "In Progress"`.** A transition call returning
is not proof.

Skip the transition, with a one-line note, when:
- the ticket is already In Progress or further along — don't move it backwards
- the ticket is Done or Cancelled — flag it instead; a branch off a closed ticket is worth querying
- no "In Progress" transition is available from its current status

---

## Step 6 — Report

```
Worktree  a6ble-2310
Path      /Users/abdurrahman/GG Project/meAppTest-worktrees/a6ble-2310
Branch    MOB-2310-automate-a-6-ble-scale-test-cases-batch-5  (new, off develop)
Symlinks  node_modules · apps · .env · config/capabilities.json — all OK
Workspace added to Me-app-test.code-workspace
Jira      MOB-2310 → In Progress ✓
```

---

## Cleanup after a merge

When a branch merges, remove the worktree properly so git's metadata stays consistent — **never
`rm -rf`**, which leaves a stale entry in `git worktree list`:

```sh
cd "/Users/abdurrahman/GG Project/meAppTest"
git worktree remove "/Users/abdurrahman/GG Project/meAppTest-worktrees/<folder>"
git worktree prune
```

Then drop its entry from the workspace file, or VS Code shows a dead folder. (This is exactly what
happened to `a3ble-1592` after PR #164 merged.)
