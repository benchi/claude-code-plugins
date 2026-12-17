#!/usr/bin/env python3
"""Static pre-submission scan of a mobile app project.

Supports native iOS (Swift/ObjC), native Android (Kotlin/Java), React Native, Expo,
Flutter, Capacitor and Cordova projects. It reads source, manifests, plists, build
files, dependency lockfiles and fastlane metadata, and prints findings that commonly
lead to App Store or Google Play rejections.

Usage:
  python3 scan_project.py <project_dir> [--json out.json]
         [--min-ios-deployment 13.0] [--play-target-sdk 36]

Every finding carries a confidence (certain / likely / heuristic). Heuristic findings
are leads: open the cited files and confirm before reporting them. A clean scan does
not mean the app will pass review.
"""
import argparse
import json
import os
import plistlib
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

SKIP_DIRS = {"node_modules", "Pods", "build", "DerivedData", "vendor", "Carthage", "dist", "coverage",
             "venv", "__pycache__", "SourcePackages", "intermediates", "generated", "outputs", "tmp",
             "xcuserdata", "bin", "obj", "Library", "Temp", "Logs"}
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|androidTest|testDebug|testRelease|spec|specs|e2e|detox|"
                       r"fixtures?|mocks?|__mocks__|storybook|stories|sample|samples|example|examples|"
                       r"[A-Za-z0-9_]+(UI)?Tests)(/|$)|\.(test|spec|stories)\.[jt]sx?$|_test\.dart$|Tests?\.(swift|kt|java)$")
TEXT_EXT = {".swift", ".m", ".mm", ".h", ".kt", ".kts", ".java", ".js", ".jsx", ".ts", ".tsx", ".dart", ".vue",
            ".cs", ".json", ".strings", ".xcstrings", ".xml", ".arb", ".plist", ".xcprivacy", ".yaml", ".yml",
            ".html", ".txt", ".properties", ".toml", ".gradle", ".pbxproj", ".lock", ".resolved", ".podspec", ""}
IOS_SRC = {".swift", ".m", ".mm"}
ANDROID_SRC = {".kt", ".java"}
SHARED_SRC = {".js", ".jsx", ".ts", ".tsx", ".dart", ".vue", ".cs"}
MAX_BYTES = 1_500_000
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")


class Project:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.files = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            for fn in filenames:
                rel = os.path.relpath(os.path.join(dirpath, fn), self.root).replace(os.sep, "/")
                self.files.append(rel)
        self._cache = {}

    def read(self, rel):
        if rel not in self._cache:
            path = os.path.join(self.root, rel)
            try:
                if os.path.getsize(path) > MAX_BYTES:
                    self._cache[rel] = ""
                else:
                    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                        self._cache[rel] = fh.read()
            except OSError:
                self._cache[rel] = ""
        return self._cache[rel]

    def read_bytes(self, rel):
        try:
            with open(os.path.join(self.root, rel), "rb") as fh:
                return fh.read()
        except OSError:
            return b""

    @staticmethod
    def ext(rel):
        return os.path.splitext(rel)[1].lower()

    @staticmethod
    def parts(rel):
        return rel.lower().split("/")

    def is_test(self, rel):
        return bool(TEST_PATH.search(rel))

    def android_path(self, rel):
        return "android" in self.parts(rel)[:-1] or self.ext(rel) in ANDROID_SRC or rel.endswith((".gradle", ".gradle.kts"))

    def ios_path(self, rel):
        p = self.parts(rel)[:-1]
        return "ios" in p or "macos" in p or self.ext(rel) in IOS_SRC or ".xcodeproj" in rel or rel.endswith(".xcprivacy")

    def select(self, exts=None, test=False, platform=None, name=None):
        out = []
        for rel in self.files:
            if exts is not None and self.ext(rel) not in exts:
                continue
            if name and os.path.basename(rel) != name:
                continue
            if not test and self.is_test(rel):
                continue
            if platform == "ios-shipping" and self.android_path(rel):
                continue
            if platform == "android-shipping" and self.ios_path(rel):
                continue
            out.append(rel)
        return out

    def grep(self, regex, files, flags=0, max_hits=12, skip_comments=False):
        rx = re.compile(regex, flags)
        hits = []
        for rel in files:
            text = self.read(rel)
            if not text or not rx.search(text):
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    s = line.strip()
                    if skip_comments and s.startswith(("//", "/*", "*", "#", "<!--")):
                        continue
                    hits.append(f"{rel}:{i}: {s[:140]}")
                    if len(hits) >= max_hits:
                        return hits
        return hits

    def any_match(self, regex, files, flags=0):
        rx = re.compile(regex, flags)
        return any(rx.search(self.read(rel) or "") for rel in files)


def load_json(proj, rel):
    try:
        return json.loads(proj.read(rel))
    except (ValueError, TypeError):
        return None


def load_plist(proj, rel):
    data = proj.read_bytes(rel)
    try:
        return plistlib.loads(data)
    except Exception:
        return None


# ---------------------------------------------------------------- detection
def collect_dependencies(proj):
    deps = {}  # name -> source file

    def add(name, src):
        name = name.strip()
        if name and name not in deps:
            deps[name] = src

    for rel in proj.select(name="package.json"):
        d = load_json(proj, rel) or {}
        for n in (d.get("dependencies") or {}):
            add(n, rel)
    for rel in proj.select(name="pubspec.yaml"):
        in_deps = False
        for line in proj.read(rel).splitlines():
            if re.match(r"^dependencies:\s*$", line):
                in_deps = True
                continue
            if in_deps:
                if re.match(r"^\S", line):
                    in_deps = False
                    continue
                m = re.match(r"^  ([A-Za-z0-9_]+):", line)
                if m:
                    add(m.group(1), rel)
    for rel in proj.select(name="Podfile.lock"):
        in_pods = False
        for line in proj.read(rel).splitlines():
            if line.startswith("PODS:"):
                in_pods = True
                continue
            if in_pods:
                if line and not line.startswith(" "):
                    break
                m = re.match(r"^  - \"?([A-Za-z0-9_+\-.]+)", line)
                if m:
                    add(m.group(1).split("/")[0], rel)
    for rel in proj.select(name="Podfile"):
        for m in re.finditer(r"^\s*pod\s+['\"]([^'\"/]+)", proj.read(rel), re.M):
            add(m.group(1), rel)
    for rel in proj.select(name="Package.resolved"):
        d = load_json(proj, rel) or {}
        pins = d.get("pins") or (d.get("object") or {}).get("pins") or []
        for p in pins:
            add(p.get("identity") or p.get("package") or "", rel)
    gradle_rx = re.compile(r"""(?:implementation|api|compileOnly|runtimeOnly|kapt|ksp)\s*\(?\s*(?:platform\()?["']([\w.\-]+:[\w.\-]+)""")
    for rel in proj.files:
        if rel.endswith((".gradle", ".gradle.kts")):
            for m in gradle_rx.finditer(proj.read(rel)):
                add(m.group(1), rel)
        elif rel.endswith(".toml") and "libs.versions" in rel:
            for m in re.finditer(r"""module\s*=\s*["']([\w.\-]+:[\w.\-]+)["']""", proj.read(rel)):
                add(m.group(1), rel)
            for m in re.finditer(r"""group\s*=\s*["']([\w.\-]+)["']\s*,\s*name\s*=\s*["']([\w.\-]+)["']""", proj.read(rel)):
                add(f"{m.group(1)}:{m.group(2)}", rel)
    for rel in proj.select(name="config.xml"):
        for m in re.finditer(r"<plugin\s+name=\"([^\"]+)\"", proj.read(rel)):
            add(m.group(1), rel)
    return deps


