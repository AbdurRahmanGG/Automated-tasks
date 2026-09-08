---
name: verify-testtags
description: Verify on a live Android device which Compose testTags / accessibility ids the installed meApp build actually publishes, screen by screen, and compare them against what the E2E suite targets. Use when the user says "verify the testtags", "check which ids are on this build", "is this screen tagged", "verify MOB-1491 / MOB-1131 / MOB-2123 coverage", or asks whether an id resolves on device before filing a dev ticket or migrating a selector.
---

# /verify-testtags

Answer one question with device evidence: **which identifiers does the installed Android build
actually publish on this screen, and which ones does the test suite still key on copy?**

```
/verify-testtags                     # pick a device, walk the screens interactively
/verify-testtags login               # verify one screen
/verify-testtags settings dashboard  # verify several
```

> Runs from any directory. Never rely on the shell's cwd — the script resolves every path from
> `__file__`, and this file uses absolute paths.

Script: `/Users/abdurrahman/Public/Automated-tasks/.claude/skills/verify-testtags/verify_testtags.py`
Catalog: `catalog.json` in the same folder — 28 screens, seeded from `meAppTest/docs/locator-testtag-map.md`.

---

## The one rule this skill exists to enforce

**A missing id and a broken instrument look identical in a dump.**

A Compose `Modifier.testTag("x")` reaches Appium as a `resource-id` *only* when
`testTagsAsResourceId = true` is set at or above that node's **window** root. If that flag is off,
if the build is not the tagged one, if a Compose modal is covering the screen, or if the device is
simply on a different screen — the dump comes back with no ids, and "the app is untagged" is
indistinguishable from "I measured wrong".

So the script **refuses to report absence** until at least one already-known-shipped id from that
screen appears in the dump. No sentinel, no verdict: it prints `INCONCLUSIVE` and tells you to fix
the instrument. Never file a dev ticket, never edit the map, and never write "Android has no tags"
in a Jira comment off an inconclusive run.

This is the same discipline as the OCR work in `meAppTest/CLAUDE.md`: an unread frame is not
evidence of absence.

---

## Step 1 — Pick the device, and ask first

```bash
python3 /Users/abdurrahman/Public/Automated-tasks/.claude/skills/verify-testtags/verify_testtags.py devices
```

**Ask the user before using any attached device.** Two standing constraints:

- **Samsung S21 FE — do not touch.** It runs a different branch.
- **The A55 is shared.** Before claiming it, probe for someone else's session:
  `adb -s <serial> shell ps | grep uiautomator` and check ports `472x` are free.

Name the device you intend to use and wait for a yes.

## Step 2 — Identify the build, before you trust anything it says

```bash
… verify_testtags.py build --serial <serial>
```

Two things decide whether the run means anything:

- **`versionCode` is not a build identity in this app** — 810000 / 5.1.0 is reused across many
  builds. `lastUpdateTime` is what tells builds apart. If in doubt, reinstall rather than assume.
- **`debuggable`** — MOB-1099 gates `exposeTestTagsAsResourceId()` behind DEBUG. On a release build
  every id reads as absent and the audit is meaningless. The script warns; heed it.

## Step 3 — Drive the app to the screen

Use **appium-mcp**, not raw curl against the Appium REST API. If no session is live, run
`/appium-connect --platform android` first.

Two Android-specific traps to clear before dumping:

- **A Compose modal strips the screen behind it from the accessibility tree.** The screenshot shows
  the content; the tree does not. Dismiss the modal, *then* dump — or dump the modal deliberately,
  because a `Dialog` / `Popup` / `ModalBottomSheet` is its **own window root** and needs
  `exposeTestTagsAsResourceId()` applied there separately. That is the single most common reason a
  correctly-tagged control is invisible.
- **Nag dialogs** ("Unable to scan devices!", notifications-disabled) sit on top of the screen and
  will make the whole thing read as untagged.

## Step 4 — Verify

```bash
… verify_testtags.py verify --serial <serial> --screen login
… verify_testtags.py verify --serial <serial> --screen settings --json   # machine-readable
… verify_testtags.py dump   --serial <serial>                            # raw: every bare id on screen
```

`verify` reports six things, and each one means something different:

