---
name: stabilise
description: Stabilise one meAppTest spec so it runs green on both platforms, every time. Covers the account lifecycle (API create with valid data, run, API delete per block), starting from a clean Landing, killing hook and UiAutomator/instrumentation failures at their source, removing waiting waste, keeping values in data files, and replacing text-based lookups with automation ids. Use for a screen-wise stabilise/refactor ticket (MOB-2430 epic), or when the user says "stabilise <screen>", "make this spec pass every time", "no hook error", "create the account via API", "delete the account after", "no instrumentation crash", or "perfect run".
---

# /stabilise

Take one spec from "passes sometimes" to **green on both platforms, every run**.

Invocation: `/stabilise <spec>` — e.g. `/stabilise weightless`, or just describe the screen.

The account work is the foundation and most of this file, because an ambient shared account is the
single largest source of cross-run contamination. But a stable spec needs all of it:

| # | What | Step |
|---|---|---|
| 1 | Its **own** API-created account, valid data, no shared `*_LOGIN_*`, no signup wizard | 1 |
| 2 | Account **deleted the moment its cases finish** — not at the end of the file | 1b |
| 3 | An **explicit `before`** per block, so provisioning is visible in the spec | 1c |
| 4 | Starts from a **clean Landing** — logged out, no saved-account tiles | 1d |
| 5 | **No hook failures** — a probe that can stall must not be paid every pass | 5a |
| 6 | **No instrumentation / UiAutomator crash** — the UiAutomation slot is free before the run | 5b |
| 7 | **Values in the data file**, never in the spec | 7 |
| 8 | **No waiting waste** — no `pause()`, no per-test restart the case does not need | 8 |
| 9 | **Automation ids, not text** — and an app-side ask raised where none exists | 9 |

Steps 5–9 are what turn "it passed twice" into "it passes". Do not stop at the account.

> Runs from any directory. Repo root is `/Users/abdurrahman/GG Project/meAppTest` (or the matching
> worktree under `meAppTest-worktrees/`). Never rely on the shell's cwd.

---

## Step 0a — Resolve the input

End up with one **spec + data file + screen** before anything else. `config/screens.json` is the
registry — 59 screens, each with `unitName`, `aliases`, `spec` and `epic`.

**A screen or spec name** — match case- and space-insensitively against `unitName`, then `aliases`
(`goal-settings` → `test/specs/goal-settings.spec.ts`). On no match print the near misses rather than
the whole list; on more than one, ask.

**A ticket id** (`MOB-2605`) — read the ticket, take the screen from its summary, then resolve as
above.

**No argument** — infer from the branch, and say which spec you resolved before touching anything:

```sh
git rev-parse --abbrev-ref HEAD | grep -oE 'MOB-[0-9]+'
git diff --name-only develop...HEAD | grep 'specs/'
```

If that yields exactly one spec, use it. If it yields none or several, **ask — do not guess.** This
skill's whole remit is one spec's account setup, and the Boundaries below limit you to *that* spec's
files: guessing wrong means editing the wrong screen's spec.

⚠ **The registry's `spec` can be STALE, and it goes stale by construction.** Screens get extracted
into new specs by exactly the tickets this skill serves — MOB-2438 split four specs out of
`settings-my-weight.spec.ts`. Confirm the resolved file still holds the screen's cases
(`grep -c 'MA-T' <spec>`) before trusting it, and fix `config/screens.json` when it is wrong rather
than working around it.

---

## Step 0 — The question that decides everything else

**Does any case actually need a pre-arranged account shape?**

**Ask it per screen — the answer is not the same for all of them, and the ticket's answer is often
wrong.** These tickets are written from a template that assumes each screen needs its states
pre-built; most don't.

Read the spec and the page object's setters, then sort each case into one of three:

| The state a case needs | Verdict |
|---|---|
| It **forces the state itself** — the setter reads current state and acts only on a mismatch (`setX(on)` doing `if (await isXOn() !== on) tap()`) | One bare account. Pre-arranging is pure cost. |
| It needs **data that must pre-exist** — weight readings, a history of entries, a registered device | Seed it (Step 2). A fresh account has none of it. |
| It needs a state **no UI can restore** — "no goal ever set", "never seen the intro modal", "never registered a device" | Its own fresh account per test, or per describe. |

Most screens land entirely in row 1, and one API call covers the whole suite.

**Worked example — MOB-2605 (Weightless):** the ticket asked for two shapes ("Weightless OFF" and
"Weightless ON with a saved baseline") built through the signup wizard. `setWeightlessMode()` was
idempotent, so all 26 tests already forced their own state — both shapes would have been overwritten
by line 3 of every test. It became one API call, and the suite went 26/26 on both platforms.

