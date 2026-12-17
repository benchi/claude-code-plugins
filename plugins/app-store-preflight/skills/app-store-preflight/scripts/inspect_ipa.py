#!/usr/bin/env python3
"""Inspect an exported .ipa (or a .app folder zipped as Payload/) for App Store upload and review problems.

Checks the SDK and Xcode the binary was built with, the minimum iOS version, the
signing profile (development vs App Store), purpose strings, background modes, launch
screen, privacy manifests (app, frameworks and resource bundles), required-reason API
symbols against declared reasons, Apple-listed SDKs that need their own manifest, and
other-platform or placeholder text in the app's own resources.

Usage:
  python3 inspect_ipa.py MyApp.ipa [--json out.json] [--min-sdk 26] [--min-xcode 26]
         [--min-ios 13.0]

Pure Python (no Xcode needed). Run Xcode Organizer > Validate App as well: it checks
signing, icons and entitlements that this script can't.
"""
import argparse
import os
import plistlib
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

# Byte patterns that indicate each required-reason API category in a Mach-O binary.
def _swift_prop(n):
    return f"URLResourceValuesV{len(n)}{n}".encode()


REASON_SYMBOLS = {
    "NSPrivacyAccessedAPICategoryUserDefaults": [b"NSUserDefaults"],
    "NSPrivacyAccessedAPICategoryFileTimestamp": [b"NSFileCreationDate", b"NSFileModificationDate",
                                                  b"NSURLContentModificationDateKey", b"NSURLCreationDateKey",
                                                  _swift_prop("creationDate"), _swift_prop("contentModificationDate"),
                                                  b"\x00_getattrlist\x00", b"\x00_stat\x00", b"\x00_fstat\x00",
                                                  b"\x00_lstat\x00", b"\x00_fstatat\x00"],
    "NSPrivacyAccessedAPICategorySystemBootTime": [b"systemUptime", b"\x00_mach_absolute_time\x00"],
    "NSPrivacyAccessedAPICategoryDiskSpace": [b"NSURLVolumeAvailableCapacityKey", b"NSURLVolumeTotalCapacityKey",
                                              b"NSURLVolumeAvailableCapacityForImportantUsageKey",
                                              b"NSURLVolumeAvailableCapacityForOpportunisticUsageKey",
                                              b"NSFileSystemFreeSize", b"NSFileSystemSize",
                                              _swift_prop("volumeAvailableCapacity"),
                                              b"\x00_statfs\x00", b"\x00_statvfs\x00", b"\x00_fstatfs\x00",
                                              b"\x00_fstatvfs\x00"],
    "NSPrivacyAccessedAPICategoryActiveKeyboards": [b"activeInputModes"],
}
OTHER_PLATFORM = re.compile(rb"Google Play|Play Store|play\.google\.com|Get it on Android")
PLACEHOLDER = re.compile(rb"(?i)lorem ipsum|coming soon|under construction")
OWN_TEXT_EXT = (".strings", ".json", ".js", ".jsbundle", ".html", ".txt", ".xcstrings")


def parse_provision(data):
    start, end = data.find(b"<?xml"), data.find(b"</plist>")
    if start < 0 or end < 0:
        return None
    try:
        return plistlib.loads(data[start:end + 8])
    except Exception:
        return None


def manifest_reasons(data):
    try:
        d = plistlib.loads(data)
    except Exception:
        return set(), {}
    reasons = {i.get("NSPrivacyAccessedAPIType") for i in d.get("NSPrivacyAccessedAPITypes") or [] if isinstance(i, dict)}
    return {r for r in reasons if r}, d