def detect_kinds(proj, deps):
    kinds = set()
    if any(".xcodeproj/" in f for f in proj.files):
        kinds.add("ios-native-project")
    if "react-native" in deps:
        kinds.add("react-native")
    if "expo" in deps:
        kinds.add("expo")
    if any(os.path.basename(f) == "pubspec.yaml" and "flutter:" in proj.read(f) for f in proj.files):
        kinds.add("flutter")
    if any(os.path.basename(f).startswith("capacitor.config.") for f in proj.files) or "@capacitor/core" in deps:
        kinds.add("capacitor")
    if any(os.path.basename(f) == "config.xml" and "<widget" in proj.read(f) for f in proj.files):
        kinds.add("cordova")
    if any(os.path.basename(f) == "AndroidManifest.xml" for f in proj.files):
        kinds.add("android-project")
    if any(f.endswith(".unity") for f in proj.files) or any(f.endswith("ProjectSettings.asset") for f in proj.files):
        kinds.add("unity")
    ios = bool(kinds & {"ios-native-project", "expo", "flutter", "capacitor", "cordova", "react-native", "unity"}) \
        or any(f.endswith(".swift") for f in proj.files)
    android = bool(kinds & {"android-project", "expo", "flutter", "capacitor", "cordova", "react-native", "unity"})
    return kinds, ios, android


def expo_config(proj):
    for name in ("app.json", "app.config.json"):
        for rel in proj.select(name=name):
            d = load_json(proj, rel)
            if isinstance(d, dict):
                return (d.get("expo") if isinstance(d.get("expo"), dict) else d), rel
    return None, None


def expo_plugins(cfg):
    out = {}
    for p in (cfg or {}).get("plugins") or []:
        if isinstance(p, str):
            out[p] = {}
        elif isinstance(p, list) and p and isinstance(p[0], str):
            out[p[0]] = p[1] if len(p) > 1 and isinstance(p[1], dict) else {}
    return out


def dep_present(deps, *names):
    low = {d.lower() for d in deps}
    return [n for n in names if n.lower() in low]


def dep_like(deps, *subs):
    return sorted({d for d in deps if any(s in d.lower() for s in subs)})


# ---------------------------------------------------------------- iOS checks
NATIVE_KEY_RULES = [
    (r"\bCLLocationManager\b", ["NSLocationWhenInUseUsageDescription", "NSLocationAlwaysAndWhenInUseUsageDescription"]),
    (r"requestAlwaysAuthorization", ["NSLocationAlwaysAndWhenInUseUsageDescription"]),
    (r"\bAVCaptureDevice\b|\bAVCaptureSession\b", ["NSCameraUsageDescription"]),
    (r"\bPHPhotoLibrary\b|\bPHAsset\b|\bPHFetchResult\b", ["NSPhotoLibraryUsageDescription", "NSPhotoLibraryAddUsageDescription"]),
    (r"\bCNContactStore\b", ["NSContactsUsageDescription"]),
    (r"\bATTrackingManager\b", ["NSUserTrackingUsageDescription"]),
    (r"\bCBCentralManager\b|\bCBPeripheralManager\b", ["NSBluetoothAlwaysUsageDescription"]),
    (r"\bSFSpeechRecognizer\b", ["NSSpeechRecognitionUsageDescription"]),
    (r"\bAVAudioRecorder\b|requestRecordPermission", ["NSMicrophoneUsageDescription"]),
    (r"\bEKEventStore\b", ["NSCalendarsFullAccessUsageDescription", "NSCalendarsWriteOnlyAccessUsageDescription",
                           "NSCalendarsUsageDescription", "NSRemindersFullAccessUsageDescription", "NSRemindersUsageDescription"]),
    (r"\bHKHealthStore\b", ["NSHealthShareUsageDescription", "NSHealthUpdateUsageDescription"]),
    (r"\bLAContext\b", ["NSFaceIDUsageDescription"]),
    (r"\bNFCNDEFReaderSession\b|\bNFCTagReaderSession\b", ["NFCReaderUsageDescription"]),
    (r"\bCMMotionActivityManager\b|\bCMPedometer\b", ["NSMotionUsageDescription"]),
    (r"\bNWBrowser\b|\bNetServiceBrowser\b", ["NSLocalNetworkUsageDescription"]),
]
LOC = ["NSLocationWhenInUseUsageDescription", "NSLocationAlwaysAndWhenInUseUsageDescription"]
CAL = ["NSCalendarsFullAccessUsageDescription", "NSCalendarsWriteOnlyAccessUsageDescription", "NSCalendarsUsageDescription"]
DEP_KEY_RULES = {
    "react-native-vision-camera": [["NSCameraUsageDescription"]], "react-native-camera": [["NSCameraUsageDescription"]],
    "expo-camera": [["NSCameraUsageDescription"]], "camera": [["NSCameraUsageDescription"]],
    "mobile_scanner": [["NSCameraUsageDescription"]], "expo-barcode-scanner": [["NSCameraUsageDescription"]],
    "image_picker": [["NSPhotoLibraryUsageDescription"], ["NSCameraUsageDescription"]],
    "react-native-image-picker": [["NSPhotoLibraryUsageDescription"], ["NSCameraUsageDescription"]],
    "expo-image-picker": [["NSPhotoLibraryUsageDescription"], ["NSCameraUsageDescription"]],
    "expo-media-library": [["NSPhotoLibraryUsageDescription"]],
    "@react-native-camera-roll/camera-roll": [["NSPhotoLibraryUsageDescription"]],
    "photo_manager": [["NSPhotoLibraryUsageDescription"]],
    "geolocator": [LOC], "location": [LOC], "expo-location": [LOC], "react-native-geolocation-service": [LOC],
    "@react-native-community/geolocation": [LOC],
    "flutter_contacts": [["NSContactsUsageDescription"]], "contacts_service": [["NSContactsUsageDescription"]],
    "react-native-contacts": [["NSContactsUsageDescription"]], "expo-contacts": [["NSContactsUsageDescription"]],
    "app_tracking_transparency": [["NSUserTrackingUsageDescription"]],
    "react-native-tracking-transparency": [["NSUserTrackingUsageDescription"]],
    "expo-tracking-transparency": [["NSUserTrackingUsageDescription"]],
    "local_auth": [["NSFaceIDUsageDescription"]], "react-native-biometrics": [["NSFaceIDUsageDescription"]],
    "expo-local-authentication": [["NSFaceIDUsageDescription"]],
    "flutter_blue_plus": [["NSBluetoothAlwaysUsageDescription"]], "react-native-ble-plx": [["NSBluetoothAlwaysUsageDescription"]],
    "react-native-ble-manager": [["NSBluetoothAlwaysUsageDescription"]],
    "speech_to_text": [["NSSpeechRecognitionUsageDescription"], ["NSMicrophoneUsageDescription"]],
    "@react-native-voice/voice": [["NSSpeechRecognitionUsageDescription"], ["NSMicrophoneUsageDescription"]],
    "record": [["NSMicrophoneUsageDescription"]], "flutter_sound": [["NSMicrophoneUsageDescription"]],
    "react-native-audio-recorder-player": [["NSMicrophoneUsageDescription"]],
    "health": [["NSHealthShareUsageDescription"]], "react-native-health": [["NSHealthShareUsageDescription"]],
    "device_calendar": [CAL], "expo-calendar": [CAL], "react-native-calendar-events": [CAL],
    "nfc_manager": [["NFCReaderUsageDescription"]], "react-native-nfc-manager": [["NFCReaderUsageDescription"]],
}
EXPO_PLUGIN_TEXT = {
    "expo-camera": {"cameraPermission": "NSCameraUsageDescription", "microphonePermission": "NSMicrophoneUsageDescription"},
    "expo-location": {"locationWhenInUsePermission": "NSLocationWhenInUseUsageDescription",
                      "locationAlwaysAndWhenInUsePermission": "NSLocationAlwaysAndWhenInUseUsageDescription"},
    "expo-image-picker": {"photosPermission": "NSPhotoLibraryUsageDescription", "cameraPermission": "NSCameraUsageDescription"},
    "expo-media-library": {"photosPermission": "NSPhotoLibraryUsageDescription", "savePhotosPermission": "NSPhotoLibraryAddUsageDescription"},
    "expo-contacts": {"contactsPermission": "NSContactsUsageDescription"},
    "expo-calendar": {"calendarPermission": "NSCalendarsUsageDescription"},
    "expo-tracking-transparency": {"userTrackingPermission": "NSUserTrackingUsageDescription"},
    "expo-local-authentication": {"faceIDPermission": "NSFaceIDUsageDescription"},
    "react-native-vision-camera": {"cameraPermissionText": "NSCameraUsageDescription"},
}
REQUIRED_REASON = {
    "NSPrivacyAccessedAPICategoryUserDefaults": r"\bUserDefaults\b|\bNSUserDefaults\b|@AppStorage",
    "NSPrivacyAccessedAPICategoryFileTimestamp": r"\.creationDate\b|\.modificationDate\b|contentModificationDate|creationDateKey|"
                                                 r"NSFileCreationDate|NSFileModificationDate|\bgetattrlist\b|\b[fl]?stat\s*\(",
    "NSPrivacyAccessedAPICategorySystemBootTime": r"\bsystemUptime\b|\bmach_absolute_time\b",
    "NSPrivacyAccessedAPICategoryDiskSpace": r"volumeAvailableCapacity|volumeTotalCapacity|NSFileSystemFreeSize|NSFileSystemSize|\bstatv?fs\b",
    "NSPrivacyAccessedAPICategoryActiveKeyboards": r"\bactiveInputModes\b",
}
RN_CORE_REASONS = {"NSPrivacyAccessedAPICategoryUserDefaults", "NSPrivacyAccessedAPICategoryFileTimestamp",
                   "NSPrivacyAccessedAPICategorySystemBootTime"}