**Worked counter-example — Goal Settings:** "no goal ever set" cannot be reached from an account that
has saved one, because no UI clears it. Those cases genuinely need a fresh account each.

State the answer before writing code: *"N cases need a pre-arranged shape, because X"* — or
*"none, every test forces its own state."* If it contradicts the ticket, say so and carry on; the
ticket is a template, and this is the judgement it delegates.

---

## Step 1 — Provision

`createAccountViaApi` in `test/helpers/AuthHelper.ts`. One HTTP POST, ~0.6s measured, against
`{DEV,PROD}_API_BASE_URL` (already set; it points at `/v3`). The payload reproduces the Weight Scale
wizard path field for field, so the account is indistinguishable from a UI-made one.

### Who owns what — read this before writing a line

**Everything about the account comes from the helper. The spec supplies a prefix. The data file is
not involved at all.**

| | Holds | Does NOT hold |
|---|---|---|
| **`AuthHelper.ts`** (the helper) | the email, the password, the identity fields, the POST, the `CreatedAccount` type | — |
| **`<spec>.spec.ts`** (the spec) | one prefix string, the memoised `CreatedAccount`, and the comment saying *why* this suite has its own account | any email, any password, any name, any zipcode |
| **`<spec>.data.ts`** (the data file) | the screen's test values — weights, copy, error strings | **nothing about the account** |
| **`.env`** | — | **no keys for this account** |

The single rule behind that table: **if the helper already knows it, the caller must not restate it.**
A generated credential has no fixed value for a data file to hold, so a fixture for it is not "test
data" — it is a second source of truth for something that is generated once per run.

### The whole call site

Identical on every screen — only the prefix and the function name change:

```ts
let account: CreatedAccount | undefined;

async function loginWithOwnApiAccount(): Promise<void> {
  account ??= await createAccountViaApi("<prefix>");
  await loginAs(account.email, account.password);
}
```

That is the complete account setup. If yours is longer, something the helper owns has leaked out.

**The prefix** is this spec's own short tag, lower-case, no separators — `wlesstest`, `delacct`.
Derive it from the spec name and keep it distinct from every other spec's, because it is the only
thing making the accounts this suite leaves on the dev backend attributable to it.

### Where that function gets called — this is what differs per screen

Find out which of the three shapes the spec is, and do not convert it to another:

| The spec today | What to do |
|---|---|
| Uses a **login-suite hook** (`useMyWeightLoginSuite(login)`) — the five My Weight specs | Pass the function as the hook's `login` argument. Nothing else changes. |
| Has its **own `before` / `beforeEach`** that logs in — most specs | Replace the login call in place. Keep the surrounding dismissals and navigation; they are screen-specific and this skill does not own them. |
| Logs in from a **shared per-`describe` helper** (`ensureXAccount()` in `wifi-scale-setup.spec.ts`) | Put the `??=` inside that helper. It is already the single entry point. |

**Check `grep -n "loginAs\|LoginPage.login\|useMyWeightLoginSuite" <spec>` before editing** — a spec
with several `describe` blocks can log in from more than one place, and converting only the first
leaves the rest on the shared account. Every login site in the spec must end up on the same
memoised `account`.

**`??=` and module scope are load-bearing wherever the login can run more than once** — a suite hook
that re-logs-in on session expiry, a `beforeEach`, a per-`describe` helper. Provisioning per call
silently moves the suite onto a second account mid-run. Nothing fails, because each test forces its
own state; the results are simply attributed to the wrong account. A throw leaves it unset, so a
retry re-provisions rather than logging into an account that was never created.

### Clearing out the shared account this spec was using

Converting a spec means the shared account it used may now be dead weight — or may not be. Check
before deleting anything:

```sh
grep -rn "<THE>_LOGIN_EMAIL\|<theFixture>.credentials" test/ --include="*.ts"
```

- **Other specs still reference it** → leave the fixture and the `.env` keys exactly as they are.
  This is the usual case: `settingsMyWeightData.credentials` is shared by five specs, so converting
  one of them removes one reader, not the fixture. Deleting it takes out four other suites.
- **This was the last reader** → remove the fixture and note the now-unused keys in `.env.example`
  rather than silently orphaning them.

Either way the account itself is never deleted from the backend — other people's local `.env` files
point at it.

### Shapes that are WRONG — all four shipped, all four were removed

