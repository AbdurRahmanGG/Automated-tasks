---
name: raise-bug
description: File a Jira app bug found during mobile automation testing — routes to the Android or iOS epic and assignee by the platform it was actually verified on, moves it to To Do, and DMs the assignee on Slack. Use when the user types /raise-bug, or says "raise a bug", "file this as a bug", "yes raise it" after a defect is found via a live Appium/MCP session or a test run. Accepts an override assignee or epic named in the command.
---

# /raise-bug

File an **app bug** (a real defect in meApp — not a test/automation bug) found while testing.

Invocation: `/raise-bug [overrides]`

```
/raise-bug
/raise-bug assign to Kesavan
/raise-bug epic MOB-1806
/raise-bug P1
```

**When to offer it.** After verifying a defect live — via an Appium/MCP session or a test run — say
what the defect is and ask whether to raise it. Don't file unprompted; the user decides.

> Runs from any directory. Jira writes go through the Atlassian MCP, which is OAuth-connected as
> Abdur (`abdurrahman@greatergoods.com`), so the reporter is correct with no `.env` token.

---

## Step 1 — Establish the platform. Verify, never assume.

Routing depends entirely on this, so determine it from evidence in the session:

- The live MCP session's platform (`driver.isAndroid`, the capabilities in play, the device/simulator)
- Which config the run used — `wdio.android.conf.ts` vs `wdio.ios.conf.ts`
- The device the defect was reproduced on

If the defect was seen on **one** platform, that's the platform — do **not** claim the other is
affected without checking it. A simulator-only observation is not proof the feature is absent on a
real device.

If both platforms were verified and both are broken, ask whether to file one bug per platform (the
epics differ, so one issue cannot cover both).

If the platform can't be established, **stop and ask**.

---

## Step 2 — Route

| Platform | Epic (`parent`) | Assignee | Jira accountId | Slack |
|---|---|---|---|---|
| **Android** | `MOB-557` — [meApp] [Android] Phase 2 — Bugs and Improvements | **Rengadevi V** | `61ad4c8f6d002b006b1cc6ad` | `U02P1KDG55G` |
| **iOS** | `MOB-269` — [meApp] [iOS] Phase 2 — Bugs and Improvements | **Kiruthikayini S** | `6279725493111000689f9d6b` | `U03EJMPC2UA` |

Verified against the live epics — each epic's own assignee already matches this split.

**Overrides win.** If the invocation names a different assignee or epic, use it and say so in the
preview. Look up an unfamiliar name with `lookupJiraAccountId` and confirm the match before using it.

**Two lookup traps, both real:**
- It is **Kiruthikayini** — not "Kirthukayini" / "Karthika". Jira user search returns nothing for any
  wrong spelling; use the accountId above.
- **Her Slack and Jira are on different domains** — Slack `skiruthikayini@dmdbrands.com`, Jira
  `skiruthikayini@greatergoods.com`. Searching Slack by her Jira email finds nothing. Search by name,
  or just use the Slack id above. (Rengadevi is `@greatergoods.com` on both.)

**Not an app bug?** A failure caused by the automation itself — stale selector, wrong expected value,
bad precondition — is not this command. Those go to epic `MOB-1806`. Say so and let the user
redirect rather than filing an app bug against the app team.

---

## Step 3 — Check it isn't already filed

Search recent MOB bugs for the same defect before writing a new one. The convention here is to
**update an existing bug** rather than file a near-duplicate when the same defect turns up on another
surface. Surface any candidate in the preview and let the user choose.

---

## Step 4 — Draft

**Summary:** `[Android]` or `[iOS]` prefix, then the defect in plain language.
**No `MA-T####` ids in the title** — they belong in the description only, and one bug often covers
several cases.

> `[Android] Complete Profile Set Up — the "Set a Goal" section is missing entirely (Model 0412)`

**Description** — `###` headings, in this order. **Keep the whole description under ~200 words — it
must fit on one screen.** A developer should grasp the defect in about fifteen seconds.

| Section | Length | Content |
|---|---|---|
| `### Bug Summary` | 1–2 sentences | what's broken, on which screen, on which platform |
| `### Environment` | ≤5 bullets | app id + version, device/OS, model or account state, how it was verified |
| `### Steps to Reproduce` | numbered, ≤6 | short imperatives from a known starting point |
| `### Expected Result` | 1 sentence | |
| `### Actual Result` | 1 sentence | |
| `### Impact` | 1–2 lines | who or what is blocked, then affected MA-T ids as a bare list |
| `### Severity / Priority` | 2 lines + 1 | the two values, then **one** line of why |
| `### Reporter Notes` | ≤4 bullets | reproducibility, suspected duplicate, open questions, related tickets |

**Brevity rules — these are the ones that get broken:**

- **One fact per line.** No paragraph longer than two sentences, anywhere.
- **State what was observed; don't argue the diagnosis.** A "what rules out the innocent
  explanation" case belongs in Reporter Notes as one clause, not its own paragraph.
- **Don't restate.** Actual Result must not re-describe Bug Summary; Impact must not re-describe
  Actual Result.
