#!/usr/bin/env python3
"""Inspect a release .aab or .apk for Google Play upload and policy problems.

Pure-Python checks (always run):
  * 16 KB page size: ELF LOAD-segment alignment of every arm64-v8a / x86_64 .so
  * APK only: 16 KB zip alignment of uncompressed .so files
  * 64-bit: 32-bit native libraries without the 64-bit equivalent
  * framework detection (Flutter, React Native, Unity) and R8 mapping presence

Manifest checks (need a tool, because AAB manifests are protobuf and APK manifests are binary XML):
  * .aab: bundletool  (set --bundletool /path/bundletool-all.jar, or BUNDLETOOL env, or `bundletool` on PATH)
  * .apk: apkanalyzer (Android SDK cmdline-tools) on PATH
  Covers the MERGED manifest: targetSdk, every permission added by SDKs, foreground
  service types, debuggable, accessibility services.

Usage:
  python3 inspect_android.py app-release.aab [--bundletool bundletool-all.jar] [--json out.json]
         [--play-target-sdk 36]
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ABI64 = {"arm64-v8a", "x86_64"}
PAIR = {"armeabi-v7a": "arm64-v8a", "x86": "x86_64"}


def bundletool_cmd(explicit):
    cand = explicit or os.environ.get("BUNDLETOOL")
    if cand:
        if cand.endswith(".jar"):
            return ["java", "-jar", cand] if shutil.which("java") else None
        return [cand]
    if shutil.which("bundletool"):
        return ["bundletool"]
    return None


def dump_manifest(path, is_aab, bt):
    """Return (xml_text, how) or (None, reason)."""
    try:
        if is_aab:
            cmd = bundletool_cmd(bt)
            if not cmd:
                return None, "bundletool not found (pass --bundletool, set BUNDLETOOL, or put it on PATH)"
            out = subprocess.run(cmd + ["dump", "manifest", f"--bundle={path}"], capture_output=True, text=True, timeout=180)
            if out.returncode != 0:
                return None, "bundletool failed: " + (out.stderr or out.stdout).strip()[:300]
            return out.stdout, "bundletool dump manifest"
        if shutil.which("apkanalyzer"):
            out = subprocess.run(["apkanalyzer", "manifest", "print", path], capture_output=True, text=True, timeout=180)
            if out.returncode == 0:
                return out.stdout, "apkanalyzer manifest print"
            return None, "apkanalyzer failed: " + (out.stderr or out.stdout).strip()[:300]
        return None, "apkanalyzer not found (install Android SDK cmdline-tools), or inspect the AAB with bundletool instead"
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"manifest tool error: {e}"


def analyze_manifest_xml(xml_text, where, target_sdk):
    xml_text = xml_text[xml_text.find("<"):] if "<" in xml_text else xml_text
    root = ET.fromstring(xml_text)
    found, facts = C.analyze_android_manifest(root, where, merged=True)
    threshold, kind = C.play_target_threshold(facts["features"], target_sdk)
    ts = facts.get("targetSdk")
    if ts and str(ts).isdigit() and int(ts) < threshold:
        found.append(C.finding("AAB-TARGET-SDK", "blocker", "android", "Play target API level requirement",
                               f"targetSdkVersion {ts} is below {threshold} ({kind})",
                               fix=f"Set targetSdk to {threshold}+.", confidence="certain"))
    return found, facts


def native_checks(zf, is_aab):
    F, facts = [], {}
    libs = {}
    for info in zf.infolist():
        m = re.match(r"(?:[^/]+/)?lib/([^/]+)/([^/]+\.so)$", info.filename) if is_aab else \
            re.match(r"lib/([^/]+)/([^/]+\.so)$", info.filename)
        if m:
            libs.setdefault(m.group(1), []).append((m.group(2), info))
    facts["abis"] = sorted(libs)
    names = {n for v in libs.values() for n, _ in v}
    fw = []
    if "libflutter.so" in names:
        fw.append("Flutter")
    if names & {"libhermes.so", "libreactnativejni.so", "libreactnative.so", "libjsc.so"}:
        fw.append("React Native")
    if names & {"libunity.so", "libil2cpp.so"}:
        fw.append("Unity")
    facts["frameworks"] = fw

    for abi32, abi64 in PAIR.items():
        if abi32 in libs:
            missing = sorted({n for n, _ in libs[abi32]} - {n for n, _ in libs.get(abi64, [])})
            if missing:
                F.append(C.finding(f"NATIVE-64BIT-{abi64}", "blocker", "android", "Play 64-bit requirement",
                                   f"{abi32} libraries without {abi64} equivalents", evidence=missing[:10],
                                   fix=f"Build {abi64} versions of these libraries.", confidence="certain"))
    bad_elf, bad_zip, checked = [], [], 0
    for abi in ABI64 & set(libs):
        for name, info in libs[abi]:
            data = zf.read(info.filename)
            aligns = C.elf_load_alignments(data)
            checked += 1
            if aligns and min(aligns) < C.PAGE_16K:
                bad_elf.append(f"{abi}/{name}: LOAD align {min(aligns)}")
            if not is_aab and info.compress_type == zipfile.ZIP_STORED:
                off = C.zip_data_offset(zf, info)
                if off is not None and off % C.PAGE_16K:
                    bad_zip.append(f"{abi}/{name}: data offset {off} (not a multiple of 16384)")
    facts["native_libs_checked"] = checked
    if bad_elf:
        F.append(C.finding("NATIVE-16KB-ELF", "blocker", "android", "Play 16 KB page size requirement",
                           "Native libraries with LOAD segments aligned below 16 KB", evidence=bad_elf[:15],
                           detail="Apps targeting Android 15+ must support 16 KB pages (since 2025-11-01).",
                           fix="Rebuild with NDK r28+ or -Wl,-z,max-page-size=16384; update third-party SDKs that ship these libraries.",
                           confidence="certain"))
    if bad_zip:
        F.append(C.finding("NATIVE-16KB-ZIP", "blocker", "android", "Play 16 KB page size requirement",
                           "Uncompressed native libraries not 16 KB zip-aligned", evidence=bad_zip[:15],
                           fix="Use AGP 8.5.1+ (or zipalign -P 16) when packaging.", confidence="certain"))
    if checked and not bad_elf and not bad_zip:
        F.append(C.finding("NATIVE-16KB-OK", "info", "android", "Play 16 KB page size requirement",
                           f"{checked} 64-bit native libraries checked: 16 KB aligned", confidence="certain"))
    return F, facts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("artifact")
    ap.add_argument("--bundletool")
    ap.add_argument("--json")
    ap.add_argument("--play-target-sdk", type=int, default=C.PLAY_TARGET_SDK)
    ap.add_argument("--manifest-xml", help="analyze this already-dumped manifest XML instead of running a tool")
    args = ap.parse_args()

    zf = zipfile.ZipFile(args.artifact)
    names = set(zf.namelist())
    is_aab = "BundleConfig.pb" in names or any(n.startswith("base/manifest/") for n in names)
    F, facts = [], {"type": "aab" if is_aab else "apk"}

    if args.manifest_xml:
        with open(args.manifest_xml, encoding="utf-8") as fh:
            xml_text, how = fh.read(), f"file {args.manifest_xml}"
    else:
        xml_text, how = dump_manifest(args.artifact, is_aab, args.bundletool)
    if xml_text:
        try:
            found, mf = analyze_manifest_xml(xml_text, "merged manifest", args.play_target_sdk)
            F += found
            facts["manifest"] = {k: mf[k] for k in ("package", "versionCode", "versionName", "targetSdk", "minSdk",
                                                     "permissions", "fgs_types")}
            facts["manifest_source"] = how
        except ET.ParseError as e:
            facts["manifest_source"] = f"could not parse manifest output ({e})"
    else:
        facts["manifest_source"] = how
        F.append(C.finding("MANIFEST-NOT-CHECKED", "info", "android", "Tooling",
                           "Merged manifest not inspected: " + how,
                           detail="targetSdk, SDK-added permissions and foreground service types are unverified for this build.",
                           fix="Install bundletool (github.com/google/bundletool releases) and rerun with --bundletool.",
                           confidence="certain"))

    nf, nfacts = native_checks(zf, is_aab)
    F += nf
    facts.update(nfacts)
    if is_aab:
        facts["r8_mapping"] = any("proguard.map" in n for n in names)
        if not facts["r8_mapping"]:
            F.append(C.finding("AAB-NO-R8", "low", "android", "Play app quality thresholds (from 2027-02-15)",
                               "No R8/ProGuard mapping in the bundle: code shrinking may be off",
                               detail="Play introduces DEX optimization thresholds on 2027-02-15.",
                               fix="Enable minifyEnabled / isMinifyEnabled for release builds.", confidence="likely"))
    else:
        F.append(C.finding("APK-NOT-AAB", "info", "android", "Play upload format",
                           "This is an APK: new Play apps must be uploaded as an Android App Bundle (.aab)",
                           confidence="certain"))

    C.print_report(f"inspect_android: {os.path.basename(args.artifact)}", F,
                   extra={"type": facts["type"], "manifest": facts.get("manifest_source"),
                          "abis": facts.get("abis"), "frameworks": facts.get("frameworks")})
    if args.json:
        C.write_json(args.json, {"tool": "inspect_android", "baseline": C.BASELINE_DATE, "facts": facts,
                                 "findings": C.sort_findings(F)})
        print(f"\nJSON written to {args.json}")


if __name__ == "__main__":
    main()