```ts
// ✗ credentials from the data file. Two sources of truth for one generated value.
const fixture = <screen>Data.<screen>Account;
account ??= { email: await createAccountViaApi({ email: fixture.generateEmail(), ... }), … };

// ✗ the caller holding the password. The helper generated it — make it RETURN it.
//   The same string is written twice with nothing enforcing that the two stay equal.
account ??= { email: await createAccountViaApi({ email, password: fixture.password }), password: fixture.password };

// ✗ identity fields the spec restates. No test reads a name or a zipcode back;
//   the helper defaults them.
await createAccountViaApi({ email, firstName: "…", lastName: "…", password, zipcode: "…" });

// ✗ a wrapper in the spec, or a second helper, that only forwards to createAccountViaApi.
//   One way to create an account, not two.
async function provisionAccount(prefix) { … }
```

The test to apply at the call site: **"is the caller repeating something the helper already knows?"**
If yes, the helper should be returning it, not the caller re-declaring it.

### What the spec DOES keep

Two things, both irreducible:

1. **The prefix** — this suite's own tag, so the accounts it leaves behind stay attributable.
2. **The comment** next to the memoised variable: why this suite has its own account rather than the
   shared `*_LOGIN_*` one, and why ONE account covers every case (Step 0). That comment is the only
   thing stopping the next person re-pointing the suite at the shared fixture.

### The prefix, and the two entry points

`createAccountViaApi(prefix)` generates `<prefix>+${stamp}@example.com` / `Auto@${stamp}`.

- **Pick a distinctive prefix per spec** (`wlesstest`, `delacct`). **Every run leaves a permanent
  account behind** — nothing deletes them, so this pattern accumulates dev-backend accounts for as
  long as it is used. That is accepted, and worth knowing before someone reports it as a leak; the
  prefix is what keeps them attributable and is what any future bulk cleanup will key on.
- **No `.env` keys.** Both values are generated, so there is nothing to inject and nothing to keep
  out of the repo. `CLAUDE.md`'s "credentials resolve from `process.env` only" guards accounts that
  exist independently of the run and whose password is a real secret; this one is created, used and
  abandoned by the suite. Note that in `.env.example` so nobody adds a `*_LOGIN_*` pair later.
- **Email convention:** `<prefix>+${Date.now()}@example.com` matches the repo's existing generators
  (`signup.data.ts` ×3, `delete-account.data.ts`; one older one uses `@test.com`). Plus-addressing
  and `@example.com` are BACKEND-PROVEN — those generators feed passing signup tests, so the address
  form needs no re-litigating.

**`createAccountWithCredentials(account, identity)` is the second entry point**, for when the exact
values are the point — re-registering a SPECIFIC deleted address to prove the backend freed it
(`delete-account.spec.ts` T541/T542), or reusing one password across several accounts in one test.

Two functions, not one with optional overrides. Folding them together produced a `prefix` argument
that silently did nothing whenever an email was also passed — `overrides.email ?? generated.email`,
two ways to say what the address is with no signature saying which wins. **A defaulting `??` chain
between two parameters that mean the same thing is the smell**; splitting the entry point is the fix,
and each one then has exactly one source.

Both take an optional `ApiIdentity` (`firstName` / `lastName` / `zipcode`) which defaults inside the
helper. Pass it ONLY where a case asserts on that field's own value — no test reads a name or a
zipcode back today, and restating constants a suite never asserts is exactly the drift that made the
old five-field call site worth deleting.

**If you are changing the helper itself:** the password must be a STRING carrying
upper/lower/digit/symbol — a bare `Date.now()` is a number and fails both `CreatedAccount["password"]` at
compile time and the backend policy at run time — and it must be generated once alongside the email,
never recomputed per read. Signup and the login after it must see the same value.

---

## Step 1b — Delete the account when its cases finish

Creating per run without deleting is a leak that grows. `createAccountViaApi` used to leave a
permanent account on the dev backend every single run — the prefix convention kept them
*attributable*, not absent.

They are not inert, either. Each account the app logs into leaves a **saved-account tile** on the
device, and clearing that backlog costs ~12s per tile in whichever test next reaches the multi-account
screen. Measured on Goal Settings: five tiles, ~60s, landing on a case with nothing to do with them.

```ts
export async function deleteAccountViaApi(accessToken: string): Promise<void> {
  await apiDelete("deleteAccountViaApi", "account/", accessToken);
}
```

`DELETE /account/` with Bearer auth and **no body** — read off the app's own Delete Account
(`AccountRepositoryAPI`: `send(.deleteAccount, method: .delete, body: EmptyBody(), needsAuth: true)`).
The endpoint takes no id; it deletes whoever the token identifies. Mine the verb from the app, never
guess it.

### One `after` per account, not one per file