- **Related tickets are bare keys plus a 4–6 word gloss** — never a paragraph each.
- **Cut anything that doesn't change what a developer does.** Length is not thoroughness; a long
  description gets skimmed, which loses the detail that mattered.
- Omit a section that has nothing real to say. Summary / Steps / Expected / Actual / Severity are
  always required.

Detail still has to be *specific* — real version numbers, real copy, real ids. Brief is not vague.
`MOB-2282` is a good live model for structure.

**Fields:**

| Field | Value |
|---|---|
| project / type | `MOB` / `Bug` (id `10073`) |
| `parent` | the epic from Step 2 |
| `assignee` | the accountId from Step 2 |
| `priority` | GG-Critical `10000` · GG-High `10001` · GG-Medium `10002` · GG-Low `10003` |
| PHI Involved `customfield_10673` | Yes `10833` / No `10834` — **required on every issue type** |
| Bug Severity `customfield_10674` | P1-Critical `10835` · P2-High `10836` · P3-Medium `10837` · P4-Low `10838` |
| Environment Found `customfield_10676` | Development `10846` / Production `10849` |

Severity and the matching priority track the defect: crash / data loss / feature unusable → P1;
core flow broken with a workaround, or a wrong value persisted → P2; non-blocking functional
defect → P3 (the usual default); cosmetic copy or layout drift → P4.

`customfield_10674` and `10676` do **not** appear in createmeta but are enforced by validators — you
only learn they're missing when the create 400s. Set them every time. Labels are not required; a
recent sibling (`MOB-2282`) carries none, so don't invent any.

---

## Step 5 — Preview and get approval

Show summary, epic, assignee, platform, priority/severity, and the full description. Name any
override in use and any possible duplicate found. Then ask: **"Create this bug? (yes / edit / no)"**

Never create without an explicit yes.

---

## Step 6 — Create, then move to To Do

```
mcp__claude_ai_Atlassian__createJiraIssue
  cloudId: greatergoods.atlassian.net
  projectKey: MOB
  issueTypeName: Bug
  summary: <summary>
  description: <the ### markdown>
  contentFormat: "markdown"
  assignee_account_id: <accountId>
  additional_fields: {
    "parent": {"key": "<MOB-557|MOB-269>"},
    "priority": {"id": "<GG-* id>"},
    "customfield_10673": {"id": "10834"},
    "customfield_10674": {"id": "<severity id>"},
    "customfield_10676": {"id": "10846"}
  }
```

**A new MOB Bug lands in `Triage`, not To Do** — so it must be transitioned.

Read the transitions rather than hardcoding an id, because they differ by issue type and have
changed before:

```
mcp__claude_ai_Atlassian__getTransitionsForJiraIssue  → pick the one whose `to.name` == "To Do"
mcp__claude_ai_Atlassian__transitionJiraIssue         → that id
```

From `Triage` on a Bug that is currently **`3` — "Move to To Do"** (→ status `10070`).

> ⚠️ Do **not** use transition `2`. On this workflow `2` is **"Move to Backlog"** (→ status `10077`),
> which is the opposite of what's wanted. An older note recorded `2` as the To-Do transition — that
> was for **Tasks** landing in `Backlog`, and it does not hold for Bugs landing in `Triage`.

**Then read the issue back and confirm `status.name == "To Do"`.** Don't report it as done on the
strength of the transition call returning.

---

## Step 7 — DM the assignee on Slack

Once the bug exists and is in To Do, send it to whoever it was assigned to, so they don't have to
notice it on a board.

**Send it straight away — no separate preview or confirmation.** The Step 5 approval of the bug
covers this; the DM carries no new information, just the key and link, so a second gate is friction
for nothing.

```
mcp__claude_ai_Slack__slack_send_message
  channel_id: <the assignee's Slack user id>   ← a user id in channel_id sends a DM
  message:    <the text below>
```

Keep it short — the ticket holds the detail:

```
Raised a bug on <platform> and assigned it to you:

*<MOB-XXXX>* — <summary>
https://greatergoods.atlassian.net/browse/MOB-XXXX

<Severity> · <one line on what's broken and where>
```

Rules:
- **Only DM the person it was actually assigned to.** If an override sent it elsewhere, DM that
  person — and look up their Slack id by **name**, not by their Jira email (see the domain trap
  above). If no Slack account can be found, say so and skip the DM rather than guessing an id.
- Plain and factual, no filler or sign-offs — same rule as Jira comments.
- One DM per bug. Don't also post it in a channel unless asked.
- Report the DM link alongside the issue link in Step 8.

---

## Step 8 — Report

Give the key, the URL, platform, epic, assignee, priority/severity, and the confirmed status:

```
MOB-2301 — [Android] <summary>
https://greatergoods.atlassian.net/browse/MOB-2301
Epic MOB-557 · Rengadevi V · GG-Medium / P3 · status: To Do ✓
Slack DM sent to Rengadevi — <message link>
```

If a Zephyr case is involved, record it as **Fail** with the bug key in the comment — and remember a
device/instrumentation flake is **Blocked**, not a bug.