| Bucket | What it means | What to do |
|---|---|---|
| ✅ present as expected | catalog and device agree | nothing |
| ❌ expected but absent | catalog says shipped, device disagrees | **only trustworthy if exposure was confirmed** — then it's a real regression or a stale catalog entry |
| 🎉 iOS-only id that IS on Android | Android shipped it since the map was built | migrate the selector now — no dev work needed |
| 🟠 iOS-only, still absent | the genuine Android dev ask | this is what belongs in a MOB-1491 child ticket |
| ⚠️ not unique | one id matches several nodes | violates the ACs on every testTag ticket — file it; the selector needs a derived `<row>_<stableId>` |
| 🔵 undocumented | on device, not in the catalog | good news — add it to the catalog and the map |

## Step 5 — The saved locator files

Every `verify` run writes **one JSON per screen** to
`/Users/abdurrahman/GG Project/meAppTest/reports/locators/Android_locators/<screen>.json`
(iOS: `.../reports/locators/iOS_locators/`). Override with `LOCATORS_ROOT`, or per-platform with
`ANDROID_LOCATORS_DIR` / `IOS_LOCATORS_DIR`; skip with `--no-save`. Plus a rolled-up `_index.json`.

> **Moved 2026-08-25.** These folders used to live under `Automated-tasks/`. They now sit in the
> meAppTest repo next to the suite that consumes them. They were never git-tracked in
> Automated-tasks, so nothing is recoverable from that history — if a capture is missing, re-run
> the verify rather than hunting for it. Jira comments written before that date cite the old path.

Each file holds every resource-id the device published on that screen:

```jsonc
{
  "screen": "login", "page_object": "login.page.ts",
  "captured_at": "…", "build": { "model": "…", "version_name": "5.1.0",
                                 "last_update_time": "…", "debuggable": true },
  "exposure_confirmed": true, "sentinels_seen": ["login_email_field", …],
  "counts": { "nodes": 412, "resource_ids": 23, "testtag_shaped": 19,
              "not_unique": 1, "untagged_interactive": 7 },
  "verdict": { "present": [], "missing": [], "ios_only_now_on_android": [],
               "ios_only_still_missing": [], "duplicated": {}, "undocumented": [] },
  "locators": [{ "id": "login_email_field", "kind": "testtag", "count": 1, "unique": true,
                 "class": "android.widget.EditText", "content_desc": null, "text": null,
                 "clickable": true, "enabled": true, "bounds": "[…]", "in_catalog": true,
                 "selector": "android=new UiSelector().resourceId(\"login_email_field\")" }],
  "untagged_interactive_controls": [{ "class": "android.widget.Button",
                                      "text": "FORGOT PASSWORD?", "bounds": "[…]" }]
}
```

Three things about this file are deliberate:

- **`selector` is copy-pasteable into a page object.** Compose testTags surface as **bare**
  resource-ids with no package prefix, so they need `new UiSelector().resourceId("…")` — the `id`
  strategy returns nothing for them. The file emits the form that works.
- **`untagged_interactive_controls` is the point, not filler.** Clickable nodes with a label and no
  id are the population this epic exists to shrink. A file listing only the wins cannot show
  progress or size the remaining ask.
- **`exposure_confirmed` travels with the data.** A capture where it is `false` must never be read
  as coverage — it means the instrument was not proven, so every empty list in it is unknown, not
  zero. Re-run before using such a file for anything.

`… verify_testtags.py index` rebuilds `_index.json` from whatever is on disk.

## Step 6 — Write the result down where it counts

- **Update `meAppTest/docs/locator-testtag-map.md`** for anything that moved, and note the device,
  Android version, app version and `lastUpdateTime` you verified against. A map without provenance
  decays into a guess.
- **Never generalise from one device.** An id present on a tablet is not proof for a phone, and vice
  versa — the aspect ratio and density differ enough to change what composes.
- **On a Jira comment**, quote the evidence: device, build, screen, and the exact ids. "Verified on
  device" without those is not verification.

---

## Adding a screen to the catalog

`catalog.json` is `screen -> { page_object, android_shipped, ios_only_needs_android, device_verified }`.

- `android_shipped` — ids an Android selector in the suite already resolves by
- `ios_only_needs_android` — ids iOS publishes with no Android counterpart (the ask list)
- `device_verified` — ids confirmed on real hardware in a previous session

`device_verified` + `android_shipped` are the sentinel pool, so a screen with an empty pool can
never confirm exposure — seed it with at least one id you have personally seen in a dump.

## After adding or renaming this skill

```bash
/Users/abdurrahman/Public/Automated-tasks/link-global.sh
```
Then restart Claude Code. Content edits are live through the symlink and need no re-run.