**The boundary is the account's cases, not the spec.** A single root-level `after` keeps the first
block's account alive on the backend through every later block — which is what the first version of
this did.

```ts
describe("Goal Settings - Login", function () {
  before(async function () { this.timeout(240000); await ensureLoginAccount(); await resetToCleanLanding(); });
  after(async function ()  { this.timeout(60000);  await deleteProvisionedAccounts(); });
  // …38 cases
});

describe("…Signup Flow", () => {
  describe("no goal ever set", () => {
    before(async function () { this.timeout(120000); await ensureNoGoalAccount(); });
    after(async function ()  { this.timeout(60000);  await deleteProvisionedAccounts(); });
    // …3 cases
  });
  describe("maintain goal saved at signup", () => {
    after(async function () { this.timeout(60000); await deleteProvisionedAccounts(); });
    // …1 case, which provisions its own account in-test
  });
});
```

Which yields exactly: **create → run → delete, create → run → delete, create → run → delete.**

The registry is module-scope and the drain **splices** it, so each `after` removes exactly the
accounts registered since the last one — blocks run in order, so nothing earlier is left:

```ts
const provisionedAccounts: { email: string; token: string }[] = [];

async function deleteProvisionedAccounts(): Promise<void> {
  for (const { email, token } of provisionedAccounts.splice(0)) {
    await deleteAccountViaApi(token).catch(cleanupFailed(`deleteAccountViaApi for ${email} — left on the backend, clear it by its prefix`));
  }
}
```

Four things that are deliberate:

- **`provisionAccount` always fetches a token**, even when it has nothing to arrange — the token is
  what the teardown deletes with. One ~0.5s call. Getting it lazily in `after` instead means logging
  in during teardown, which is where a failure is least welcome and most likely.
- **Each delete is swallowed independently** through `cleanupFailed`. A backend that refuses one
  delete must neither red a green run nor stop the others being cleaned.
- **`after`, not a `finally` in a test** — it runs on pass, fail and throw.
- **State the limit.** `after` cannot run if the PROCESS dies: a killed run, a crashed worker, a
  session failure that takes the runner down. Those still leak, and the prefix is what finds them.
  Say so in the comment rather than implying the leak is closed.

**An account whose goal state IS the case's subject stays provisioned in-test.** Moving it into a
`before` would arrange away the thing being asserted. Its `after` still deletes it, because the
registry is what gets drained.

---

## Step 1c — Make the `before` explicit in the spec

If a suite-hook helper registers the `before`, the provisioning is real but **invisible** — the spec
shows a helper call and nothing about the account its cases run on.

Split the provisioning out of the login function and call it from the spec's own `before`, registered
**before** the helper call. Mocha runs `before` hooks in registration order, so yours provisions and
the helper's then finds the account already made and only signs in.

```ts
before(async function () { this.timeout(240000); await ensureLoginAccount(); });
useMyWeightLoginSuite(loginWithValidCredentials);
```

Have `ensureXAccount()` **return** the account, so callers need no `!` assertion.

**Keep the `??=` guard, and know why it is not laziness:** a suite hook's `beforeEach` recovery tier
calls the login function AGAIN when a session drops. Without the guard that second call provisions a
SECOND account mid-run — silently, because every case sets the state it needs, so results are simply
attributed to an account no one meant to test.

---

## Step 1d — Start from a clean Landing

The block otherwise inherits whatever the last run left on the device. The dangerous shape is not a
crash: a `beforeEach` that opens Settings can **succeed against the wrong account** if the app resumed
signed into an earlier one, and the first cases then assert on someone else's state.

```ts
await resetToCleanLanding();   // restart → log out if on a dashboard → clear tiles → require Landing
```

**Reuse it, do not write one.** `AuthHelper.resetToCleanLanding` already does exactly this and the BLE
specs already call it from their own `before`, for the reason this step exists: *a suite that adds
three accounts per run fills the tile roster on a schedule, and clearing here rather than detecting a
symptom mid-run is what makes the suite repeatable.*

- **The strict reset**, not `resetToLoggedOutScreen`. That one accepts My Accounts as a resting state
  because `delete-account.spec.ts` legitimately re-creates a tile by logging in. If your accounts are
  fresh per run and deleted in `after`, requiring the clean Landing is the correct postcondition.
- **Provision first, reset second.** Provisioning is API-only and fails in seconds naming an
  unreachable backend; resetting first spends a minute of app restarts before the same error.
- **Check whether the block already gets it.** `usePhase2SignupSuite`'s `beforeEach` already restarts
  and clears the multi-account screen before every test — adding it there duplicates work. The gap is
  a hook that only restarts on its RECOVERY tier.