def ios_checks(proj, deps, kinds, args, F, inv):
    plists = [f for f in proj.select(exts={".plist"}) if os.path.basename(f) == "Info.plist" and proj.ios_path(f)]
    pbx = [f for f in proj.files if f.endswith("project.pbxproj")]
    cfg, cfg_rel = expo_config(proj)
    plugins = expo_plugins(cfg)

    # Deployment target
    targets = []
    for rel in pbx:
        for m in re.finditer(r"IPHONEOS_DEPLOYMENT_TARGET = ([\d.]+);", proj.read(rel)):
            targets.append((m.group(1), rel))
    for rel in proj.select(name="Podfile"):
        for m in re.finditer(r"^\s*platform\s+:ios,\s*['\"]?([\d.]+)", proj.read(rel), re.M):
            targets.append((m.group(1), rel))
    for rel in proj.select(name="AppFrameworkInfo.plist"):
        d = load_plist(proj, rel) or {}
        if d.get("MinimumOSVersion"):
            targets.append((str(d["MinimumOSVersion"]), rel))
    ebp = plugins.get("expo-build-properties", {}).get("ios", {}) if plugins else {}
    if ebp.get("deploymentTarget"):
        targets.append((str(ebp["deploymentTarget"]), cfg_rel))
    inv["ios_deployment_targets"] = sorted({t for t, _ in targets})
    low = [(t, r) for t, r in targets if C.version_tuple(t) < C.version_tuple(args.min_ios_deployment)]
    if low:
        F.append(C.finding("IOS-DEPLOYMENT-TARGET", "blocker", "ios", "Apple upload requirement",
                           f"Deployment target below iOS {args.min_ios_deployment}",
                           detail="App Store Connect rejects uploads that target older iOS versions.",
                           evidence=[f"{r}: {t}" for t, r in low],
                           fix=f"Raise the iOS deployment target to {args.min_ios_deployment} or later in every target.",
                           confidence="certain"))

    # Purpose strings and other Info.plist keys
    declared = {}
    plist_keys = {}
    for rel in plists:
        d = load_plist(proj, rel)
        if d is None:
            text = proj.read(rel)
            d = {m.group(1): m.group(2) for m in re.finditer(r"<key>(\w+)</key>\s*<string>(.*?)</string>", text, re.S)}
        for k, v in d.items():
            plist_keys.setdefault(k, (v, rel))
            if k.endswith("UsageDescription"):
                declared.setdefault(k, (str(v), rel))
    for rel in pbx:
        for m in re.finditer(r"INFOPLIST_KEY_(\w+) = (\"(?:[^\"\\]|\\.)*\"|[^;]+);", proj.read(rel)):
            k, v = m.group(1), m.group(2).strip().strip('"')
            plist_keys.setdefault(k, (v, rel))
            if k.endswith("UsageDescription"):
                declared.setdefault(k, (v, rel))
    if cfg:
        for k, v in ((cfg.get("ios") or {}).get("infoPlist") or {}).items():
            plist_keys.setdefault(k, (v, cfg_rel))
            if k.endswith("UsageDescription"):
                declared.setdefault(k, (str(v), cfg_rel))
        for plug, opts in plugins.items():
            for opt, key in EXPO_PLUGIN_TEXT.get(plug, {}).items():
                if opts.get(opt):
                    declared.setdefault(key, (str(opts[opt]), f"{cfg_rel} (plugin {plug})"))

    needed = []  # (anyof keys, reason)
    ios_src = proj.select(exts=IOS_SRC)
    for rx, keys in NATIVE_KEY_RULES:
        hits = proj.grep(rx, ios_src, max_hits=1, skip_comments=True)
        if hits:
            needed.append((keys, hits[0]))
    for dep, groups in DEP_KEY_RULES.items():
        if dep_present(deps, dep):
            for g in groups:
                needed.append((g, f"dependency {dep} ({deps.get(dep, '')})"))
    expo_managed = "expo" in kinds and not any(p.startswith("ios/") for p in proj.files)
    missing = {}
    for keys, why in needed:
        if any(k in declared for k in keys):
            continue
        dep_name = why.split(" ")[1] if why.startswith("dependency ") else None
        if expo_managed and dep_name in EXPO_PLUGIN_TEXT:
            # Expo config plugins inject a generic default string at prebuild.
            F.append(C.finding(f"IOS-PURPOSE-DEFAULT-{keys[0]}", "medium", "ios", "Apple 5.1.1(ii)",
                               f"{keys[0]} will use Expo's generic default text",
                               detail="Defaults like 'Allow $(PRODUCT_NAME) to access your camera' don't say why; Apple often rejects them.",
                               evidence=[why], fix=f"Set a specific message in the {dep_name} plugin options or ios.infoPlist.",
                               confidence="likely"))
            continue
        missing.setdefault(keys[0], (keys, why))
    for k, (keys, why) in missing.items():
        F.append(C.finding(f"IOS-PURPOSE-MISSING-{k}", "blocker", "ios", "Apple 5.1.1 / ITMS-90683",
                           f"Missing purpose string {k}" + (f" (or {', '.join(keys[1:])})" if len(keys) > 1 else ""),
                           detail="Uploads fail with ITMS-90683, or the app crashes when the API is first used.",
                           evidence=[why], fix="Add the key with a specific explanation of which feature uses it and why.",
                           confidence="likely"))
    for k, (text, where) in declared.items():
        verdict = C.judge_purpose_string(k, text)
        if verdict:
            sev, reason = verdict
            F.append(C.finding(f"IOS-PURPOSE-VAGUE-{k}", sev, "ios", "Apple 5.1.1(ii)",
                               f"{k} purpose string: {reason}", evidence=[f"{where}: \"{text[:120]}\""],
                               fix="Name the feature and the benefit, e.g. 'Scan receipts with your camera to add expenses automatically.'",
                               confidence="heuristic"))
    inv["ios_purpose_strings"] = {k: v[0] for k, v in declared.items()}

    # Background modes, launch screen, encryption flag
    modes = plist_keys.get("UIBackgroundModes", (None, None))
    if isinstance(modes[0], list) and modes[0]:
        sev = "medium" if "location" in modes[0] else "info"
        F.append(C.finding("IOS-BACKGROUND-MODES", sev, "ios", "Apple 2.5.4",
                           "Background modes declared: " + ", ".join(map(str, modes[0])),
                           detail="Each mode must be used for its intended purpose; unused modes are a common rejection. "
                                  "Background location needs a clear user benefit.",
                           evidence=[modes[1]], fix="Remove modes the app doesn't actively use.", confidence="likely"))
    has_ios_plist = bool(plists) or bool(pbx)
    if has_ios_plist and not any(k in plist_keys for k in ("UILaunchStoryboardName", "UILaunchScreen",
                                                            "UILaunchScreen_Generation")):
        F.append(C.finding("IOS-LAUNCH-SCREEN", "high", "ios", "Apple launch screen requirement",
                           "No launch storyboard or UILaunchScreen found",
                           detail="App Store apps must provide a launch screen via a storyboard or the UILaunchScreen key.",
                           evidence=plists[:3] or pbx[:1], fix="Add a LaunchScreen storyboard or a UILaunchScreen dictionary.",
                           confidence="heuristic"))
    if has_ios_plist and "ITSAppUsesNonExemptEncryption" not in plist_keys:
        F.append(C.finding("IOS-ENCRYPTION-FLAG", "info", "ios", "Export compliance",
                           "ITSAppUsesNonExemptEncryption not set",
                           detail="Not a rejection, but App Store Connect will ask the export compliance question for every build.",
                           fix="Set it to NO if you only use exempt encryption (e.g. HTTPS), after checking the rules.",
                           confidence="certain"))

    # Privacy manifest
    manifests = [f for f in proj.files if f.endswith("PrivacyInfo.xcprivacy")]
    declared_reasons = set()
    for rel in manifests:
        d = load_plist(proj, rel) or {}
        for item in d.get("NSPrivacyAccessedAPITypes") or []:
            if isinstance(item, dict) and item.get("NSPrivacyAccessedAPIType"):
                declared_reasons.add(item["NSPrivacyAccessedAPIType"])
    expo_pm = ((cfg or {}).get("ios") or {}).get("privacyManifests") if cfg else None
    if isinstance(expo_pm, dict):
        manifests.append(f"{cfg_rel} (ios.privacyManifests)")
        for item in expo_pm.get("NSPrivacyAccessedAPITypes") or []:
            if isinstance(item, dict) and item.get("NSPrivacyAccessedAPIType"):
                declared_reasons.add(item["NSPrivacyAccessedAPIType"])
    used = {}
    for cat, rx in REQUIRED_REASON.items():
        hits = proj.grep(rx, ios_src, max_hits=2, skip_comments=True)
        if hits:
            used[cat] = hits
    if "react-native" in kinds or "expo" in kinds:
        for cat in RN_CORE_REASONS:
            used.setdefault(cat, ["React Native core uses this API category"])
    missing_reasons = {c: h for c, h in used.items() if c not in declared_reasons}
    inv["privacy_manifests"] = manifests
    inv["required_reason_categories_used"] = sorted(used)
    if missing_reasons:
        ev = []
        for c, h in missing_reasons.items():
            ev.append(f"{c.replace('NSPrivacyAccessedAPICategory', '')}: {h[0]}")
        F.append(C.finding("IOS-PRIVACY-MANIFEST", "blocker", "ios", "Apple privacy manifest / ITMS-91053",
                           ("No PrivacyInfo.xcprivacy found; " if not manifests else "") +
                           "required-reason API categories used but not declared",
                           detail="App Store Connect rejects uploads that use these APIs without an approved reason.",
                           evidence=ev, fix="Add each category with an approved reason code to the app's PrivacyInfo.xcprivacy "
                                            "(Expo: ios.privacyManifests in app.json).",
                           confidence="heuristic" if not ios_src else "likely"))

    # Sign in with Apple when third-party login is offered
    social = dep_like(deps, "googlesignin", "google-signin", "google_sign_in", "fbsdkloginkit", "facebooklogin",
                      "react-native-fbsdk", "flutter_facebook_auth", "linesdk", "twitterkit", "kakao")
    shared_and_ios = proj.select(exts=IOS_SRC | SHARED_SRC, platform="ios-shipping")
    if not social and proj.any_match(r"GoogleAuthProvider|FacebookAuthProvider|GIDSignIn", shared_and_ios):
        social = ["third-party auth provider in code"]
    siwa = dep_like(deps, "apple-authentication", "sign_in_with_apple", "react-native-apple-authentication") or \
        proj.any_match(r"ASAuthorizationAppleIDProvider|SignInWithAppleButton|AppleAuthProvider|['\"]apple\.com['\"]",
                       shared_and_ios)
    if social and not siwa:
        F.append(C.finding("IOS-SIWA", "high", "ios", "Apple 4.8 Login Services",
                           "Third-party login without Sign in with Apple (or an equivalent private option)",
                           detail="Exceptions exist (company's own accounts only, enterprise/education logins, etc.).",
                           evidence=social[:5], fix="Offer Sign in with Apple alongside the social logins.", confidence="likely"))

    # App Tracking Transparency
    trackers = dep_like(deps, "google-mobile-ads", "google_mobile_ads", "googlemobileads", "fbaudiencenetwork",
                        "appsflyer", "adjust", "branch", "applovin", "ironsource", "unityads", "unity-ads",
                        "kochava", "singular", "fbsdkcorekit", "react-native-fbsdk", "facebook_app_events")
    att = dep_like(deps, "tracking-transparency", "tracking_transparency") or \
        proj.any_match(r"ATTrackingManager|requestTrackingPermission|requestTrackingAuthorization", shared_and_ios)
    if trackers and not att:
        F.append(C.finding("IOS-ATT", "high", "ios", "Apple 5.1.2 / App Tracking Transparency",
                           "Ads/attribution SDKs present but no ATT prompt found",
                           evidence=[f"{t} ({deps.get(t, '')})" for t in trackers[:6]],
                           fix="Request ATT before any tracking and configure SDKs not to track when denied; "
                               "add NSUserTrackingUsageDescription.", confidence="likely"))


