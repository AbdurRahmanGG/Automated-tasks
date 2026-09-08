#!/usr/bin/env python3
"""Verify Compose testTags / accessibility ids on a LIVE Android meApp build.

Dumps the current screen's view hierarchy from a connected device, extracts every
resource-id, and compares it against the expected catalog for that screen.

The whole point is to make a NULL RESULT trustworthy. A missing id and a build with
testTag exposure switched off look identical in a dump, so this refuses to report
"absent" until a sentinel id proves the instrument works.

Never depends on the shell's cwd — every path resolves from __file__.

Usage
  verify_testtags.py devices
  verify_testtags.py screens
  verify_testtags.py dump   --serial <s> [--out <file>]
  verify_testtags.py verify --serial <s> --screen login [--dump <file>] [--json]
  verify_testtags.py build  --serial <s>
"""
import argparse, json, os, re, subprocess, sys, time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(HERE, "catalog.json")
PKG = os.environ.get("MEAPP_PACKAGE", "com.dmdbrands.gurus.weight")

# Every verified screen is exported here as <screen>.json — one file per screen, holding
# every resource-id the device actually published. Override with ANDROID_LOCATORS_DIR.
# Moved 2026-08-25 out of Automated-tasks/ into the meAppTest repo, so the captures sit
# next to the suite that consumes them. Kept env-overridable.
LOCATORS_ROOT = os.environ.get(
    "LOCATORS_ROOT",
    "/Users/abdurrahman/GG Project/meAppTest/reports/locators",
)
LOCATORS_DIR = os.environ.get(
    "ANDROID_LOCATORS_DIR",
    os.path.join(LOCATORS_ROOT, "Android_locators"),
)

# A Compose testTag surfaces as a BARE resource-id (no package prefix). Anything with a
# package prefix is a real Android resource or an OS surface, not an app testTag.
#
# Later segments may be camelCase, because a DERIVED tag interpolates a raw enum name:
# signup_device_card_weightScale, signup_device_card_babyScale, dashboard_metric_card_bodyFat.
# An all-lowercase pattern silently drops those — they then read as untagged controls and
# the screen looks worse than it is. Verified on device 2026-08-14.
BARE = re.compile(r"^[a-z][a-z0-9]*(_[a-zA-Z0-9]+)+$")


def sh(cmd, timeout=60):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def adb(serial, *args, timeout=60):
    base = ["adb"] + (["-s", serial] if serial else []) + list(args)
    return sh(base, timeout=timeout)