- **Know the caveat you are accepting.** `clearSavedAccountsToLanding` is documented as unreliable on
  iOS and as fighting Phase-2 keep-accounts behaviour (`AuthHelper.loginAs`, `logout.spec.ts`, MA-T520).
  At the START of a run nothing depends on kept accounts, which is what makes it safe here and not in
  a logout path. If a `before all` fails on iOS, look here first.

---

## Step 2 — Arrange only what the tests cannot force

Only for shapes Step 0 identified. Write endpoints live in
`/Users/abdurrahman/GG Project/meApp/iOS/meApp/Domain/Models/API/EndPoints.swift`; the matching
`*Store.swift` shows the exact payload the app sends. **Mine it from there rather than guessing** —
that is how `createAccountViaApi`'s payload was built (read off `SignupViewModel.buildSignupRequest`).

⚠ **`loginViaApi`, `setGoalViaApi`, `addWeightEntryViaApi` and the shared `apiPost` exist only on the
`goal-2604` branch, uncommitted — NOT on `develop`.** A spec using them from a branch off `develop`
will not compile. Check first; either wait for MOB-2604 to merge or build on `createAccountViaApi`
alone. When they do land, extend beside them — never add a new helper file.

**Only for arrangement.** If the test's subject genuinely *is* signup or login, keep driving the UI —
otherwise you are asserting that the backend works, not that the app does.

**Verify the shape by reading the account back.** A 2xx does not prove the state landed. No read-back
helper exists yet — do it inline:

```ts
const r = await fetch(`${apiBaseUrl()}account/`, { headers: { Authorization: `Bearer ${token}` } });
const a = await r.json();   // goalType / goalWeight / initialWeight are TOP-LEVEL fields
```

**Weight values are stored units = display × 10.** 150.0 lb is `1500`; passing `150` silently
arranges 15.0 lb and reads downstream as an app bug.

⚠ **Which number a UI helper wants is PER HELPER — check its doc-comment, do not assume.** The two
kinds look identical at the call site and fail in opposite directions:

- Some take the **pre-shifted digit string**, because the app's Compose field does the shifting.
  `GoalSettingsPage.enterGoalWeight("1500")` renders **150.0** — so here the UI and the API want the
  same number, and "correcting" it to `150` renders 15.0 and leaves SAVE disabled.
- Others take a **display value** and shift it themselves. Pre-shifting those double-shifts:
  `"1600"` becomes 16000, the field lands on 0.0, SAVE stays disabled, and the next navigation raises
  "Your entry has not been saved!" — which is what broke **MA-T542 (Delete Account — data erased and
  absent on re-registration)** on the 17 Pro Max sim. Note that is a Delete Account flow, not a Goal
  Settings one; the trap travels with the helper, not the screen.

Prefer the branded `ShiftedWeight` type and `decimalShift()` in `test/data/profile-settings.data.ts`
over hand-written digits — the type exists precisely because no runtime check can tell a shifted
`"1500"` from a display `"1500"`.

---

## Step 3 — Restore within the run

A fresh account per run stops contamination **between** runs. It does nothing about **within** a run.
One unrestored unit change cost 5 unrelated red tests on Goal Settings.

Every test that mutates global state — units, saved settings, toggles — restores it in a `finally`.
The restore must be **idempotent** (skip if already correct) and **verified** (re-read, throw if it
did not take), routed through `cleanupFailed(ctx)` from `test/helpers/cleanup.ts` so a failing
restore cannot replace the real failure.

---

## Step 4 — What a fresh account actually looks like

- **No weight readings.** Any case that needs history still needs seeding — a fresh account does not
  provide it. Cases asserting a computed delta will fall back to a proxy assertion without it.
- **Default units are imperial** (`imperialLbDecimal`), so a "current unit is lbs" branch is the one
  that runs.
- **First-run onboarding modals are possible** — "NEW: Scrollable Graph", "NEW: Add Multiple
  Accounts", "Set a Goal", "New Scale Discovered". `loginAs` → `dismissDashboardPopupIfPresent` and
  `openSettings` → `dismissSettingsPopupIfPresent` already handle the known ones, with
  device-verified comments. **Do not add speculative handling** — let a run tell you. Writing modal
  code from theory is the same mistake as writing a `TODO(MOB-1099)` claiming an id is absent when it
  had already shipped.

---

## Step 5a — Kill hook failures at their source

A `before all` timeout cancels every case in the block. It is a **setup** failure, and the fix is
never a retry — `mochaOpts.retries` is 0 on purpose: *"auto-retry can mask real regressions; infra
flakiness is fixed at its source."*