# ---------------------------------------------------------------- shared checks
def shared_checks(proj, deps, kinds, ios, android, F, inv):
    src_all = proj.select(exts=IOS_SRC | ANDROID_SRC | SHARED_SRC)
    ui_text = [f for f in proj.select(exts={".strings", ".xcstrings", ".arb", ".xml", ".json", ".txt"})
               if (f.endswith((".strings", ".xcstrings", ".arb")) or os.path.basename(f) == "strings.xml"
                   or re.search(r"(^|/)(locales?|i18n|l10n|lang|langs|translations|strings)(/|$)", f, re.I))
               and not f.startswith("fastlane/")]
    searchable = src_all + ui_text

    # Placeholder content
    ph = proj.grep(r"lorem ipsum|coming soon|under construction|dummy text|placeholder text", searchable, re.I,
                   skip_comments=True)
    if ph:
        F.append(C.finding("PLACEHOLDER-CONTENT", "high", "both", "Apple 2.1 / Play Broken Functionality",
                           "Placeholder or unfinished text in app strings", evidence=ph,
                           fix="Replace with real content or remove the screen.", confidence="likely"))
    dev = proj.grep(r"https?://(localhost|127\.0\.0\.1|10\.0\.2\.2|192\.168\.\d+\.\d+)|https?://[\w.-]*\b(staging|stage|dev|qa|sandbox)\.[\w.-]+",
                    src_all, re.I, skip_comments=True)
    if dev:
        F.append(C.finding("DEV-ENDPOINTS", "medium", "both", "Apple 2.1 / Play Broken Functionality",
                           "Development or staging endpoints referenced in shipping code",
                           detail="Fine if only used in debug builds; confirm the release build talks to production.",
                           evidence=dev, fix="Select endpoints by build configuration; never ship a staging default.",
                           confidence="heuristic"))

    # Other platforms mentioned in iOS-facing code/strings
    if ios:
        ios_facing = [f for f in searchable if not proj.android_path(f)]
        other = proj.grep(r"Google Play|Play Store|play\.google\.com|\bAndroid\b", ios_facing, skip_comments=True)
        other = [h for h in other if not re.search(r"Platform\.OS|isAndroid|TargetPlatform|Platform\.select", h)]
        if other:
            F.append(C.finding("IOS-OTHER-PLATFORM", "medium", "ios", "Apple 2.3.10",
                               "Android / Google Play references in code or strings that may ship on iOS",
                               detail="Fine only if these never render on iOS.", evidence=other,
                               fix="Make store badges, links and copy platform-aware.", confidence="heuristic"))

    # Account deletion
    auth_deps = dep_like(deps, "firebase_auth", "firebase/auth", "firebaseauth", "firebase-auth", "supabase", "amplify",
                         "auth0", "clerk", "appwrite", "parse-sdk", "pocketbase")
    signup = proj.grep(r"createUserWithEmailAndPassword|\bsignUp\b|\bsign_up\b|registerUser|createAccount|\bsignUpWith",
                       src_all, max_hits=3, skip_comments=True)
    if auth_deps or signup:
        deletion = proj.any_match(r"delete[_ -]?account|deleteAccount|deleteUser|currentUser[?!]?\.delete\(|user\.delete\(|"
                                  r"removeAccount|closeAccount|account[_-]?deletion|deactivateAccount|deleteMyAccount",
                                  searchable, re.I)
        if not deletion:
            F.append(C.finding("ACCOUNT-DELETION", "high", "both", "Apple 5.1.1(v) / Play account deletion",
                               "Account creation found but no account-deletion flow",
                               evidence=(signup or [f"{d} ({deps.get(d, '')})" for d in auth_deps])[:4],
                               fix="Add in-app deletion that removes the account and its data; for Play also publish a web deletion link.",
                               confidence="heuristic"))
        else:
            F.append(C.finding("ACCOUNT-DELETION-VERIFY", "info", "both", "Apple 5.1.1(v) / Play",
                               "Account deletion code found: verify it's reachable in the UI and deletes server data",
                               confidence="heuristic"))

    # In-app purchases, restore, subscriptions, external payments
    iap = dep_like(deps, "react-native-iap", "react-native-purchases", "purchases_flutter", "purchases-ios", "revenuecat",
                   "in_app_purchase", "billingclient", "billing-ktx", "expo-in-app-purchases", "cordova-plugin-purchase",
                   "@capgo/native-purchases")
    if proj.any_match(r"^\s*import StoreKit|SKPaymentQueue|Product\.products\(", proj.select(exts=IOS_SRC), re.M):
        iap.append("StoreKit (native)")
    if iap:
        restore = proj.any_match(r"restorePurchases|restoreCompletedTransactions|AppStore\.sync\(|restoreTransactions|"
                                 r"getAvailablePurchases|syncPurchases|restore_purchases|restore purchases?",
                                 searchable, re.I)
        if ios and not restore:
            F.append(C.finding("IAP-RESTORE", "high", "ios", "Apple 3.1.1",
                               "In-app purchases without a Restore Purchases mechanism", evidence=iap[:4],
                               fix="Add a visible Restore button (paywall and settings).", confidence="likely"))
        subs = proj.any_match(r"auto[-_ ]?renew|SubscriptionInfo|getSubscriptions|subscriptionPeriod|purchasePackage|"
                              r"requestSubscription|isAutoRenewing|subscriptionOfferDetails|\bpaywall\b", src_all, re.I) \
            or bool(dep_like(deps, "react-native-purchases", "purchases_flutter", "purchases-ios", "revenuecat"))
        terms = proj.any_match(r"terms of (use|service)|\bEULA\b|stdeula|/terms\b|/tos\b", searchable, re.I)
        if subs and not terms:
            F.append(C.finding("SUBS-DISCLOSURE", "medium", "both", "Apple 3.1.2 / Play Subscriptions",
                               "Subscriptions found but no Terms of Use / EULA link detected",
                               fix="Show price, period, trial terms, and Terms/EULA + privacy links on the paywall.",
                               confidence="heuristic"))
    pay = dep_like(deps, "stripe", "paypal", "braintree", "adyen", "squareup", "razorpay", "paystack", "mollie")
    if pay:
        F.append(C.finding("EXTERNAL-PAYMENTS", "medium" if not iap else "info", "both", "Apple 3.1.1 / Play Payments",
                           "Non-store payment SDK present" + (" and no store billing" if not iap else ""),
                           detail="Fine for physical goods and services used outside the app. Digital content or features "
                                  "need IAP / Play Billing, except under the US storefront rules and programs.",
                           evidence=[f"{p} ({deps.get(p, '')})" for p in pay[:4]],
                           fix="Map every purchase path to the allowed mechanism per storefront.", confidence="heuristic"))

    # Third-party AI
    ai = dep_like(deps, "openai", "anthropic", "generative-ai", "generativeai", "@google/genai", "google_generative_ai",
                  "firebase_vertexai", "firebase_ai", "vertexai", "firebaseai", "langchain", "replicate", "groq",
                  "openrouter", "mistral")
    ai_hits = proj.grep(r"api\.openai\.com|api\.anthropic\.com|generativelanguage\.googleapis\.com|api\.mistral\.ai|"
                        r"api\.groq\.com|openrouter\.ai|api\.replicate\.com", src_all, max_hits=3)
    if ai or ai_hits:
        F.append(C.finding("THIRD-PARTY-AI", "medium", "both", "Apple 5.1.2(i) / Play User Data + AI-Generated Content",
                           "Personal data may be sent to a third-party AI provider",
                           detail="Needs disclosure naming the provider and explicit consent before sharing personal data; "
                                  "Play also requires in-app reporting of offensive AI output.",
                           evidence=ai[:4] + ai_hits, fix="Add a consent screen, update the privacy policy and both store forms, "
                                                          "and add a report/flag action on AI output.",
                           confidence="likely"))

    # Secrets shipped in the client (not a store rule, but serious)
    secret_rx = r"\bsk-(?:proj-|ant-)?(?=[A-Za-z_\-]*\d)[A-Za-z0-9_\-]{20,}|\bsk_live_[0-9A-Za-z]{20,}|\bAKIA[0-9A-Z]{16}\b"
    sec = proj.grep(secret_rx, src_all + [f for f in proj.files if proj.ext(f) in {".json", ".plist", ".xml", ".properties"}])
    if sec:
        red = [re.sub(secret_rx, lambda m: m.group(0)[:7] + "…[redacted]", h) for h in sec]
        F.append(C.finding("CLIENT-SECRETS", "high", "both", "Security (not a store rule)",
                           "Secret API keys appear to be embedded in the app", evidence=red,
                           fix="Move calls behind your backend; rotate the exposed keys.", confidence="likely"))

    # User-generated content / chat
    chat = dep_like(deps, "stream-chat", "stream_chat", "streamchat", "sendbird", "twilio/conversations",
                    "twilio-conversations", "gifted-chat", "flutter_chat", "cometchat", "talkjs", "pubnub")
    if chat:
        report = proj.any_match(r"\breport(User|Content|Message|Post|Abuse|Comment)?\b", searchable, re.I)
        block = proj.any_match(r"\bblock(User|edUsers|Contact)?\b|\bmute(User)?\b", searchable, re.I)
        if not (report and block):
            F.append(C.finding("UGC-MODERATION", "high", "both", "Apple 1.2 / Play UGC + Child Safety Standards",
                               "Chat/UGC SDK present but " + ("report" if not report else "") +
                               (" and " if not report and not block else "") + ("block" if not block else "") +
                               " functionality not found",
                               evidence=chat[:4], fix="Add report, block, content filtering and a published contact.",
                               confidence="heuristic"))
        else:
            F.append(C.finding("UGC-VERIFY", "info", "both", "Apple 1.2 / Play UGC",
                               "Chat/UGC present: verify report, block, filter and contact work end to end", evidence=chat[:4]))

    # OTA updates
    ota = dep_like(deps, "expo-updates", "code-push", "codepush", "capacitor-updater", "hot-update", "hot-updater")
    if any(os.path.basename(f) == "shorebird.yaml" for f in proj.files):
        ota.append("shorebird")
    if ota:
        F.append(C.finding("OTA-UPDATES", "low", "both", "Apple 2.5.2 / 4.7 / Play Device and Network Abuse",
                           "Over-the-air update mechanism present", evidence=ota,
                           detail="Keep OTA updates to fixes within the reviewed purpose; ship new features through review.",
                           confidence="certain"))

    # Thin wrapper risk
    if kinds & {"capacitor", "cordova"}:
        F.append(C.finding("WEBVIEW-APP", "medium", "both", "Apple 4.2 / Play Limited Functionality",
                           "Web-technology app: make sure it offers native value beyond the website",
                           detail="Offline use, push, native navigation, device features, widgets.", confidence="heuristic"))
    else:
        for exts, rx, plat in ((IOS_SRC, r"WKWebView", "ios"), (ANDROID_SRC, r"\bloadUrl\(\s*\"https?://", "android")):
            files = proj.select(exts=exts)
            if files and len(files) < 8 and proj.any_match(rx, files):
                F.append(C.finding(f"WEBVIEW-WRAPPER-{plat.upper()}", "medium", plat, "Apple 4.2 / Play Limited Functionality",
                                   "Small native codebase that loads a website in a WebView",
                                   detail=f"{len(files)} source files; repackaged websites are rejected.",
                                   evidence=proj.grep(rx, files, max_hits=3), confidence="heuristic"))

    # SDK inventory
    sdks = []
    for name, src in sorted(deps.items()):
        cats = C.classify_sdk(name)
        if cats:
            sdks.append({"name": name, "source": src, "categories": sorted({c for c, _ in cats}),
                         "implies": sorted({i for _, i in cats})})
    inv["sdks"] = sdks
    if sdks:
        F.append(C.finding("DATA-INVENTORY", "info", "both", "Apple privacy label / Play Data safety",
                           f"{len(sdks)} SDKs with data-collection implications: compare with both store forms",
                           evidence=[f"{s['name']}: {', '.join(s['categories'])}" for s in sdks], confidence="certain"))
    replay = [s["name"] for s in sdks if "session-replay" in s["categories"]]
    if replay:
        F.append(C.finding("SESSION-REPLAY", "medium", "both", "Apple 5.1.1 / Play User Data",
                           "Session-replay SDK present", evidence=replay,
                           fix="Disclose it, mask sensitive fields, and reflect it in both store forms.", confidence="certain"))