def load_catalog():
    with open(CATALOG, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- iOS
# iOS reports accessibilityIdentifier as `name` — but when NO identifier is set it falls back
# to the visible label. So a `name` is only an identifier if it LOOKS like one; otherwise it is
# copy wearing an id's clothing, and a selector built on it fails exactly like a text selector.
IOS_LOCATORS_DIR = os.environ.get(
    "IOS_LOCATORS_DIR",
    os.path.join(LOCATORS_ROOT, "iOS_locators"),
)
IOS_INTERACTIVE = {"XCUIElementTypeButton", "XCUIElementTypeTextField",
                   "XCUIElementTypeSecureTextField", "XCUIElementTypeSwitch",
                   "XCUIElementTypeCell", "XCUIElementTypeLink", "XCUIElementTypeSlider",
                   "XCUIElementTypePickerWheel", "XCUIElementTypeSegmentedControl",
                   "XCUIElementTypeTextView", "XCUIElementTypeCheckBox"}


def ios_source(base, sid):
    import urllib.request
    with urllib.request.urlopen(f"{base}/session/{sid}/source", timeout=120) as r:
        return json.loads(r.read().decode())["value"]


# The on-screen keyboard and other system chrome are NOT the app's controls. Counting their
# buttons as "untagged" makes every text-entry screen look broken and buries the real gaps.
IOS_SYSTEM_SUBTREES = {"XCUIElementTypeKeyboard", "XCUIElementTypeStatusBar",
                       "XCUIElementTypeTouchBar"}
# On iOS 26 some keyboard affordances sit OUTSIDE the Keyboard subtree, so a structural filter
# alone still leaks them. These names are the system's, never the app's.
IOS_SYSTEM_NAMES = {"Next keyboard", "dictation", "Dictate", "shift", "emoji", "delete",
                    "more", "space", "return", "Undo", "Redo", "Paste"}


def parse_ios_nodes(xml):
    root = ET.fromstring(xml)
    parents = {c: p for p in root.iter() for c in p}

    def in_system_chrome(n):
        cur = parents.get(n)
        while cur is not None:
            if cur.tag in IOS_SYSTEM_SUBTREES:
                return True
            cur = parents.get(cur)
        return False

    out = []
    for n in root.iter():
        t = n.tag
        if not t.startswith("XCUIElementType"):
            continue
        if t in IOS_SYSTEM_SUBTREES or in_system_chrome(n):
            continue
        name = n.get("name", "") or ""
        out.append({
            "id": name if BARE.match(name) else "",
            "name": name,
            "label": n.get("label", "") or "",
            "value": n.get("value", "") or "",
            "cls": t,
            "clickable": t in IOS_INTERACTIVE,
            "enabled": n.get("enabled") == "true",
            "visible": n.get("visible") == "true",
            "bounds": f"[{n.get('x','?')},{n.get('y','?')}][{n.get('width','?')}x{n.get('height','?')}]",
        })
    return out


def cmd_ios_verify(a):
    """Same verdict logic as Android; the only difference is how the tree is captured."""
    cat = load_catalog()
    if a.screen not in cat:
        print(f"Unknown screen '{a.screen}'. Run: verify_testtags.py screens", file=sys.stderr)
        return 2
    spec = cat[a.screen]

    xml = open(a.source, encoding="utf-8").read() if a.source else ios_source(a.server, a.session)
    with open(os.path.join(HERE, "last-ios-source.xml"), "w", encoding="utf-8") as f:
        f.write(xml)

    nodes = parse_ios_nodes(xml)
    counts = {}
    for n in nodes:
        if n["id"]:
            counts[n["id"]] = counts.get(n["id"], 0) + 1
    present = set(counts)

    expected = sorted(set(spec["device_verified"]) | set(spec["android_shipped"])
                      | set(spec["ios_only_needs_android"]))
    sentinels = [i for i in expected if i in present]
    exposure_ok = bool(sentinels)

    # A control that is interactive, has a label, and whose `name` is NOT identifier-shaped is
    # the population this epic exists to shrink — on iOS that includes name==label fallbacks.
    untagged = [n for n in nodes
                if n["clickable"] and not n["id"] and (n["label"] or n["name"])
                and n["name"] not in IOS_SYSTEM_NAMES
                and n["label"] not in IOS_SYSTEM_NAMES]

    res = {
        "screen": a.screen, "platform": "ios",
        "nodes": len(nodes), "distinct_ids": len(present),
        "exposure_confirmed": exposure_ok, "sentinels_seen": sentinels[:6],
        "present": sorted(i for i in expected if i in present),
        "missing": sorted(i for i in expected if i not in present),
        "duplicated": {k: counts[k] for k in sorted(present) if counts[k] > 1},
        "undocumented": sorted(i for i in present if i not in expected),
        "label_fallbacks": [{"type": n["cls"].replace("XCUIElementType", ""),
                             "name": n["name"], "label": n["label"], "bounds": n["bounds"]}
                            for n in untagged],
    }

    if not a.no_save:
        os.makedirs(IOS_LOCATORS_DIR, exist_ok=True)
        doc = {
            "screen": a.screen, "platform": "ios",
            "page_object": spec.get("page_object"),
            "captured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "device": a.device or "iPhone Xs",
            "exposure_confirmed": exposure_ok, "sentinels_seen": res["sentinels_seen"],
            "counts": {"nodes": len(nodes), "identifiers": len(present),
                       "not_unique": len(res["duplicated"]),
                       "label_fallback_controls": len(untagged)},
            "verdict": {k: res[k] for k in ("present", "missing", "duplicated", "undocumented")},
            "locators": [{"id": i, "count": counts[i], "unique": counts[i] == 1,
                          "type": next(n["cls"].replace("XCUIElementType", "")
                                       for n in nodes if n["id"] == i),
                          "label": next(n["label"] for n in nodes if n["id"] == i),
                          "selector": f"~{i}"} for i in sorted(present)],
            "label_fallback_controls": res["label_fallbacks"],
        }
        p = os.path.join(IOS_LOCATORS_DIR, f"{a.screen}.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1)
        res["saved_to"] = p

    if a.json:
        print(json.dumps(res, indent=1)); return 0

    print(f"\n  screen        {a.screen}  (iOS)   {spec.get('page_object')}")
    print(f"  tree          {len(nodes)} elements · {len(present)} identifier-shaped names")
    if not exposure_ok:
        print("\n  ⚠️  INCONCLUSIVE — no known id from this screen resolved.")
        print("      Could be: the screen is genuinely untagged, the session is on another")
        print("      screen, or a bare .accessibilityIdentifier on a container is overriding")
        print("      the leaf ids (the MOB-1132 screen-root bleed). Fix, then re-run.\n")
    else:
        print(f"  exposure      confirmed via {', '.join(sentinels[:3])}")

    def block(t, items, m):
        if items:
            print(f"\n  {m} {t} ({len(items)})")
            for i in items: print(f"      {i}")
    block("present as expected", res["present"], "✅")
    block("expected but ABSENT", res["missing"], "❌")
    block("on device, not in catalog", res["undocumented"], "🔵")
    if res["duplicated"]:
        print(f"\n  ⚠️  NOT UNIQUE ({len(res['duplicated'])}) — AC requires exactly one node per id")
        for k, v in res["duplicated"].items(): print(f"      {k}  ×{v}")
    if untagged:
        print(f"\n  🟠 interactive controls with NO identifier ({len(untagged)})"
              f" — name falls back to the label, so these are copy-keyed:")
        for n in untagged[:40]:
            print(f"      {n['cls'].replace('XCUIElementType',''):18s} "
                  f"name={n['name'][:34]!r:36s} label={n['label'][:30]!r}")
        if len(untagged) > 40: print(f"      … +{len(untagged)-40} more")
    if res.get("saved_to"): print(f"\n  saved   {res['saved_to']}")
    print()
    return 0


# ---------------------------------------------------------------- devices / build
def cmd_devices(a):
    rc, out, err = adb(None, "devices", "-l")
    if rc != 0:
        print("adb failed:", err.strip(), file=sys.stderr); return 1
    rows = [l for l in out.splitlines()[1:] if l.strip() and "device" in l]
    if not rows:
        print("No Android device attached."); return 1
    print(f"{'serial':26s} {'state':10s} model")
    for l in rows:
        parts = l.split()
        model = next((p.split(":", 1)[1] for p in parts if p.startswith("model:")), "?")
        print(f"{parts[0]:26s} {parts[1]:10s} {model}")
    return 0


def cmd_build(a):
    """Identify the build under test. versionCode is NOT a build id in this app —
    it is reused across builds — so lastUpdateTime is what distinguishes them."""
    rc, out, _ = adb(a.serial, "shell", "dumpsys", "package", PKG)
    if rc != 0 or "versionName" not in out:
        print(f"{PKG} not installed on {a.serial}", file=sys.stderr); return 1
    def grab(k):
        m = re.search(rf"{k}=(\S+)", out); return m.group(1) if m else "?"
    flags = re.search(r"flags=\[([^\]]*)\]", out)
    dbg = "DEBUGGABLE" in (flags.group(1) if flags else "")
    print(f"package        {PKG}")
    print(f"versionName    {grab('versionName')}")
    print(f"versionCode    {grab('versionCode')}   (reused across builds — not an identity)")
    print(f"lastUpdateTime {grab('lastUpdateTime')}   <- use THIS to tell builds apart")
    print(f"debuggable     {dbg}")
    if not dbg:
        print("\n  ! Not a debuggable build. If testTag exposure is DEBUG-gated (MOB-1099),")
        print("    every id will read as absent on this build and the audit is meaningless.")
    return 0


# ---------------------------------------------------------------- dump / parse
def dump_xml(serial, retries=3):
    """uiautomator dump is faithful to what Appium's UiAutomator2 driver sees."""
    last = ""
    for _ in range(retries):
        rc, out, err = adb(serial, "exec-out", "uiautomator", "dump", "/dev/tty", timeout=90)
        blob = out or ""
        i = blob.find("<?xml")
        if i >= 0 and "</hierarchy>" in blob:
            return blob[i:blob.rindex("</hierarchy>") + len("</hierarchy>")]
        last = (err or out).strip()
        time.sleep(1.5)
    raise RuntimeError(f"uiautomator dump produced no hierarchy: {last[:300]}")


def parse_nodes(xml):
    root = ET.fromstring(xml)
    nodes = []
    for n in root.iter("node"):
        nodes.append({
            "id": n.get("resource-id", ""), "desc": n.get("content-desc", ""),
            "text": n.get("text", ""), "cls": n.get("class", ""),
            "clickable": n.get("clickable") == "true", "enabled": n.get("enabled") == "true",
            "bounds": n.get("bounds", ""),
        })
    return nodes


def id_counts(nodes):
    c = {}
    for n in nodes:
        if n["id"]:
            c[n["id"]] = c.get(n["id"], 0) + 1
    return c


def cmd_dump(a):
    xml = dump_xml(a.serial)
    out = a.out or os.path.join(HERE, "last-dump.xml")
    with open(out, "w", encoding="utf-8") as f:
        f.write(xml)
    nodes = parse_nodes(xml)
    ids = id_counts(nodes)
    bare = {k: v for k, v in ids.items() if BARE.match(k)}
    print(f"wrote {out}  ({len(nodes)} nodes, {len(ids)} distinct resource-ids, {len(bare)} bare/testTag-shaped)")
    for k in sorted(bare):
        print(f"  {k}{'  x' + str(bare[k]) if bare[k] > 1 else ''}")
    return 0


# ---------------------------------------------------------------- verify
def build_info(serial):
    """Provenance for the export — a locator file without a build is a guess."""
    rc, out, _ = adb(serial, "shell", "dumpsys", "package", PKG)
    def grab(k):
        m = re.search(rf"{k}=(\S+)", out or ""); return m.group(1) if m else None
    rc2, model, _ = adb(serial, "shell", "getprop", "ro.product.model")
    rc3, rel, _ = adb(serial, "shell", "getprop", "ro.build.version.release")
    flags = re.search(r"flags=\[([^\]]*)\]", out or "")
    return {
        "serial": serial,
        "model": (model or "").strip() or None,
        "android_release": (rel or "").strip() or None,
        "package": PKG,
        "version_name": grab("versionName"),
        "version_code": grab("versionCode"),
        "last_update_time": grab("lastUpdateTime"),
        "debuggable": "DEBUGGABLE" in (flags.group(1) if flags else ""),
    }


def export_locators(screen, nodes, spec, build, verdict):
    """Write Android_locators/<screen>.json — every resource-id the device published.

    Includes the non-id nodes' identifying attributes too, because the ones WITHOUT an
    id are the population the epic exists to shrink; a file that only lists wins cannot
    show progress.
    """
    os.makedirs(LOCATORS_DIR, exist_ok=True)
    counts = id_counts(nodes)

    locators = []
    for nid in sorted(counts):
        hits = [n for n in nodes if n["id"] == nid]
        n0 = hits[0]
        locators.append({
            "id": nid,
            "kind": "testtag" if BARE.match(nid) else "resource",
            "count": counts[nid],
            "unique": counts[nid] == 1,
            "class": n0["cls"],
            "content_desc": n0["desc"] or None,
            "text": n0["text"] or None,
            "clickable": n0["clickable"],
            "enabled": n0["enabled"],
            "bounds": [h["bounds"] for h in hits] if counts[nid] > 1 else n0["bounds"],
            "in_catalog": nid in spec["android_shipped"] or nid in spec["device_verified"],
            "selector": f'android=new UiSelector().resourceId("{nid}")',
        })

    untagged = [
        {"class": n["cls"], "content_desc": n["desc"] or None, "text": n["text"] or None,
         "bounds": n["bounds"]}
        for n in nodes
        if not n["id"] and n["clickable"] and (n["desc"] or n["text"])
    ]

    doc = {
        "screen": screen,
        "page_object": spec.get("page_object"),
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "build": build,
        "exposure_confirmed": verdict["exposure_confirmed"],
        "sentinels_seen": verdict["sentinels_seen"],
        "counts": {
            "nodes": len(nodes),
            "resource_ids": len(counts),
            "testtag_shaped": sum(1 for k in counts if BARE.match(k)),
            "not_unique": len(verdict["duplicated"]),
            "untagged_interactive": len(untagged),
        },
        "verdict": {k: verdict[k] for k in
                    ("present", "missing", "ios_only_now_on_android",
                     "ios_only_still_missing", "duplicated", "undocumented")},
        "locators": locators,
        "untagged_interactive_controls": untagged,
    }

    path = os.path.join(LOCATORS_DIR, f"{screen}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    write_index()
    return path


def write_index():
    """Roll every exported screen up into one file so coverage is readable at a glance."""
    rows, totals = [], {"resource_ids": 0, "testtag_shaped": 0, "untagged_interactive": 0}
    for fn in sorted(os.listdir(LOCATORS_DIR)):
        if not fn.endswith(".json") or fn.startswith("_"):
            continue
        try:
            d = json.load(open(os.path.join(LOCATORS_DIR, fn), encoding="utf-8"))
        except Exception:
            continue
        c = d.get("counts", {})
        rows.append({
            "screen": d.get("screen"), "file": fn,
            "captured_at": d.get("captured_at"),
            "app_version": (d.get("build") or {}).get("version_name"),
            "last_update_time": (d.get("build") or {}).get("last_update_time"),
            "device": (d.get("build") or {}).get("model"),
            "exposure_confirmed": d.get("exposure_confirmed"),
            "testtag_shaped": c.get("testtag_shaped", 0),
            "resource_ids": c.get("resource_ids", 0),
            "untagged_interactive": c.get("untagged_interactive", 0),
            "not_unique": c.get("not_unique", 0),
        })
        for k in totals:
            totals[k] += c.get(k, 0)
    with open(os.path.join(LOCATORS_DIR, "_index.json"), "w", encoding="utf-8") as f:
        json.dump({"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                   "screens": len(rows), "totals": totals, "captures": rows}, f, indent=1)


def cmd_screens(a):
    cat = load_catalog()
    print(f"{'screen':20s} {'page object':32s} {'shipped':>7s} {'ios-only':>8s} {'verified':>8s}")
    for s, v in cat.items():
        print(f"{s:20s} {v['page_object']:32s} {len(v['android_shipped']):7d} "
              f"{len(v['ios_only_needs_android']):8d} {len(v['device_verified']):8d}")
    return 0


def cmd_verify(a):
    cat = load_catalog()
    if a.screen not in cat:
        print(f"Unknown screen '{a.screen}'. Run: verify_testtags.py screens", file=sys.stderr)
        return 2
    spec = cat[a.screen]

    if a.dump:
        xml = open(a.dump, encoding="utf-8").read()
    else:
        xml = dump_xml(a.serial)
        with open(os.path.join(HERE, "last-dump.xml"), "w", encoding="utf-8") as f:
            f.write(xml)

    nodes = parse_nodes(xml)
    counts = id_counts(nodes)
    present = set(counts)

    # The three catalog buckets are allowed to overlap (an id can be both device-verified and
    # used by an Android selector). Make them disjoint here, or the same id lands in two
    # contradictory result buckets — "expected but absent" AND "iOS-only, now on Android".
    expected_present = sorted(set(spec["device_verified"]) | set(spec["android_shipped"]))
    expected_absent = sorted(set(spec["ios_only_needs_android"]) - set(expected_present))

    # ---- the instrument check -------------------------------------------------
    # If nothing we already know ships is visible, we cannot distinguish "this screen
    # has no tags" from "testTagsAsResourceId is off / wrong screen / wrong build".
    sentinels = [i for i in expected_present if i in present]
    exposure_ok = bool(sentinels)
    bare_any = [k for k in present if BARE.match(k)]

    res = {
        "screen": a.screen, "package": PKG,
        "nodes": len(nodes), "distinct_ids": len(present),
        "exposure_confirmed": exposure_ok,
        "sentinels_seen": sentinels[:6],
        "present": sorted(i for i in expected_present if i in present),
        "missing": sorted(i for i in expected_present if i not in present),
        "ios_only_now_on_android": sorted(i for i in expected_absent if i in present),
        "ios_only_still_missing": sorted(i for i in expected_absent if i not in present),
        "duplicated": {k: counts[k] for k in sorted(present)
                       if counts[k] > 1 and BARE.match(k)},
        "undocumented": sorted(k for k in bare_any
                               if k not in expected_present and k not in expected_absent),
    }

    # Export unconditionally — a run that found nothing is still evidence, provided the
    # file records WHY (exposure_confirmed=false) so it is never read as coverage.
    saved = None
    if not a.no_save:
        build = build_info(a.serial) if a.serial else {"serial": None, "note": "offline dump"}
        saved = export_locators(a.screen, nodes, spec, build, res)
        res["saved_to"] = saved

    if a.json:
        print(json.dumps(res, indent=1)); return 0

    print(f"\n  screen        {a.screen}   ({spec['page_object']})")
    print(f"  hierarchy     {len(nodes)} nodes · {len(present)} distinct resource-ids · "
          f"{len(bare_any)} testTag-shaped")

    if not exposure_ok:
        print("\n  ⚠️  INCONCLUSIVE — no known-shipped id from this screen was found.")
        print("      Every 'missing' below could equally mean:")
        print("        · testTagsAsResourceId is not applied to this window (Dialog/Popup/Sheet")
        print("          need it at their OWN root — it does not inherit through a window)")
        print("        · the build is not the tagged one (check: verify_testtags.py build)")
        print("        · a Compose modal is covering the screen and stripping it from the tree")
        print("        · the device is not on the screen you think it is")
        print("      Fix the instrument, then re-run. Do NOT file a dev ticket off this.\n")
    else:
        print(f"  exposure      confirmed via {', '.join(sentinels[:3])}")

    def block(title, items, mark):
        if not items: return
        print(f"\n  {mark} {title} ({len(items)})")
        for i in items: print(f"      {i}")

    block("present as expected", res["present"], "✅")
    block("EXPECTED BUT ABSENT" if exposure_ok else "not found (inconclusive)", res["missing"], "❌")
    block("iOS-only ids that ARE on Android now — map is stale, migrate these",
          res["ios_only_now_on_android"], "🎉")
    block("iOS-only, still absent on Android — the dev ask", res["ios_only_still_missing"], "🟠")
    if res["duplicated"]:
        print(f"\n  ⚠️  NOT UNIQUE ({len(res['duplicated'])}) — the AC requires exactly one node per id")
        for k, v in res["duplicated"].items(): print(f"      {k}  ×{v}")
    block("on device but not in the catalog — undocumented tags", res["undocumented"], "🔵")

    if saved:
        print(f"\n  saved   {saved}")
        print(f"  index   {os.path.join(LOCATORS_DIR, '_index.json')}")
    print()
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("devices").set_defaults(fn=cmd_devices)
    sub.add_parser("screens").set_defaults(fn=cmd_screens)
    b = sub.add_parser("build"); b.add_argument("--serial", required=True); b.set_defaults(fn=cmd_build)
    d = sub.add_parser("dump"); d.add_argument("--serial", required=True); d.add_argument("--out")
    d.set_defaults(fn=cmd_dump)
    v = sub.add_parser("verify")
    v.add_argument("--serial"); v.add_argument("--screen", required=True)
    v.add_argument("--dump"); v.add_argument("--json", action="store_true")
    v.add_argument("--no-save", action="store_true",
                   help="skip writing Android_locators/<screen>.json")
    v.set_defaults(fn=cmd_verify)
    i = sub.add_parser("index", help="rebuild Android_locators/_index.json from the saved files")
    i.set_defaults(fn=lambda _a: (write_index(), print(os.path.join(LOCATORS_DIR, "_index.json")))[1])
    io = sub.add_parser("ios-verify", help="verify a screen on iOS via a live Appium session")
    io.add_argument("--screen", required=True)
    io.add_argument("--server", default="http://127.0.0.1:4729")
    io.add_argument("--session", help="Appium session id")
    io.add_argument("--source", help="read a saved page-source XML instead of the device")
    io.add_argument("--device", help="device label recorded in the saved file")
    io.add_argument("--json", action="store_true")
    io.add_argument("--no-save", action="store_true")
    io.set_defaults(fn=cmd_ios_verify)
    a = p.parse_args()
    try:
        return a.fn(a)
    except Exception as e:
        print(f"error: {e}", file=sys.stderr); return 1


if __name__ == "__main__":
    sys.exit(main())
