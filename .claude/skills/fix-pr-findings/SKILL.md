---
name: fix-pr-findings
description: Fix every open review finding on a pull request — completely, not partially — then commit, push, reply to each thread, resolve the threads, and post a summary comment. Use when the user types /fix-pr-findings, with or without a PR URL/number, or asks to "address the PR comments", "fix the review findings", "resolve the PR threads". Counterpart to /review-pr, which produces the findings this consumes.
---

# /fix-pr-findings

Take a PR from "reviewer left findings" to a re-review that reads **all resolved, zero open**.

```
/fix-pr-findings                        # the PR we've been working on
/fix-pr-findings 183
/fix-pr-findings https://github.com/gg-engineering/meAppTest/pull/183
```

Findings come from `/review-pr`, tagged `P0 — ` / `P1 — ` / `P2 — ` / `Nit — `. **Fix every severity,
nits included.** Human reviewers also write findings with no prefix — those count too.

> Runs from any directory. Never rely on the shell's cwd.

---

## The goal, and the two things that defeat it

A re-review returns `⚠️ Partially — <done> · still missing: <not done>` or `❌ Still open`. Each one
costs a full round. Two failures produce nearly all of them:

1. **A finding was never seen** — it lived somewhere the work-list didn't look.
2. **A finding was seen and half-closed** — one of two asks, one of three call sites, the cited
   instance but not the class.

Steps 2 and 3–6 target those. But rules only catch modes already known, and every round so far has
produced a *new* mode. So the load-bearing step is the one that doesn't depend on knowing the mode:

> ### ⚠️ Step 6.5 is mandatory: run `/review` on your own work before pushing.
> It is the same pipeline, the same rule files, the same severities the reviewer will use. A finding
> you surface there is free; the same finding surfaced by them costs a round. Never skip it for time.

An appendix at the end lists every mode this command has actually shipped, with the PR and verdict as
the receipt. Read it once; don't work from it.

---

## Step 1 — Resolve the PR

Argument (number or URL) wins. Else the PR from this conversation. Else the current branch's PR
(`gh pr view --json number,url`). If that yields nothing, or the session touched several, **stop and
ask** — never guess. Check `gh auth status` first.

---

## Step 2 — Sweep, ledger, reconcile

```sh
/Users/abdurrahman/Public/Automated-tasks/pr_findings.sh <pr-or-url> [owner/repo] > /tmp/findings.json
```

One JSON blob over all four surfaces a finding can hide on:

| Key | Surface | Why it matters |
|---|---|---|
| `threads[]` | inline threads **and every reply inside them** | a new reply on a thread you closed is a live finding |
| `reviews[]` | review **summary bodies** | a finding written only here has no inline anchor — the most-missed kind |
| `comments[]` | top-level PR conversation | where cross-cutting asks go |
| `authors[]` | every distinct login | enumerate reviewers; don't assume who reviewed |

`line` is null on outdated threads — the script falls back to `originalLine`, which points at the
**pre-change** location. Locate code by surrounding context, never by that number.

### Build ONE numbered ledger

**A finding is not a thread.** Threads are one *place* findings appear. Nothing gets fixed, counted or
reported unless it is a numbered row:

| # | Severity | Surface | Location | Finding | Thread? |
|---|---|---|---|---|---|
| 1 | P2 | inline thread | `A6-ble.spec.ts:603` | … | `PRRT_…` |
| 2 | Nit | **top-level** | `ble.page.ts:927` | … | **none** |