### The rule that catches most of them

**A client-side timeout bounds a RETRY LOOP, not a request already in flight.**

`isDisplayedSafe(el, 3000)` will happily sit for 52 seconds if the single `findElement` underneath it
stalls. Measured on an iPhone Xs: one `$("~Not Now")` took **52s**, and because the dashboard-wait
loop re-probed every pass it kept paying it until the 240s hook budget was gone — twice, as a
suite-wide cancellation.

Why that probe is the expensive one: on iOS an accessibility-id lookup for an element that is
**usually absent** walks the whole tree and can sit behind WDA's quiescence gate. The *absent* case is
the slow case, which is the opposite of the intuition.

### The fix shape: give the expensive probe its own deadline

```ts
const deadline = Date.now() + timeout;
const popupProbeDeadline = Date.now() + Math.min(TIMEOUTS.DASHBOARD_POPUP_PROBE, Math.floor(timeout / 2));
while (Date.now() < deadline) {
  if (await cheapCheck()) return;
  if (Date.now() < popupProbeDeadline) { await expensiveProbes(); }
  await driver.pause(1000);
}
```

The load-bearing consequence: **one stall pushes the clock past the probe deadline, so probing stops
for the rest of the wait** and the loop degrades to the cheap check it opens with. A stall costs the
run its time ONCE, never repeatedly. Nothing is lost when the thing probed for is a first-render event.

### Other hook-failure causes worth knowing

- **An in-body `this.timeout()` cannot RAISE a test's budget.** `@wdio/utils` races the body against a
  timer whose duration is read BEFORE the body runs, so an in-body call moves Mocha's clock while
  WebdriverIO's stays at `mochaOpts.timeout`. The test dies with a bare `Error: Timeout`. Only a
  **describe-level** `this.timeout()` lands in time, and it needs `function`, not an arrow.
- **Scope that budget to the case that needs it** — a nested `describe` around the one slow case.
  Putting 900s on a parent block gives ~37 fast cases a 15-minute ceiling, so a genuinely hung one
  burns 15 minutes before reporting.
- **A fresh account's first login is the slowest login there is** — it pays the one-time intro modals
  ("NEW: Scrollable Graph", "NEW: Add Multiple Accounts"). Budget the hook for that, not for a warm one.
- **Read the log before concluding.** If the account was created and the credentials typed,
  provisioning worked and something after it ran out of budget. Never call it a failing test.

---

## Step 5b — Kill the UiAutomator / instrumentation crash

`instrumentation process is not running (probably crashed)` is **not the app**, and no amount of spec
hardening fixes it — the cause is already present before the suite starts.

**Android allows ONE UiAutomation connection at a time.** A leftover
`io.appium.uiautomator2.server` — from a crashed run, or an `appium-mcp` session that was never
cleanly deleted — keeps that slot, and the next wdio UiA2 server collides with it. The tell in
`logcat -b crash` is a `registerUiTestAutomationService` RemoteException or
`Error while disconnecting UiAutomation@…`.

**Deleting an Appium session does NOT stop the on-device process.** Verified on a Galaxy Tab S10 FE:
the server sat orphaned for 35 minutes after an appium-mcp session whose Appium session had been
deleted. Also seen on the A55 during switch-account work.

The guard belongs in `scripts/preflight.js`, not the spec:

```js
const uiaProcess = adbShellGrep(["ps", "-A"], "io.appium.uiautomator2.server");
if (uiaProcess && !appiumIsListening()) {
  adbExec(["shell", "am", "force-stop", "io.appium.uiautomator2.server"]);
  adbExec(["shell", "am", "force-stop", "io.appium.uiautomator2.server.test"]);
  // still there → FAIL with the reboot instruction; the collision otherwise surfaces mid-suite
}
```

- **Only when no Appium is listening on 47xx.** With one alive the process is legitimately in use and
  killing it breaks the run that started it.
- **Fail, don't warn, if the slot cannot be released** — a reboot clears it, and the alternative is a
  mid-suite crash.
- **Report a live `appium-mcp`, don't kill it** — it may be an interactive session. It both takes that
  slot and SIGINTs iOS runs.
- **The second known cause is spec SEQUENCE:** running a heavy BLE spec immediately before another
  crashed UiAutomator2 in `loginAs` — restarts, adb permission revokes and BT toggles destabilise the
  next session. That one is not fixable in either spec; run it isolated.
- **Leave no residue yourself.** After any `appium-mcp` session: delete the session AND check
  `adb shell ps -A | grep uiautomator`.

---

## Step 7 — Values live in the data file