# ---------------------------------------------------------------- Android checks
def android_checks(proj, deps, kinds, args, F, inv):
    manifests = [f for f in proj.select(name="AndroidManifest.xml") if "/debug/" not in f]
    features, perms = [], set()
    for rel in manifests:
        try:
            root = ET.fromstring(proj.read_bytes(rel))
        except ET.ParseError:
            continue
        found, facts = C.analyze_android_manifest(root, rel, merged=False)
        F.extend(found)
        features += facts["features"]
        perms |= set(facts["permissions"])
    cfg, cfg_rel = expo_config(proj)
    if cfg:
        a = cfg.get("android") or {}
        blocked = {p if "." in p else "android.permission." + p for p in a.get("blockedPermissions") or []}
        for p in a.get("permissions") or []:
            full = p if "." in p else "android.permission." + p
            if full in blocked:
                continue
            perms.add(full)
            if full in C.RESTRICTED_PERMISSIONS:
                sev, rule, fix = C.RESTRICTED_PERMISSIONS[full]
                F.append(C.finding(f"AND-PERM-{full.split('.')[-1]}", sev, "android", rule,
                                   f"Restricted permission requested: {full.split('.')[-1]}", evidence=[cfg_rel], fix=fix,
                                   confidence="certain"))
    for dep, adds in (("expo-media-library", ["READ_MEDIA_IMAGES", "READ_MEDIA_VIDEO"]),):
        if dep_present(deps, dep):
            F.append(C.finding("AND-MERGED-PERMS", "medium", "android", "Photo and Video Permissions policy",
                               f"{dep} can add {', '.join(adds)} through manifest merging",
                               fix="Inspect the merged manifest of the release AAB; remove with tools:node=\"remove\" if not core.",
                               confidence="heuristic"))
    ads = dep_like(deps, "play-services-ads", "google-mobile-ads", "google_mobile_ads")
    if ads:
        F.append(C.finding("AND-AD-ID", "info", "android", "Advertising ID declaration",
                           "Ads SDK adds the AD_ID permission: complete the Advertising ID declaration", evidence=ads))
    inv["android_permissions"] = sorted(perms)

    # targetSdk
    gradle = [f for f in proj.files if f.endswith((".gradle", ".gradle.kts"))]
    toml = {f: proj.read(f) for f in proj.files if f.endswith(".toml") and "libs.versions" in f}
    ext_vals = {}
    for rel in gradle:
        for m in re.finditer(r"\b(targetSdkVersion|targetSdk|compileSdkVersion|compileSdk)\s*=\s*(\d+)", proj.read(rel)):
            ext_vals.setdefault(m.group(1), int(m.group(2)))
    resolved, unresolved = [], []
    for rel in gradle:
        for m in re.finditer(r"\btargetSdk(?:Version)?\s*(?:=|\s)\s*([^\s\n,)]+)", proj.read(rel)):
            v = m.group(1).strip("()")
            if v.isdigit():
                resolved.append((int(v), rel))
            elif v.startswith(("rootProject", "ext.", "project.ext")):
                n = ext_vals.get("targetSdkVersion") or ext_vals.get("targetSdk")
                (resolved if n else unresolved).append((n, rel) if n else (v, rel))
            elif v.startswith("libs.versions."):
                key = v.split(".")[2]
                val = None
                for t in toml.values():
                    mm = re.search(rf"^\s*{re.escape(key)}\s*=\s*\"(\d+)\"", t, re.M)
                    if mm:
                        val = int(mm.group(1))
                (resolved if val else unresolved).append((val, rel) if val else (v, rel))
            else:
                unresolved.append((v, rel))
    if cfg:
        ebp = expo_plugins(cfg).get("expo-build-properties", {}).get("android", {})
        if ebp.get("targetSdkVersion"):
            resolved.append((int(ebp["targetSdkVersion"]), cfg_rel))
    threshold, kind = C.play_target_threshold(features, args.play_target_sdk)
    inv["android_target_sdk"] = sorted({v for v, _ in resolved})
    low = [(v, r) for v, r in resolved if v < threshold]
    if low:
        F.append(C.finding("AND-TARGET-SDK", "blocker", "android", "Play target API level requirement",
                           f"targetSdk below {threshold} ({kind})", evidence=[f"{r}: {v}" for v, r in low],
                           detail="Play Console refuses new apps and updates below the required target.",
                           fix=f"Set targetSdk to {threshold}+ and test the behavior changes of each Android version you skip.",
                           confidence="likely"))
    if not resolved and (unresolved or kinds & {"expo", "flutter", "react-native"}):
        F.append(C.finding("AND-TARGET-SDK-UNKNOWN", "info", "android", "Play target API level requirement",
                           "targetSdk comes from the framework or a variable; check it in the built AAB",
                           evidence=[f"{r}: {v}" for v, r in unresolved[:3]],
                           fix="Run inspect_android.py on the release AAB.", confidence="certain"))

    # Native code and 16 KB pages
    android_files = [f for f in proj.files if proj.android_path(f)]
    so_files = [f for f in android_files if f.endswith(".so")]
    native = so_files or any(os.path.basename(f) in ("CMakeLists.txt", "Android.mk") for f in android_files) \
        or kinds & {"react-native", "flutter", "unity", "expo"}
    bad = []
    for rel in so_files:
        if not re.search(r"(arm64-v8a|x86_64)/", rel):
            continue
        aligns = C.elf_load_alignments(proj.read_bytes(rel))
        if aligns and min(aligns) < C.PAGE_16K:
            bad.append(f"{rel}: LOAD align {min(aligns)}")
    if bad:
        F.append(C.finding("AND-16KB-PREBUILT", "blocker", "android", "Play 16 KB page size requirement",
                           "Prebuilt native libraries are not 16 KB aligned", evidence=bad,
                           fix="Rebuild with NDK r28+ (or -Wl,-z,max-page-size=16384) or update the vendor library.",
                           confidence="certain"))
    agp = None
    for rel in gradle + list(toml):
        t = proj.read(rel)
        for rx in (r"com\.android\.tools\.build:gradle:([\d.]+)",
                   r"id\s*\(?\s*[\"']com\.android\.(?:application|library)[\"']\s*\)?\s*version\s*[\"']([\d.]+)",
                   r"^\s*(?:agp|androidGradlePlugin|android-gradle-plugin|androidGradle|android_gradle_plugin|androidGradlePluginVersion)\s*=\s*\"([\d.]+)\""):
            m = re.search(rx, t, re.M)
            if m:
                agp = m.group(1)
                break
        if agp:
            break
    inv["agp_version"] = agp
    if native and agp and C.version_tuple(agp) < (8, 5, 1):
        F.append(C.finding("AND-AGP-16KB", "high", "android", "Play 16 KB page size requirement",
                           f"Android Gradle Plugin {agp} with native code",
                           detail="AGP 8.5.1+ is needed for 16 KB zip alignment of uncompressed native libraries.",
                           fix="Upgrade AGP to 8.5.1 or later.", confidence="likely"))
    ndk = None
    for rel in gradle:
        m = re.search(r"ndkVersion\s*=?\s*[\"']?(\d+)", proj.read(rel))
        if m:
            ndk = int(m.group(1))
    if ndk is not None and ndk < 28 and any(os.path.basename(f) in ("CMakeLists.txt", "Android.mk") for f in android_files):
        F.append(C.finding("AND-NDK-16KB", "medium", "android", "Play 16 KB page size requirement",
                           f"NDK r{ndk} builds 4 KB-aligned libraries by default",
                           fix="Use NDK r28+, or add -Wl,-z,max-page-size=16384 to the linker flags.", confidence="likely"))
    if native:
        F.append(C.finding("AND-16KB-VERIFY", "info", "android", "Play 16 KB page size requirement",
                           "Native code present: verify 16 KB alignment on the release AAB/APK",
                           fix="Run inspect_android.py on the build output.", confidence="certain"))