```sh
ME=$(gh api user --jq .login)

# unresolved threads
jq -r '.threads[] | select(.isResolved|not) | "THREAD\t\(.threadId)\t\(.path):\(.line)\t\(.author)\t\(.body[0:90])"' /tmp/findings.json

# re-opened: someone spoke after me
jq -r --arg me "$ME" '.threads[] | select(.isResolved|not)
  | select(.lastReplyAuthor != null and .lastReplyAuthor != $me) | "REOPENED\t\(.threadId)"' /tmp/findings.json

# re-review verdicts — these outrank everything; a ⚠️ Partially states the exact gap
jq -r '.threads[] | select(.isResolved|not) | . as $t | .allComments[]
  | select(.body | test("^(⚠️ Partially|❌ Still open|🎫 Awaiting ticket)"))
  | "\($t.threadId)\t\($t.path):\($t.line)\t\(.body)"' /tmp/findings.json

# review bodies + top-level comments — READ IN FULL, they are prose
jq -r '.reviews[], .comments[] | "\(.author) @ \(.submittedAt // .createdAt)\n\(.body)\n═══"' /tmp/findings.json
```

| Verdict marker | What to do |
|---|---|
| `⚠️ Partially — … still missing: X` | fix **X**, not the original finding again |
| `❌ Still open` | nothing landed, or a claim contradicted the code — treat as unfixed |
| `🎫 Awaiting ticket` | needs a real ticket ID — fix it now, or get the key and cite it |

**Anchorless findings are normal, not an edge case.** A reviewer posts top-level when the line is
unchanged, sits in a renamed file GitHub won't anchor to, or the point is cross-cutting. Such a
finding has no thread, so every thread-shaped instinct misses it. Mark it `Thread? none` — it still
gets fixed, and gets answered in Step 9.

### Reconcile — twice, two different ways

**(a) Against the reviewer's declared counts.** `/review-pr` prints them:

```
Counts: Resolved:2 Accepted:0 Partial:2 StillOpen:1 · New: P0:0 P1:1 P2:0 Nit:0
```

Compare per severity. They say `Nit:1` and your ledger has none → **you missed one; go find it before
anything else.** `StillOpen:N` counts prior findings still unaddressed — those are work, not history.
No counts line (human reviewer) → count their prose yourself.

**(b) Against what the reviewer actually POSTED, per author and surface.** A total can match by
coincidence — on #170 it did: two inline threads plus two top-level, and the run fixed the two inline
and reported "the reviewer's two findings addressed". Two equalled two; half a round vanished.

```sh
jq -r --arg r "<reviewer-login>" '
  [ (.threads[]  | select(.author==$r) | {at:.allComments[0].createdAt, s:"thread",      loc:"\(.path):\(.line)", b:.body}),
    (.reviews[]  | select(.author==$r) | {at:.submittedAt,               s:"review-body", loc:"—", b:.body}),
    (.comments[] | select(.author==$r) | {at:.createdAt,                 s:"top-level",   loc:"—", b:.body}) ]
  | sort_by(.at)[] | "\(.at)  \(.s)\t\(.loc)\t\(.b[0:80])"' /tmp/findings.json
```

Findings arrive in **bursts** — those two top-level P2s landed 19 seconds apart, same round as the
threads. Run this for every author in `authors[]`.

Honour what the reviewer waived: "I do not need a ticket for it", or anything under **Not flagged**,
is closed. Don't reopen it as work.

**Report the ledger before fixing** — by severity, author and surface. If every finding came from
threads, that is a smell, not a clean bill.

---

## Step 2.5 — Triage: an open thread is not always unfixed code

Verify against the **code**, never the reply — exactly as the re-reviewer does:

| State | Signal | Action |
|---|---|---|
| **Needs fixing** | no reply, a `⚠️`/`❌` verdict, or the code still shows it | Steps 3–6 |
| **Already fixed** | a reply claims it *and* the code confirms | Step 8 — reply if stale, then resolve |
| **Reply left something open** | it closes the main point but flags a residual ("not established", "treat as open") | close the residual, or say why it stays. **Never resolve on a reply that ends unresolved** |
| **Withdrawn / moot** | retracted, or the code left the PR | resolve — the explanation is the last reply |
| **Open question** | a code change doesn't answer it | answer it; leave open if it needs the user |

Report the split. "5 open threads" and "5 things to fix" are different numbers.

---

## Step 3 — Decompose into atomic requirements

