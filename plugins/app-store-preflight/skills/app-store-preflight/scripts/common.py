"""Shared helpers and baseline rules for the app-store-preflight scripts.

Baseline values are a dated snapshot (see BASELINE_DATE). Every script accepts
command-line overrides so a run can apply newer values found in the live sources.
"""
import json
import re
import struct

BASELINE_DATE = "2026-12-16"

# Apple
MIN_IOS_SDK = 26           # Xcode 26 / iOS 26 SDK required since 2026-04-28
MIN_XCODE = 26
MIN_IOS_DEPLOYMENT = "13.0"  # iOS/iPadOS apps must target iOS 13+ since 2026-09-09

# Google Play
PLAY_TARGET_SDK = 36       # phones/tablets, since 2026-08-31
PLAY_TARGET_SDK_WEAR_AUTO = 35
PLAY_TARGET_SDK_TV_XR = 34
PAGE_16K = 16384

SEVERITY_ORDER = ["blocker", "high", "medium", "low", "info"]
CONFIDENCE = ("certain", "likely", "heuristic")


def finding(fid, severity, platform, rule, title, detail="", evidence=None,
            fix="", confidence="likely"):
    assert severity in SEVERITY_ORDER, severity
    assert confidence in CONFIDENCE, confidence
    return {
        "id": fid,
        "severity": severity,
        "confidence": confidence,
        "platform": platform,
        "rule": rule,
        "title": title,
        "detail": detail,
        "evidence": list(evidence or [])[:15],
        "fix": fix,
    }


def sort_findings(findings):
    return sorted(findings, key=lambda f: (SEVERITY_ORDER.index(f["severity"]), f["platform"], f["id"]))


def print_report(title, findings, extra=None):
    print(f"== {title} ==")
    print(f"(baseline rules {BASELINE_DATE}; findings are leads to confirm, not verdicts)\n")
    if extra:
        for k, v in extra.items():
            print(f"{k}: {v}")
        print()
    if not findings:
        print("No findings.")
        return
    for f in sort_findings(findings):
        print(f"[{f['severity'].upper()}|{f['confidence']}] {f['id']} ({f['platform']}; {f['rule']}): {f['title']}")
        if f["detail"]:
            print(f"    {f['detail']}")
        for e in f["evidence"]:
            print(f"    - {e}")
        if f["fix"]:
            print(f"    fix: {f['fix']}")
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITY_ORDER}
    print("\nCounts: " + ", ".join(f"{k}={v}" for k, v in counts.items()))


def write_json(path, payload):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)


def version_tuple(v):
    nums = re.findall(r"\d+", str(v))
    return tuple(int(n) for n in nums[:3]) if nums else (0,)


# ---------------------------------------------------------------- iOS purpose strings
VAGUE_PATTERNS = [
    r"^(this )?app (needs|requires|uses|wants)\b",
    r"^we (need|require|use)\b",
    r"^(allow|let) \S+ (to )?(access|use) (your )?[\w ]+\.?$",
    r"^(camera|location|photos?|microphone|contacts|bluetooth|calendar|tracking|motion|face ?id)( access| permission| usage)?\.?$",
    r"^(needed|required)( for (the )?app)?\.?$",
    r"^for (the )?app\.?$",
]


def judge_purpose_string(key, text):
    """Return (severity, reason) if a purpose string is likely to be rejected, else None."""
    t = (text or "").strip()
    if not t:
        return ("blocker", "empty purpose string")
    low = t.lower()
    if "$(product_name)" in low and len(t) < 60:
        return ("medium", "looks like a generated default; say which feature uses it and why")
    if len(t) < 30:
        return ("medium", f"very short ({len(t)} chars); explain which feature uses it and why")
    for p in VAGUE_PATTERNS:
        if re.search(p, low):
            return ("medium", "generic wording; Apple 5.1.1 expects the specific use to be explained")
    return None