**The spec calls methods. It does not hold values.** A weight, a goal, a threshold in the spec is a
value with no name and no single owner.

```ts
await setCurrentWeightViaApi(1900);                                  // ✗
await setCurrentWeightViaApi(profileSettingsData.apiWeights.weight190); // ✓
```

**API values are a DIFFERENT KIND from UI values, and must not be shared.** The trap is that they
coincide numerically:

| | Type | Goes to | Example |
|---|---|---|---|
| `startingWeights` / `manualEntries` | branded `ShiftedWeight` **string** | a Compose field that does its own ×10 shift | `decimalShift(150)` → `"1500"` |
| `apiWeights` | plain **number** (stored units) | `POST /entries` | `stored(150)` → `1500` |

Sharing them lets a string reach the API, or a stored number reach a UI field and **double-shift** —
a documented past defect where `"1900"` reached the device as `"19000"` and rendered 1900.0 lb.
Express the ×10 rule once (`stored()` beside `decimalShift()`), never as a literal.

A value derived from the data file for a diagnostic message is fine in the spec — that is formatting,
not test data.

---

## Step 8 — Remove the waiting waste

Record the baseline wall-clock first, then take out what the cases do not need:

- **`pause()` used as a wait** — replace with a condition. A documented settle after an animation with
  no observable end-state is accepted; a guess before a `click` is not.
- **A per-test `restartApp()` in `beforeEach`** — every case pays a full app restart. Ask which cases
  actually need a fresh process, and move it to those. On a suite that also does a full signup per
  test, this is the single biggest line item.
- **UI steps used only to seed data** — that is Step 2's API path.
- **Probes that can only expire.** A popup guard for an event that can no longer happen (because the
  arrangement now goes over the API) costs its full timeout every time and never fires. Removing one
  such pair cut ~8s per case, and one of them was actively harmful: its handler cleared the very goal
  the next assertion depended on.
- **OCR where a normal selector works.**

Report before/after. And do not confuse a *faster* run with a *fixed* one: if unrelated tests also
got faster, the gain is device variance, not your change.

---

## Step 9 — Automation ids, not text

Replace text-based lookups with the app's own id — `~accessibilityIdentifier` on iOS,
`Modifier.testTag` (a `resource-id`) on Android. Copy-pinned selectors are this app's most common dead
selector **and they fail silently**: a not-found reads as `false`, indistinguishable from the element
being genuinely absent.

**Verify every id on a live tree before adopting it.** Dump `getPageSource()` and check the id
resolves to **exactly one** node. This is not ceremony:

> Adopting `~alert_danger_button` for a dialog's confirm — copied from a sibling page object that uses
> it for the same shared component — would have shipped a not-found. On that dialog it returns
> **count 0**; the real id is `alert_primary_button`. Only the dump caught it, and the failure would
> have been a silent no-op leaving the dialog over the screen.

- **Fix the class, not the cited line.** If the iOS arm was on copy, read the Android arm too — it
  usually is as well, often with a deep `ancestor::` walk that also goes.
- **Generic component ids are fine when unambiguous.** `dialog_primary_button` / `alert_primary_button`
  are shared roles; they resolve to one node because one dialog is on screen at a time. Say that in the
  comment.
- **Keep copy where copy IS the identity.** Detecting *which* dialog is showing, or asserting an error
  message, is a copy assertion — the ids are for the controls. `dialog_title` holding "Confirm!" for
  every dialog identifies nothing.
- **Where the app ships no id, raise the app-side ask** (iOS `accessibilityIdentifier`, Android
  `Modifier.testTag`) and leave `// TODO(<TICKET>)` **at the getter**, naming the ticket. A missing id
  is tracked debt, not a defect to work around silently.
- **Read the id's NAME as evidence.** A mode-qualified name (`goal_maintain_distance`) probably is
  mode-specific — expect a sibling for the other mode rather than concluding the id is missing.

---

## Step 10 — Run it and prove it

**Probe the API path FIRST, before committing to a full run.** Provisioning happens in `before`, and
a throw there cancels every case in the describe — the most expensive place in the suite to discover
a bad payload or an unreachable backend. A ~5s standalone script proves it for the price of nothing:

```ts
import "dotenv/config";   // wdio loads .env for you; a bare ts-node script does NOT
import { createAccountViaApi } from "./test/helpers/AuthHelper";
createAccountViaApi("probe")
  .then((a) => console.log("OK", a.email))
  .catch((e) => { console.error("FAILED:", e.message); process.exit(1); });
```

```sh
npx ts-node --compiler-options '{"module":"commonjs"}' ./probe.ts && rm probe.ts
```