Split every finding on "and", "also", "additionally", semicolons, and any sentence adding a
requirement. *"Extract it to the shared constants file and update both call sites"* is **three**
checkboxes.

**Every instance the finding NAMES is its own row — parentheses included.** When a finding lists
values, paths or identifiers, that list *is* the checklist, and the reviewer will check it back item
by item:

> *"…introduces `30000`, `8000`, `10000` and `12000` … **(and `6000` / `16` as burst defaults in
> `OcrHelper`)**"* — **six** rows. #179 did the four and skipped the parenthetical; verdict quoted
> *"literals the finding named explicitly."*

An aside in brackets is a requirement, not colour — as is anything after an em-dash or a "note that".
Extract every backticked value, `file:line` and symbol before starting. This checklist is what Step 6
verifies against.

---

## Step 4 — Generalize: fix the class, not the line

A reviewer cites the first instance they hit and expects the *class* fixed.

1. Name the pattern (a duplicated literal, a missing await, an unguarded branch).
2. Grep it across the PR's files — `gh pr diff <PR> --name-only`.
3. Fix every instance.
4. List the extra locations in the reply — that is what proves the fix wasn't partial.

**Touching a symbol? Enumerate references mechanically** — `grep -rn "<symbol>" test/`, then tick each.
#179 shipped `totalMs` to two of three call sites; the third silently inherited a ~48s default against
an 8s signature. *"Two of three" is never a judgement call; it is an un-run command.*