# ---------------------------------------------------------------- Android permissions
RESTRICTED_PERMISSIONS = {
    "android.permission.READ_MEDIA_IMAGES": ("high", "Photo and Video Permissions policy",
        "Only for apps whose core function needs broad photo access, with a Play Console declaration. Otherwise use the Android Photo Picker and remove the permission."),
    "android.permission.READ_MEDIA_VIDEO": ("high", "Photo and Video Permissions policy",
        "Only for apps whose core function needs broad video access, with a declaration. Otherwise use the Photo Picker."),
    "android.permission.MANAGE_EXTERNAL_STORAGE": ("high", "All files access policy",
        "Only for file managers, backup, antivirus, document management etc., with a declaration. Use Storage Access Framework or MediaStore."),
    "android.permission.QUERY_ALL_PACKAGES": ("high", "Package (App) Visibility policy",
        "Only when the core function needs to see all installed apps. Use <queries> for specific packages."),
    "android.permission.ACCESS_BACKGROUND_LOCATION": ("high", "Location Permissions policy",
        "Needs a declaration, a demo video and a prominent in-app disclosure. Prefer foreground-only location."),
    "android.permission.ACCESS_FINE_LOCATION": ("medium", "Location Permissions policy (from 2027-01-27)",
        "Apps targeting API 37+ must use the location button for one-time precise location; broader fine location needs a declaration."),
    "android.permission.READ_CONTACTS": ("medium", "Contacts Permissions policy (from 2027-01-27)",
        "Only apps that can't work without broad contact access. Use the Android Contact Picker or share sheet."),
    "android.permission.WRITE_CONTACTS": ("medium", "Contacts Permissions policy (from 2027-01-27)",
        "Only if broad contact management is core functionality."),
    "android.permission.READ_SMS": ("high", "SMS and Call Log Permissions policy",
        "Only for the default SMS handler or an approved exception. Use SMS Retriever / SMS User Consent API for OTP."),
    "android.permission.RECEIVE_SMS": ("high", "SMS and Call Log Permissions policy", "Default handler or approved exception only."),
    "android.permission.SEND_SMS": ("high", "SMS and Call Log Permissions policy", "Default handler or approved exception only."),
    "android.permission.RECEIVE_MMS": ("high", "SMS and Call Log Permissions policy", "Default handler or approved exception only."),
    "android.permission.RECEIVE_WAP_PUSH": ("high", "SMS and Call Log Permissions policy", "Default handler or approved exception only."),
    "android.permission.READ_CALL_LOG": ("high", "SMS and Call Log Permissions policy",
        "Default handler or approved exception only; phone-call account verification is no longer allowed from 2027-01-27."),
    "android.permission.WRITE_CALL_LOG": ("high", "SMS and Call Log Permissions policy", "Default handler or approved exception only."),
    "android.permission.PROCESS_OUTGOING_CALLS": ("high", "SMS and Call Log Permissions policy", "Default handler or approved exception only."),
    "android.permission.USE_EXACT_ALARM": ("high", "Exact alarm permission policy",
        "Reserved for alarm clock and calendar apps. Use SCHEDULE_EXACT_ALARM (user-granted) or inexact alarms."),
    "android.permission.SCHEDULE_EXACT_ALARM": ("low", "Exact alarm permission",
        "User-granted on Android 14+; make sure the feature degrades gracefully when denied."),
    "android.permission.USE_FULL_SCREEN_INTENT": ("medium", "Full-screen intent policy",
        "Granted by default only to calling and alarm apps (Android 14+). Otherwise use high-priority notifications."),
    "android.permission.REQUEST_INSTALL_PACKAGES": ("high", "REQUEST_INSTALL_PACKAGES policy",
        "Only when installing packages is core functionality (e.g. a file manager or enterprise MDM)."),
    "android.permission.SYSTEM_ALERT_WINDOW": ("medium", "Device and Network Abuse / overlay rules",
        "Overlays must be core functionality and user-visible."),
    "android.permission.BIND_ACCESSIBILITY_SERVICE": ("high", "Accessibility API policy",
        "Must be for genuine accessibility use, with prominent disclosure and the correct isAccessibilityTool flag."),
    "com.google.android.gms.permission.AD_ID": ("info", "Advertising ID declaration",
        "Complete the Advertising ID declaration in Play Console and reflect ad ID collection in Data safety."),
}

FGS_TYPE_TO_PERMISSION = {
    "camera": "FOREGROUND_SERVICE_CAMERA",
    "connectedDevice": "FOREGROUND_SERVICE_CONNECTED_DEVICE",
    "dataSync": "FOREGROUND_SERVICE_DATA_SYNC",
    "health": "FOREGROUND_SERVICE_HEALTH",
    "location": "FOREGROUND_SERVICE_LOCATION",
    "mediaPlayback": "FOREGROUND_SERVICE_MEDIA_PLAYBACK",
    "mediaProcessing": "FOREGROUND_SERVICE_MEDIA_PROCESSING",
    "mediaProjection": "FOREGROUND_SERVICE_MEDIA_PROJECTION",
    "microphone": "FOREGROUND_SERVICE_MICROPHONE",
    "phoneCall": "FOREGROUND_SERVICE_PHONE_CALL",
    "remoteMessaging": "FOREGROUND_SERVICE_REMOTE_MESSAGING",
    "shortService": None,
    "specialUse": "FOREGROUND_SERVICE_SPECIAL_USE",
    "systemExempted": "FOREGROUND_SERVICE_SYSTEM_EXEMPTED",
}

ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
TOOLS_NS = "{http://schemas.android.com/tools}"