def scan_symbols(data):
    return {cat for cat, pats in REASON_SYMBOLS.items() if any(p in data for p in pats)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ipa")
    ap.add_argument("--json")
    ap.add_argument("--min-sdk", type=int, default=C.MIN_IOS_SDK)
    ap.add_argument("--min-xcode", type=int, default=C.MIN_XCODE)
    ap.add_argument("--min-ios", default=C.MIN_IOS_DEPLOYMENT)
    args = ap.parse_args()

    zf = zipfile.ZipFile(args.ipa)
    names = zf.namelist()
    apps = sorted({m.group(1) for n in names for m in [re.match(r"(Payload/[^/]+\.app)/", n)] if m})
    if not apps:
        sys.exit("No Payload/*.app found: is this an .ipa?")
    app = apps[0]
    F, facts = [], {"app": app}
    info = plistlib.loads(zf.read(f"{app}/Info.plist"))
    for k in ("CFBundleIdentifier", "CFBundleShortVersionString", "CFBundleVersion", "DTSDKName", "DTXcode",
              "DTXcodeBuild", "MinimumOSVersion", "DTPlatformName"):
        facts[k] = info.get(k)

    # Toolchain
    sdk = str(info.get("DTSDKName") or "")
    m = re.search(r"(\d+)(?:\.\d+)?$", sdk)
    if m and int(m.group(1)) < args.min_sdk:
        F.append(C.finding("IPA-SDK", "blocker", "ios", "Apple upload requirement",
                           f"Built with the {sdk} SDK; uploads need the iOS {args.min_sdk} SDK or later",
                           evidence=[f"DTSDKName={sdk}"], fix=f"Rebuild with Xcode {args.min_xcode}+.", confidence="certain"))
    xc = str(info.get("DTXcode") or "")
    if xc.isdigit() and int(xc[:-2] or 0) < args.min_xcode:
        F.append(C.finding("IPA-XCODE", "blocker", "ios", "Apple upload requirement",
                           f"Built with Xcode {int(xc[:-2])}.x; uploads need Xcode {args.min_xcode}+",
                           evidence=[f"DTXcode={xc}"], fix=f"Rebuild with Xcode {args.min_xcode}+.", confidence="certain"))
    mos = str(info.get("MinimumOSVersion") or "")
    if mos and C.version_tuple(mos) < C.version_tuple(args.min_ios):
        F.append(C.finding("IPA-MIN-OS", "blocker", "ios", "Apple upload requirement",
                           f"MinimumOSVersion {mos} is below iOS {args.min_ios}", evidence=[f"MinimumOSVersion={mos}"],
                           fix=f"Raise the deployment target to {args.min_ios}+.", confidence="certain"))

    # Signing profile
    prov_name = f"{app}/embedded.mobileprovision"
    if prov_name in names:
        prov = parse_provision(zf.read(prov_name)) or {}
        ent = prov.get("Entitlements") or {}
        facts["profile"] = {"name": prov.get("Name"), "get-task-allow": ent.get("get-task-allow"),
                            "devices": len(prov.get("ProvisionedDevices") or []),
                            "aps-environment": ent.get("aps-environment"),
                            "expires": str(prov.get("ExpirationDate"))}
        if ent.get("get-task-allow") or prov.get("ProvisionedDevices") or prov.get("ProvisionsAllDevices"):
            kind = "development" if ent.get("get-task-allow") else ("enterprise" if prov.get("ProvisionsAllDevices") else "ad hoc")
            F.append(C.finding("IPA-PROFILE", "blocker", "ios", "App Store distribution signing",
                               f"Signed with a {kind} provisioning profile",
                               detail="App Store Connect only accepts builds signed for App Store distribution.",
                               evidence=[f"profile: {prov.get('Name')}"],
                               fix="Archive and export with 'App Store Connect' distribution.", confidence="certain"))
    else:
        F.append(C.finding("IPA-PROFILE-MISSING", "medium", "ios", "App Store distribution signing",
                           "No embedded.mobileprovision (unsigned or simulator build?)", confidence="likely"))

    # Purpose strings and keys
    purpose = {k: v for k, v in info.items() if k.endswith("UsageDescription")}
    facts["purpose_strings"] = purpose
    for k, v in purpose.items():
        verdict = C.judge_purpose_string(k, str(v))
        if verdict:
            sev, reason = verdict
            F.append(C.finding(f"IPA-PURPOSE-{k}", sev, "ios", "Apple 5.1.1(ii)", f"{k}: {reason}",
                               evidence=[f"\"{str(v)[:120]}\""], confidence="heuristic",
                               fix="Name the feature and why it needs the data."))
    modes = info.get("UIBackgroundModes") or []
    if modes:
        F.append(C.finding("IPA-BACKGROUND-MODES", "medium" if "location" in modes else "info", "ios", "Apple 2.5.4",
                           "Background modes: " + ", ".join(modes),
                           detail="Each must be actively used for its intended purpose.", confidence="certain"))
    if not any(k in info for k in ("UILaunchStoryboardName", "UILaunchScreen")):
        F.append(C.finding("IPA-LAUNCH", "high", "ios", "Apple launch screen requirement",
                           "No UILaunchStoryboardName or UILaunchScreen in Info.plist", confidence="likely"))
    if "ITSAppUsesNonExemptEncryption" not in info:
        F.append(C.finding("IPA-ENCRYPTION", "info", "ios", "Export compliance",
                           "ITSAppUsesNonExemptEncryption not set; App Store Connect will ask for every build",
                           confidence="certain"))
    if info.get("UIDeviceFamily") == [1]:
        F.append(C.finding("IPA-IPHONE-ONLY", "info", "ios", "Apple 2.4.1",
                           "iPhone-only app: reviewers still run it on iPad in compatibility mode; test it there",
                           confidence="certain"))

    # Privacy manifests and required-reason APIs
    app_manifest = f"{app}/PrivacyInfo.xcprivacy"
    app_reasons, app_pm = manifest_reasons(zf.read(app_manifest)) if app_manifest in names else (set(), {})
    bundle_reasons = set()
    bundle_manifests = []
    for n in names:
        if re.match(re.escape(app) + r"/[^/]+\.bundle/PrivacyInfo\.xcprivacy$", n):
            r, _ = manifest_reasons(zf.read(n))
            bundle_reasons |= r
            bundle_manifests.append(n.split("/")[-2])
    facts["app_privacy_manifest"] = app_manifest in names
    facts["resource_bundle_manifests"] = bundle_manifests
    if app_pm.get("NSPrivacyTracking") and not app_pm.get("NSPrivacyTrackingDomains"):
        F.append(C.finding("IPA-TRACKING-DOMAINS", "medium", "ios", "Apple privacy manifest",
                           "NSPrivacyTracking is true but no NSPrivacyTrackingDomains are listed", confidence="certain"))

    exe = info.get("CFBundleExecutable")
    exe_path = f"{app}/{exe}"
    declared_main = app_reasons | bundle_reasons
    if exe and exe_path in names:
        used = scan_symbols(zf.read(exe_path))
        facts["main_binary_reason_categories"] = sorted(used)
        missing = used - declared_main
        if missing:
            F.append(C.finding("IPA-REASONS-MAIN", "blocker", "ios", "Apple privacy manifest / ITMS-91053",
                               "Main binary references required-reason APIs not declared in any manifest",
                               evidence=[c.replace("NSPrivacyAccessedAPICategory", "") for c in sorted(missing)],
                               detail="Symbol matching is approximate: confirm in App Store Connect's upload email.",
                               fix="Declare each category with an approved reason in the app's PrivacyInfo.xcprivacy.",
                               confidence="heuristic"))

    frameworks = sorted({m.group(1) for n in names for m in [re.match(re.escape(app) + r"/Frameworks/([^/]+\.framework)/", n)] if m})
    fw_report = []
    for fw in frameworks:
        base = fw[:-len(".framework")]
        fw_manifest = f"{app}/Frameworks/{fw}/PrivacyInfo.xcprivacy"
        has_manifest = fw_manifest in names
        reasons, _ = manifest_reasons(zf.read(fw_manifest)) if has_manifest else (set(), {})
        binary = f"{app}/Frameworks/{fw}/{base}"
        used = scan_symbols(zf.read(binary)) if binary in names else set()
        fw_report.append({"framework": base, "manifest": has_manifest, "uses": sorted(used)})
        if base in C.APPLE_LISTED_SDKS and not has_manifest:
            F.append(C.finding(f"IPA-SDK-MANIFEST-{base}", "high", "ios", "Apple third-party SDK requirements / ITMS-91061",
                               f"{base} is on Apple's listed-SDK list but ships no privacy manifest",
                               fix=f"Update {base} to a version that includes PrivacyInfo.xcprivacy (and a signature).",
                               confidence="likely"))
        elif used and not (used <= reasons):
            F.append(C.finding(f"IPA-SDK-REASONS-{base}", "medium", "ios", "Apple privacy manifest",
                               f"{base} appears to use required-reason APIs not declared in its own manifest",
                               evidence=[c.replace("NSPrivacyAccessedAPICategory", "") for c in sorted(used - reasons)],
                               fix="Update the SDK, or declare the reasons in the app's manifest if it's statically linked.",
                               confidence="heuristic"))
    # Statically linked listed SDKs usually leave a <Name>_Privacy.bundle or <Name>.bundle behind.
    listed_bundles = [b for b in bundle_manifests if re.sub(r"_?Privacy$", "", b[:-7]) in C.APPLE_LISTED_SDKS]
    facts["frameworks"] = fw_report
    facts["listed_sdk_resource_bundles"] = listed_bundles

    # App's own text: other platforms and placeholders
    other, placeholder = [], []
    own = [n for n in names if n.startswith(app + "/") and "/Frameworks/" not in n and n.endswith(OWN_TEXT_EXT)]
    if exe:
        own.append(exe_path)
    for flutter_bin in (f"{app}/Frameworks/App.framework/App",):
        if flutter_bin in names:
            own.append(flutter_bin)
    for n in own:
        info_n = zf.getinfo(n)
        if info_n.file_size > 60_000_000:
            continue
        data = zf.read(n)
        for m2 in OTHER_PLATFORM.finditer(data):
            ctx = data[max(0, m2.start() - 40):m2.end() + 40].decode("utf-8", "replace").replace("\n", " ")
            other.append(f"{n.split('.app/')[-1]}: …{ctx}…")
            break
        m3 = PLACEHOLDER.search(data)
        if m3:
            placeholder.append(f"{n.split('.app/')[-1]}: {m3.group(0).decode('utf-8', 'replace')}")
    if other:
        F.append(C.finding("IPA-OTHER-PLATFORM", "medium", "ios", "Apple 2.3.10",
                           "Google Play / Play Store text inside the iOS build", evidence=other[:8],
                           detail="Fine only if it never renders on iOS.", confidence="heuristic"))
    if placeholder:
        F.append(C.finding("IPA-PLACEHOLDER", "high", "ios", "Apple 2.1", "Placeholder text inside the iOS build",
                           evidence=placeholder[:8], confidence="heuristic"))

    C.print_report(f"inspect_ipa: {os.path.basename(args.ipa)}", F,
                   extra={k: facts[k] for k in ("CFBundleIdentifier", "CFBundleShortVersionString", "CFBundleVersion",
                                                "DTSDKName", "DTXcode", "MinimumOSVersion")})
    if args.json:
        C.write_json(args.json, {"tool": "inspect_ipa", "baseline": C.BASELINE_DATE, "facts": facts,
                                 "findings": C.sort_findings(F)})
        print(f"\nJSON written to {args.json}")


if __name__ == "__main__":
    main()