Then all cases in one pass, in the background. The stabilise ACs want BOTH platforms, and isolated
ports let them run at once:

```sh
cd "<worktree>"
# Android — ANDROID_HOME must be EXPORTED, not merely on PATH.
# Adding platform-tools to PATH is NOT enough: the UiAutomator2 driver reads the variable itself, and
# without it every command fails 500 with "Neither ANDROID_HOME nor ANDROID_SDK_ROOT was exported" —
# which reads like a device problem, not a shell one. Cost a full run to rediscover.
export ANDROID_HOME="$HOME/Library/Android/sdk"; export ANDROID_SDK_ROOT="$ANDROID_HOME"
export PATH="$PATH:$ANDROID_HOME/platform-tools"
APPIUM_PORT=4736 APPIUM_SYSTEM_PORT=8236 ANDROID_DEVICE_UDID=<serial> \
  npx wdio run ./config/wdio.android.conf.ts --spec test/specs/<spec>.spec.ts > <log> 2>&1

# iOS — IOS_DEVICE_NAME must match a `name` in config/capabilities.json's ios_devices
IOS_DEVICE_NAME="iPhone 17 Pro Max sim" APPIUM_PORT=4744 WDA_LOCAL_PORT=8111 \
  npx wdio run ./config/wdio.ios.conf.ts --spec test/specs/<spec>.spec.ts > <log> 2>&1
```

**Use nvm's node, not Homebrew's.** Homebrew node is broken on this machine (a missing
`libllhttp` dylib) and aborts with exit 134 — which surfaces as a lint or gate failure, not an
environment one. `export PATH="$HOME/.nvm/versions/node/<ver>/bin:$PATH"` first.

**Run pre-flight before the suite** (Step 5b): it clears a stale UiAutomation slot, and that failure
otherwise appears mid-suite as a crashed session.

- **Ask before using any device**, and check nothing else holds it. `pgrep -f "wdio run"` is not
  enough on its own — a dead run leaves an Appium server and, on a simulator, a WebDriverAgent
  holding the ports. Check `lsof -nP -iTCP -sTCP:LISTEN | grep -E ":(<ports>) "` too, and kill only
  orphans you can attribute.
- **Background the WAITING, not just the launch.** One `run_in_background` call that blocks on the
  pid and prints the summary when it exits. A test run has ONE outcome worth reporting, so never use
  a per-occurrence watcher for it — a wdio log emits `error: 'no such element'` for every negative
  probe, which floods as noise. There is no live per-test output either: wdio's spec reporter prints
  only at the end, so an empty log mid-run means nothing is wrong.
- Report pass/fail, and for each failure whether it is a test defect, a fixture defect, or an app
  defect.

**A `before all` timeout is a setup failure, not a result** — the suite never started, so it says
nothing about the change. Read the log's last commands before concluding anything: if the account was
created and the credentials were typed, provisioning worked and something after it ran out of budget.
The usual cause on a long-lived simulator is accumulated saved-account tiles, which `loginAs` sweeps
one at a time; a retry, or clearing the simulator's saved accounts, is the fix. Never treat it as a
failing test and never "fix" it by weakening an assertion.

---

## Boundaries

- **Never run or commit without explicit approval.** A device run needs its own go-ahead each time.
- **Scope, and it is wider than the account work.** The spec, its data file, `.env.example`, the
  screen's page object, and `scripts/preflight.js` for the Step 5b guard. Anything beyond that — a
  shared helper, another screen's spec — **say so and get a ruling first.** Do not widen silently.
- **The data file is in scope to hold the screen's VALUES and to REMOVE an account fixture — never to
  add one.** Account values in `<spec>.data.ts` or `.env` is the regression this skill prevents.
- **A shared helper is the highest-risk edit in this skill, and the most tempting.** `waitForDashboard`
  and `AuthHelper`'s hooks are used by every suite; a fix that is right for your screen can break four
  others. Prefer a ticket over a tail-end edit, and if you do change one:
  - check every caller, including the ones inside the same file (a `grep … | grep -v AuthHelper` hides them);
  - type-check the branch **merged with develop**, not the branch alone — CI checks the merge commit;
  - re-run BOTH platforms, not just the one you were debugging.
- **Never weaken an assertion to get green.** A real divergence stays red as an `expectedRed` with a
  tracked `MOB-` key. "Passes every time" means the flake is gone, not the check.
- **Verify on device before committing.** `tsc` and lint are not the gate, and a green run at an old
  SHA is not evidence for a new one.
- **State what you did not verify.** A fix whose failure mode you could not reproduce is unproven;
  say so rather than implying the run covered it.