def analyze_android_manifest(root, where, merged=False):
    """Analyze a parsed AndroidManifest (ElementTree root). Returns (findings, facts)."""
    out = []
    facts = {"permissions": [], "fgs_types": [], "features": [], "targetSdk": None, "minSdk": None,
             "package": root.get("package"), "versionCode": root.get(ANDROID_NS + "versionCode"),
             "versionName": root.get(ANDROID_NS + "versionName")}
    removed = set()
    perms = []
    for tag in ("uses-permission", "uses-permission-sdk-23"):
        for el in root.iter(tag):
            name = el.get(ANDROID_NS + "name")
            if not name:
                continue
            if el.get(TOOLS_NS + "node") == "remove":
                removed.add(name)
            else:
                perms.append(name)
    perms = [p for p in perms if p not in removed]
    facts["permissions"] = sorted(set(perms))
    facts["removed_permissions"] = sorted(removed)
    sdk = root.find("uses-sdk")
    if sdk is not None:
        facts["targetSdk"] = sdk.get(ANDROID_NS + "targetSdkVersion")
        facts["minSdk"] = sdk.get(ANDROID_NS + "minSdkVersion")
    for el in root.iter("uses-feature"):
        n = el.get(ANDROID_NS + "name")
        if n:
            facts["features"].append(n)

    label = "merged manifest" if merged else "source manifest"
    for p in facts["permissions"]:
        if p in RESTRICTED_PERMISSIONS:
            sev, rule, fix = RESTRICTED_PERMISSIONS[p]
            restricted = sev not in ("info", "low")
            out.append(finding(f"AND-PERM-{p.split('.')[-1]}", sev, "android", rule,
                               f"{'Restricted permission' if restricted else 'Permission'} declared: {p.split('.')[-1]}",
                               detail=(f"Found in {label}. Play rejects restricted permissions that aren't justified by core functionality."
                                       if restricted else f"Found in {label}."),
                               evidence=[where], fix=fix, confidence="certain"))
    # Accessibility services declared via <service android:permission=...>
    for svc in root.iter("service"):
        sp = svc.get(ANDROID_NS + "permission") or ""
        if sp.endswith("BIND_ACCESSIBILITY_SERVICE"):
            sev, rule, fix = RESTRICTED_PERMISSIONS["android.permission.BIND_ACCESSIBILITY_SERVICE"]
            out.append(finding("AND-ACCESSIBILITY", sev, "android", rule, "Accessibility service declared",
                               evidence=[f"{where}: service {svc.get(ANDROID_NS + 'name')}"], fix=fix, confidence="certain"))
        types = svc.get(ANDROID_NS + "foregroundServiceType")
        if types:
            for t in types.split("|"):
                t = t.strip()
                facts["fgs_types"].append(t)
                needed = FGS_TYPE_TO_PERMISSION.get(t)
                if needed and ("android.permission." + needed) not in facts["permissions"]:
                    out.append(finding(f"AND-FGS-PERM-{t}", "high", "android", "Foreground service types (Android 14+)",
                                       f"Foreground service type '{t}' without the {needed} permission",
                                       detail="Starting this service crashes on Android 14+ without the matching permission.",
                                       evidence=[f"{where}: service {svc.get(ANDROID_NS + 'name')}"],
                                       fix=f"Add <uses-permission android:name=\"android.permission.{needed}\"/> or remove the type.",
                                       confidence="certain" if merged else "likely"))
    if facts["fgs_types"]:
        out.append(finding("AND-FGS-DECLARATION", "medium", "android", "Foreground service declaration",
                           "Foreground service types need a Play Console declaration with a demo video",
                           detail="Types: " + ", ".join(sorted(set(facts["fgs_types"]))) +
                                  ". Geofencing stops being an approved use case on 2027-01-27.",
                           evidence=[where],
                           fix="Complete App content > Foreground service permissions for each type, with a description, user impact and video.",
                           confidence="certain"))
    app = root.find("application")
    if app is not None:
        if (app.get(ANDROID_NS + "debuggable") or "").lower() == "true":
            out.append(finding("AND-DEBUGGABLE", "blocker", "android", "Upload requirement",
                               "android:debuggable=\"true\"", detail="Play Console refuses debuggable uploads.",
                               evidence=[where], fix="Remove the attribute; build the release variant.", confidence="certain"))
        if (app.get(ANDROID_NS + "usesCleartextTraffic") or "").lower() == "true":
            out.append(finding("AND-CLEARTEXT", "low", "android", "Security best practice",
                               "Cleartext (HTTP) traffic allowed app-wide", evidence=[where],
                               fix="Use HTTPS, or scope exceptions with a network security config.", confidence="certain"))
    return out, facts