# ---------------------------------------------------------------- store metadata (fastlane)
PROMO = re.compile(r"#\s*1\b|\bbest\b|\btop\b|\bfree\b|\bno ads\b|%\s*off|\bsale\b|\bdiscount\b|\bnumber one\b", re.I)


def metadata_checks(proj, F, inv, login_present):
    meta = [f for f in proj.files if "fastlane/metadata/" in f and f.endswith(".txt")]
    urls = {}
    for rel in meta:
        text = proj.read(rel).strip()
        base = os.path.basename(rel)
        android = "/metadata/android/" in rel
        if "review_information" in rel:
            continue
        if base.endswith("_url.txt") and text:
            urls[text] = rel
        limits = ({"title.txt": 30, "short_description.txt": 80, "full_description.txt": 4000} if android else
                  {"name.txt": 30, "subtitle.txt": 30, "keywords.txt": 100, "promotional_text.txt": 170, "description.txt": 4000})
        if base in limits and len(text) > limits[base]:
            F.append(C.finding(f"META-LENGTH-{base}", "blocker", "android" if android else "ios", "Store field limits",
                               f"{base} is {len(text)} characters (limit {limits[base]})", evidence=[rel], confidence="certain"))
        if base in ("title.txt", "name.txt", "subtitle.txt"):
            if EMOJI.search(text):
                F.append(C.finding(f"META-EMOJI-{base}", "high" if android else "medium", "android" if android else "ios",
                                   "Play Metadata" if android else "Apple 2.3.7", f"Emoji in {base}: \"{text}\"",
                                   evidence=[rel], fix="Remove emojis and repeated special characters.", confidence="certain"))
            if PROMO.search(text):
                F.append(C.finding(f"META-PROMO-{base}", "high" if android else "medium", "android" if android else "ios",
                                   "Play Metadata" if android else "Apple 2.3.7",
                                   f"Ranking, price or promotional wording in {base}: \"{text}\"", evidence=[rel],
                                   fix="Describe the app; put promotions in the description or promotional text.",
                                   confidence="likely"))
        if not android and re.search(r"Google Play|Play Store|\bAndroid\b", text):
            F.append(C.finding(f"META-OTHER-PLATFORM-{base}", "high", "ios", "Apple 2.3.10",
                               f"Other-platform reference in iOS metadata ({base})", evidence=[rel], confidence="certain"))
        if re.search(r"lorem ipsum|coming soon|\bTBD\b|\bTODO\b", text, re.I):
            F.append(C.finding(f"META-PLACEHOLDER-{base}", "high", "android" if android else "ios", "Apple 2.1 / 2.3",
                               f"Placeholder text in {base}", evidence=[rel], confidence="certain"))
    review = [f for f in proj.files if "fastlane/metadata/review_information/" in f]
    inv["fastlane_metadata"] = bool(meta)
    if login_present and meta:
        demo_user = next((f for f in review if f.endswith("demo_user.txt")), None)
        if not demo_user or not proj.read(demo_user).strip():
            F.append(C.finding("REVIEW-DEMO-ACCOUNT", "high", "ios", "Apple 2.1 (information needed)",
                               "App has sign-in but fastlane review_information has no demo user",
                               fix="Provide a permanent demo account without 2FA, plus notes on where gated features are.",
                               confidence="likely"))
    return urls