**The same grep gives you the VALUE.** Read what peer call sites pass; being the sole outlier is the
finding — *"yours is the only wide-band burst read still on 30s"* (#183). Match them, or justify the
difference in the reply.

**Clean up what the fix orphaned.** #183 dropped the last `containsAnyMarker` call and left a dead
import — a **new** ESLint warning charged to the PR. Run `npx eslint` on touched files and own what is
newly yours; say which warnings are pre-existing.

**Stale prose is a population too.** `grep -rn "iOS only\|NOT SUPPORTED" test/` — #179's population was
four, the fix cleaned two of three docstrings. **And correcting a claim means deleting its
justification**: one docstring was rewritten to open *"BOTH platforms"* while keeping *"Android's
sub-second toast can pass entirely between two OCR passes"* in the same sentence. Half-corrected prose
is worse than the original — that at least was consistent. Re-read every edited block whole.

**Prefer the fix that makes the defect impossible.** A required parameter, a single source of truth, a
type that won't compile wrong — all beat an N-site sweep, because site N+1 can reintroduce it. When the
reviewer hints at the structural form (*"making `totalMs` required would stop a call site opting out
silently"*), take it, or argue for declining in the reply.

**The diff bounds the SWEEP, never the FIX.** Hunting the pattern through untouched files is scope
creep (its own `P2`). But **a finding that names a file puts that file in scope** — `CLAUDE.md`, an
ADR, a standards page. On #170 the reviewer's evidence that a doc finding was still open was literally
*"`CLAUDE.md` is not in the diff."*

---

## Step 5 — Fix

- **Follow the repo's standards** — `CLAUDE.md`, `docs/TEST-STANDARDS.md`, `/coding-standards`. A fix
  that breaks a house rule trades one finding for another.
- **Fix the concern, not the symptom.** "No error handling here" is not satisfied by a swallowing catch.
- **A fix that turns on a timing/performance number needs it measured, not picked.** Per-frame OCR cost,
  toast lifetime and animation length vary up to 3× phone-to-tablet. Measure on device, or bound by
  wall-clock and treat any derived count as a ceiling. Say which in the reply.
- **Don't run the E2E suite.** `tsc --noEmit` and lint are expected; tests touch real devices and need
  their own explicit go-ahead each time. If a fix hinges on an unmeasured device constant, **ask**.

**If a finding is wrong** — a mistaken reviewer, or a fix that would break something real — do not
quietly skip it and do not "fix" it into a worse state. Stop, explain the conflict, let the user decide.

### "Not a commit" is not "not my job"

**A finding needing an action outside the repo must be DONE, not explained.** `MOB-2310 has no sprint`
was re-raised **four rounds**, each answered with an accurate note that it wasn't a commit — while its
three siblings sat on `MOB TEST Sprint 33` (id `6142`) and the fix was one field write.

Ask *"what would actually close this?"*:

| Finding | Close it with |
|---|---|
| Not on a sprint | `editJiraIssue` → `customfield_10020: <active sprint id>` (copy a sibling's) |
| Wrong status | `getTransitionsForJiraIssue`, match on `to.name`, transition, **read back** |
| `In Progress` with a PR open | board convention is **In Review** — transition it |
| Zephyr Automation Status | the Zephyr update path |
| A drifted doc | edit the doc |
| Human-only | escalate as a **blocker** (see the report rules) |

Ask before a shared board write; verify by reading the field back.

### Deferring is legitimate — silence isn't

`/review-pr` accepts `✅ Accepted` on a **verified ticket ID**. A deferral with no ID scores
`🎫 Awaiting ticket`; no reply scores `❌ Still open`. *"Fine as a follow-up ticket, but it should be a
ticket rather than silence."* So: ask the user, file it, reply with the real key.

**Across a stacked-PR boundary, a ticket OR a merge-order plan.** The decision can be accepted and the
thread still stay Partial — *"if #179 lands first, develop gets three case-sensitive burst gates and
nothing forces the follow-up."* Name one: fold into the sibling before it merges · land this one first ·
raise a task.

**A "merge gate" must materially exist.** A comment recording the order is not one — #184's reviewer ran
`grep '\[ \]'` on the sibling PR's body and got zero lines. Use an unticked `- [ ]` naming this PR, or a
ticket key, then re-check it survived the other PR's last description rewrite.

---

## Step 6 — Self-verify as the re-reviewer

The reviewer verifies by **reading the code at the cited location**, never the reply. Do the same.
For each finding: *would a reviewer reading this right now write `✅ Resolved`, or could they finish
the sentence `⚠️ Partially — still missing: …`?* If you can finish it, it isn't done.

**Re-verify every PREVIOUSLY resolved thread, at the new HEAD.** A later fix can un-fix an earlier one
without touching its code. #183: an earlier round added `hasComposedToast` to reject title-only frames;
a later round widened the region, and the verdict was *"`hasComposedToast` is intact, but `262317d`'s
region swap defeats it."* Its **input** changed. *"I didn't touch that line"* is not a defence.

**Changing a shared input? Re-derive every dependent.** One region swap (3.6× band height) produced
three findings at once:

| Tuned to the old value | What broke |
|---|---|
| the 30s read budget | wide band costs ~6.3s/frame; the sibling uses 120s |
| a 4.5s warm-up latch | unreachable at 6.3s/frame — burns all passes, never latches, and its comment now says the opposite |
| the body guard | the wide band always carries the email field, and `baby@wg.in` contains a `.` |

List what reads the value and what was sized against it — comments quoting the old numbers included.

**Don't commit the offence while fixing it.** #179's magic-number fix *added* `maxFrames * 2_500`. And
**naming a constant doesn't verify it**: `16` → `ceil(captureMs / FRAME_CAPTURE_MS)` looks fixed, but
with `300` assumed rather than measured the window silently halved to 2400ms — under the toast's ~2.7s
life, a **false green on a negative assertion**.

**A new guard must be provably able to fail.** `Math.min(captureMs, maxFrames * FRAME_CAPTURE_MS)` with
`maxFrames = ceil(captureMs / FRAME_CAPTURE_MS)` **always** returns `captureMs` — it reported
`watched 4800ms of a requested 4800ms` for a 2400ms read. Substitute the algebra and construct a failing
input, or it's decoration. **And a self-check must not share its assumption with what it checks** —
measure independently (`Date.now()` either side); a recomputation of the model cannot contradict it.

**Loosening a predicate gives up rejection power — name what it can no longer reject.** #183's
case-folding widened a gate that accepts on the *title* while the assertion is on the *message*, so a
title-only frame had nothing to fail on. The remedy generalises: keep the marker weak and require a
non-empty tail — strengthening it would hide the real defect as `[overlay-not-found]`.

**Branch asymmetry is itself the evidence.** iOS had a half-drawn-frame defence, Android didn't, in the
same method — and the reviewer had explicitly *not* observed the Android case. After fixing one branch,
read the other.

---

## Step 6.5 — Run the reviewer's pipeline on your own work — MANDATORY

**Run `/review` on the uncommitted working tree.** Local twin of `/review-pr`: same rule files, same
severities, same carve-outs, and it makes no git mutations. Fix everything it reports; re-run until
clean. This is the only step that catches modes no rule above anticipates.

**Know the rules well enough not to create findings.** Resolve them the way `/review-pr` does — from the
symlink, never a hardcoded path:

```sh
RESOLVED="$(readlink "$HOME/.claude/commands/review-pr.md")"
REFS_DIR="$(cd "$(dirname "$RESOLVED")/../.." && pwd)/references"
ls "$REFS_DIR/appium/"   # locators · waits-and-synchronization · gestures-and-scrolling · page-objects
                         # test-structure-and-assertions · reliability-and-flakiness · typescript-and-async
                         # config-and-secrets · helpers-and-reuse · mobile-commands-and-context
```

Read the ones your fix touches **before** writing it — each has a *Sniff* pattern; trip one and you've
written next round's finding. When a rule's fix names a project symbol (`tapWhenReady`,
`platformLocator`, `TIMEOUTS`/`WAIT`, `ElementHelper.swallowNotFound`), grep to confirm it exists here.

> Reference only — **never edit anything under `pr-review-skills`**.

**Don't over-correct.** Every rule has "Do NOT flag" carve-outs, and a mature suite is full of
*deliberate* `driver.pause`, `.catch(() => false)` and inline platform branches. Documented settles,
loop probes, base-`Page`/`GestureHelper` scrollers, `void`-prefixed fire-and-forget and single-use inline
selectors are all accepted. Band-aid rules fire **only on lines this PR adds or modifies**.

**The cross-cutting checks that decided the last P1s.** For Appium the reviewer waives missing-tests and
missing-screenshot (the diff *is* tests; its evidence is the run report). It still applies, every time:

| Check | Pass condition |
|---|---|
| Jira reference | in the body as a **clickable link**, not bare text |
| Sprint placement | on an **active** Dev/Test sprint, not the backlog |
| Description ↔ diff | Step 7.5 — the most-repeated `P1` here |
| Scope creep | nothing unrelated to the ticket bundled in |
| Stray logging | no `console.log` in specs or page objects |

---

## Gate — everything below must hold before you commit

- [ ] **Ledger complete** — every row addressed, including `Thread? none`; per-severity counts match the
      reviewer's declared counts; every comment they posted accounted for **per surface**
- [ ] **Each finding fully closed** — every atomic requirement, every named value/path/symbol (parentheses
      included), every `grep`'d reference, and files named outside the diff
- [ ] **No new findings created** — no fresh instance of the fixed class, every introduced constant
      measured, every added guard shown to be able to fail, and any loosened predicate checked for what
      it can no longer reject
- [ ] **Nothing earlier was broken** — every previously resolved thread re-read at HEAD, every consumer
      of a changed shared input re-derived, sibling branch read for the same hazard
- [ ] **Prose is consistent** — stale claims censused, no corrected comment still carrying its old
      justification
- [ ] **Every ledger row has a reply queued** — fixed / deferred with a real key / pushed back / already
      correct. **No silences.** Deferrals to a sibling PR name a ticket or a live merge gate
- [ ] **Out-of-repo actions done, not described** — sprint, status, Zephyr, docs
- [ ] **`tsc --noEmit` clean · `npx eslint` clean or newly-introduced warnings owned**
- [ ] **`/review` run on the working tree and reporting clean** (Step 6.5)
- [ ] **Cross-cutting five clear** — Jira link, active sprint, description ↔ diff, no scope creep, no
      stray logging

---

## Step 7 — Commit once, then push

**One commit for the whole round** — not one per reviewer, not one mid-round.

```sh
git add -A
git commit -m "<MOB-XXXX>: address PR review findings

<one line per finding group>"
git push
SHA=$(git rev-parse --short HEAD)      # the replies cite this
```

Invoking `/fix-pr-findings` **is** the authorization to commit and push. It does not extend to running
tests, force-pushing, merging, or any other branch.

---

## Step 7.5 — Refresh the PR description

**The single most-repeated finding here** — `P1` on #170, #183 and #184. Mechanical checks, not a
read-through.

- **Reconcile `gh pr diff <PR> --name-only` BOTH ways.** Every file in the diff appears in the body;
  every file the body names is in the diff. (#184 listed `AppHelper.ts` — not in the diff, deleted.)
- **Verify every negative claim against the diff.** *"X was not changed here"* / *"scope is exactly …"*
  is a factual claim, trivially falsifiable. #184's body said `isProfileReadyDisplayed()` was untouched
  while the diff rewrote it across ~45 call sites in 9 specs — *"the description points a reviewer away
  from the file they should look at hardest."*
- **Symbol names must match the code.** #183's body still named a renamed guard and argued for a deleted
  function over the one HEAD uses.
- **Move evidence out of thread replies into the body**, each results table naming the SHA it ran on, and
  that SHA being HEAD. *"The re-run that fixes all of this already exists — in a thread reply rather than
  in the body."*
- **Blast-radius claims count consumers by kind** — assertion, control flow, skip gate. #184 counted only
  the `expect` sites and missed nine `this.skip()` / branch consumers.
- **Defect citations still true?** #170's body listed a **Cancelled** ticket as a live P2 defect.
- **Nothing described that no longer exists** — a withdrawn approach reads as contradiction unless
  labelled as history. Same for spec comments narrating a reverted hypothesis.

`gh pr edit <PR> --body-file <file>`; the `pr-description` skill rebuilds one from scratch.

---

## Step 8 — Reply to every thread, then resolve

Reply first, resolve second — a resolved thread with no reply reads as sweeping it under the rug.

```sh
gh api repos/<owner>/<repo>/pulls/<PR>/comments/<rootCommentId>/replies \
  -f body="Fixed in <SHA> — <what changed, one sentence>.
<path>:<line> — <the specific change>
Also applied to: <other locations from Step 4>"
```

Write so the re-reviewer can verify **without hunting**. The "also applied to" line is what proves the
fix wasn't partial — drop it when there were no other instances, don't pad. No filler, no sign-offs.

**No finding may end in silence.** Both Still Opens on #170 were logged with the same two words: *"no
reply."* Exactly one of these per ledger row:

| Outcome | Reply |
|---|---|
| Fixed | `Fixed in <sha> — <what changed> · <file:line>` |
| Deferred | `Deferred to MOB-XXXX — <why it's separate>` — a real key, always |
| Pushed back | the disagreement, plainly, with the evidence |
| Already correct | why the code already satisfies it, citing the line |

**Findings with no thread** can't be replied to or resolved — they get answered in Step 9's summary.
Never let one drop out because it had nowhere to hang.

**Resolve** (GraphQL only — REST cannot):

```sh
gh api graphql -f query='mutation($id:ID!){ resolveReviewThread(input:{threadId:$id}){ thread{ isResolved } } }' -f id="<threadId>"
```

Resolve **only** what you actually fixed. Leave open: a finding the user pushed back on, an open
question a code change doesn't answer, anything not fully fixed.

Verify — this should print nothing:

```sh
/Users/abdurrahman/Public/Automated-tasks/pr_findings.sh <PR> \
  | jq -r '.threads[] | select(.isResolved|not) | "STILL OPEN: \(.path):\(.line)"'
```

---

## Step 9 — Summary comment

One top-level comment, grouped by severity, one line each — the finding and what changed:

```
All review findings addressed in <SHA>.

**P1 (2)**
- <finding> — <what changed> · `path/to/file.ts`

**P2 (3)**
- …

Every thread has been replied to and resolved.
```

**It must list every ledger row**, including the anchorless ones — this is their only answer. Check the
counts against the reviewer's declared counts one last time: `All review findings addressed` above a
list one short of what they raised is worse than saying nothing.

---

## Report back — blockers FIRST

A blocker in a trailing bullet reads as trivia; that is how #179's two survivors lasted four rounds.
Lead with them, each **a request with an owner and the values filled in**:

```
BLOCKED — needs you (2)

1. MOB-2310 has no sprint. I can set it to MOB TEST Sprint 33 (id 6142) — its three
   siblings are all there. Say go and it's one call. (4th round open.)
2. Test evidence is 6 commits + a 68-commit develop merge stale, and the offline cases
   call the rewritten AppHelper network path. Run Android + iOS? ← the merge gate
```

- **Count the rounds** — "4th round open" is the signal that explaining isn't working.
- **A needed device run is a blocker, not a note.** Fixes turning on an unmeasured device constant
  cannot be closed by reasoning.
- Nothing open? Say so in one line; don't invent the section.

Then: PR, SHA, counts by severity and author, threads replied/resolved. If the user chose to skip a
finding, say so plainly — never imply a completeness that isn't there.

---

## Appendix — modes this command has actually shipped

Provenance, not a working checklist. Every row is a real verdict on a real PR.

| Mode | Seen on | Step |
|---|---|---|
| Two asks joined by "and"; one done | — | 3 |
| The enumerated instance sat in a parenthetical | #179 `Partial` | 3 |
| Cited instance fixed, class left broken | — | 4 |
| Symbol fixed at two of three call sites | #179 `Partial` | 4 |
| Call site was the sole outlier among peers | #183 `P1` | 4 |
| Removing the last call left a dead import | #183 `P2` | 4 |
| Stale claim corrected in 2 of 3 docstrings | #179 `Partial` | 4 |
| Claim corrected, old justification left beside it | #179 `Partial` | 4 |
| Named file wasn't in the diff, so went unedited | #170 `StillOpen` | 4 |
| Finding needed a board action, was explained not done | #179 `StillOpen` ×4 | 5 |
| Deferred to a sibling PR with no ticket or merge plan | #183 `Partial` | 5 |
| Thread closed on a merge gate that didn't exist | #184 `Partial` | 5 |
| Fix introduced a fresh instance of the fixed class | #179 `Partial` | 6 |
| Constant named but never measured | #179 `Partial` | 6 |
| New guard algebraically incapable of firing | #179 `P1` | 6 |
| Self-check shared its assumption with what it checked | #179 `Partial`+`P1` | 6 |
| Loosening a predicate destroyed needed rejection power | #183 `P1` | 6 |
| One branch defended a hazard, its sibling didn't | #183 `P1` | 6 |
| A later fix silently defeated an earlier one | #183 `Partial` | 6 |
| Changing a shared input broke three dependents | #183 `P1`×2 `P2` | 6 |
| Finding lived top-level; thread-shaped list never saw it | #162, #170 | 2 |
| Counts matched by coincidence | #170 `StillOpen:2` | 2 |
| A finding got no reply at all | #170 `StillOpen:2` | 8 |
| Stale PR description | #170 #183 #184 `P1` | 7.5 |
| Body claimed a method untouched; it was rewritten | #184 `P1` | 7.5 |
| Evidence stayed in a thread, never reached the body | #183 #184 `P1` | 7.5 |
| Blast radius counted only the `expect` sites | #184 `P2` | 7.5 |
| A real blocker reported as a trailing footnote | #179 ×4 rounds | Report |