def play_target_threshold(features, base=None):
    base = base or PLAY_TARGET_SDK
    f = set(features or [])
    if "android.hardware.type.watch" in f or "android.hardware.type.automotive" in f:
        return min(base, PLAY_TARGET_SDK_WEAR_AUTO), "Wear OS / Automotive"
    if "android.software.leanback" in f or "android.software.xr.api.openxr" in f or "android.software.xr.immersive" in f:
        return min(base, PLAY_TARGET_SDK_TV_XR), "Android TV / XR"
    return base, "phone/tablet"


# ---------------------------------------------------------------- ELF / 16 KB
def elf_load_alignments(data):
    """Return list of p_align values for PT_LOAD segments, or None if not ELF."""
    if len(data) < 64 or data[:4] != b"\x7fELF":
        return None
    is64 = data[4] == 2
    endian = "<" if data[5] == 1 else ">"
    if is64:
        e_phoff = struct.unpack_from(endian + "Q", data, 0x20)[0]
        e_phentsize, e_phnum = struct.unpack_from(endian + "HH", data, 0x36)
    else:
        e_phoff = struct.unpack_from(endian + "I", data, 0x1C)[0]
        e_phentsize, e_phnum = struct.unpack_from(endian + "HH", data, 0x2A)
    aligns = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        if off + e_phentsize > len(data):
            break
        p_type = struct.unpack_from(endian + "I", data, off)[0]
        if p_type != 1:  # PT_LOAD
            continue
        if is64:
            p_align = struct.unpack_from(endian + "Q", data, off + 48)[0]
        else:
            p_align = struct.unpack_from(endian + "I", data, off + 28)[0]
        aligns.append(p_align)
    return aligns


def zip_data_offset(zf, info):
    """Offset of a member's data inside the zip file (local header + name + extra)."""
    fp = zf.fp
    fp.seek(info.header_offset)
    hdr = fp.read(30)
    if len(hdr) < 30 or hdr[:4] != b"PK\x03\x04":
        return None
    name_len, extra_len = struct.unpack("<HH", hdr[26:30])
    return info.header_offset + 30 + name_len + extra_len


# ---------------------------------------------------------------- SDK knowledge
# Apple's list of commonly used third-party SDKs that must ship a privacy manifest and signature.
# Source: https://developer.apple.com/support/third-party-SDK-requirements/ (re-check for additions).
APPLE_LISTED_SDKS = {
    "Abseil", "AFNetworking", "Alamofire", "AppAuth", "BoringSSL", "openssl_grpc", "Capacitor", "Charts",
    "connectivity_plus", "Cordova", "device_info_plus", "DKImagePickerController", "DKPhotoGallery", "FBAEMKit",
    "FBLPromises", "FBSDKCoreKit", "FBSDKCoreKit_Basics", "FBSDKLoginKit", "FBSDKShareKit", "file_picker",
    "FirebaseABTesting", "FirebaseAuth", "FirebaseCore", "FirebaseCoreDiagnostics", "FirebaseCoreExtension",
    "FirebaseCoreInternal", "FirebaseCrashlytics", "FirebaseDynamicLinks", "FirebaseFirestore",
    "FirebaseInstallations", "FirebaseMessaging", "FirebaseRemoteConfig", "Flutter", "flutter_inappwebview",
    "flutter_local_notifications", "fluttertoast", "FMDB", "geolocator_apple", "GoogleDataTransport",
    "GoogleSignIn", "GoogleToolboxForMac", "GoogleUtilities", "grpcpp", "GTMAppAuth", "GTMSessionFetcher",
    "hermes", "image_picker_ios", "IQKeyboardManager", "IQKeyboardManagerSwift", "Kingfisher", "leveldb",
    "Lottie", "MBProgressHUD", "nanopb", "OneSignal", "OneSignalCore", "OneSignalExtension", "OneSignalOutcomes",
    "OpenSSL", "OrderedSet", "package_info", "package_info_plus", "path_provider", "path_provider_ios",
    "Promises", "Protobuf", "Reachability", "RealmSwift", "RxCocoa", "RxRelay", "RxSwift", "SDWebImage",
    "share_plus", "shared_preferences_ios", "SnapKit", "sqflite", "Starscream", "SVProgressHUD", "SwiftyGif",
    "SwiftyJSON", "Toast", "UnityFramework", "url_launcher", "url_launcher_ios", "video_player_avfoundation",
    "wakelock", "webview_flutter_wkwebview",
}