def collect_urls(proj, meta_urls):
    rx = re.compile(r"https?://[^\s\"'<>)\]}`,]+")
    want = re.compile(r"privacy|terms|tos\b|eula|legal|support|help|contact|delete|deletion|account", re.I)
    urls = dict(meta_urls)
    for rel in proj.select(exts=IOS_SRC | ANDROID_SRC | SHARED_SRC | {".json", ".xml", ".plist", ".strings", ".txt"}):
        for m in rx.finditer(proj.read(rel)):
            u = m.group(0).rstrip(".;")
            if want.search(u) and not re.search(r"schemas\.android|apple\.com/DTDs|w3\.org|example\.com|localhost", u):
                urls.setdefault(u, rel)
    return [{"url": u, "found_in": r} for u, r in sorted(urls.items())][:60]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project_dir")
    ap.add_argument("--json", help="write findings and inventory to this file")
    ap.add_argument("--min-ios-deployment", default=C.MIN_IOS_DEPLOYMENT)
    ap.add_argument("--play-target-sdk", type=int, default=C.PLAY_TARGET_SDK)
    args = ap.parse_args()
    if not os.path.isdir(args.project_dir):
        sys.exit(f"not a directory: {args.project_dir}")

    proj = Project(args.project_dir)
    deps = collect_dependencies(proj)
    kinds, ios, android = detect_kinds(proj, deps)
    F, inv = [], {"dependencies_found": len(deps)}
    if ios:
        ios_checks(proj, deps, kinds, args, F, inv)
    if android:
        android_checks(proj, deps, kinds, args, F, inv)
    shared_checks(proj, deps, kinds, ios, android, F, inv)
    login = any(f["id"].startswith(("ACCOUNT-DELETION", "IOS-SIWA")) for f in F) or bool(
        dep_like(deps, "auth", "signin", "sign_in", "login"))
    meta_urls = metadata_checks(proj, F, inv, login)
    inv["urls_to_check"] = collect_urls(proj, meta_urls)

    detected = {"kinds": sorted(kinds), "ios": ios, "android": android, "files_scanned": len(proj.files)}
    C.print_report(f"scan_project: {proj.root}", F, extra={"detected": detected,
                                                            "urls_to_check": len(inv["urls_to_check"])})
    if args.json:
        C.write_json(args.json, {"tool": "scan_project", "baseline": C.BASELINE_DATE, "root": proj.root,
                                 "detected": detected, "findings": C.sort_findings(F), "inventory": inv})
        print(f"\nJSON written to {args.json}")


if __name__ == "__main__":
    main()