# substring (lowercase) -> (category, what it implies for disclosures)
SDK_CATEGORIES = [
    (("fullstory", "logrocket", "smartlook", "uxcam", "hotjar", "contentsquare", "microsoft-clarity", "clarity-"),
     "session-replay", "may record screens and inputs; disclose and mask sensitive fields"),
    (("play-services-ads", "google-mobile-ads", "google_mobile_ads", "googlemobileads", "fbaudiencenetwork",
      "applovin", "ironsource", "unity-ads", "unityads", "vungle", "liftoff", "chartboost", "inmobi", "mintegral",
      "pangle", "admob"), "ads", "advertising ID, device data, tracking (ATT on iOS)"),
    (("appsflyer", "adjust", "branch", "kochava", "singular", "tenjin"), "attribution",
     "device IDs and install attribution; usually tracking under ATT"),
    (("fbsdk", "facebook", "react-native-fbsdk"), "social/ads", "Meta SDK: app events and possibly tracking"),
    (("crashlytics", "sentry", "bugsnag", "instabug", "datadog", "embrace", "newrelic"), "diagnostics",
     "crash logs, device data, sometimes user identifiers"),
    (("firebase_analytics", "firebase-analytics", "firebaseanalytics", "/analytics", "amplitude", "mixpanel",
      "segment", "posthog", "heap", "appcenter", "countly", "statsig"), "analytics", "usage data and identifiers"),
    (("braze", "clevertap", "onesignal", "airship", "iterable", "customerio", "customer.io", "intercom", "leanplum",
      "firebase_messaging", "firebase-messaging", "firebasemessaging", "/messaging"), "engagement/push",
     "push tokens, identifiers, contact info"),
    (("revenuecat", "react-native-purchases", "purchases_flutter", "purchases-ios", "react-native-iap",
      "in_app_purchase", "billingclient", "billing-ktx", "expo-in-app-purchases", "cordova-plugin-purchase",
      "storekit"), "in-app purchase", "purchase history"),
    (("stripe", "paypal", "braintree", "adyen", "squareup", "square-"), "payments", "financial info"),
    (("google_maps", "react-native-maps", "mapbox", "play-services-maps", "play-services-location", "geolocator",
      "expo-location", "react-native-geolocation"), "location/maps", "precise or approximate location"),
    (("openai", "anthropic", "generative-ai", "generativeai", "@google/genai", "google_generative_ai",
      "firebase_vertexai", "firebase_ai", "vertexai", "firebaseai", "langchain", "replicate", "mistral", "groq",
      "openrouter"), "third-party AI", "user content sent to an AI provider; needs disclosure and consent"),
    (("stream-chat", "stream_chat", "streamchat", "sendbird", "twilio/conversations", "twilio-conversations",
      "gifted-chat", "flutter_chat", "cometchat", "talkjs", "pubnub"), "chat/UGC",
     "user-generated content; moderation tools required"),
    (("googlesignin", "google-signin", "google_sign_in", "fbsdkloginkit", "flutter_facebook_auth", "auth0",
      "firebaseauth", "firebase_auth", "/auth", "supabase", "amplify", "clerk", "expo-auth-session",
      "apple-authentication", "sign_in_with_apple"), "auth", "account data (email, name, identifiers)"),
]


# Framework artifacts whose names contain an SDK keyword but collect nothing themselves.
NOT_DATA_SDKS = ("com.facebook.react", "com.facebook.fresco", "com.facebook.soloader", "com.facebook.yoga",
                 "com.facebook.fbjni", "com.facebook.hermes", "com.facebook.flipper", "react-native-safe-area",
                 "@react-native-firebase/app")


def classify_sdk(name):
    low = name.lower()
    if low.startswith(NOT_DATA_SDKS):
        return []
    hits = []
    for pats, cat, implication in SDK_CATEGORIES:
        if any(p in low for p in pats):
            hits.append((cat, implication))
    return hits
