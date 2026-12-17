# App Store Preflight

Reviews a mobile app before you submit it to the Apple App Store or Google Play, and tells you what's likely to get it rejected and how to fix it.

Works with native iOS (Swift/Objective-C), native Android (Kotlin/Java), React Native, Expo, Flutter, Capacitor and Cordova projects, and with built `.ipa`, `.aab` and `.apk` files.

## What it does

1. **Refreshes the rules.** Fetches Apple's Upcoming Requirements and App Review Guidelines, and Google Play's target API and policy timeline pages, and compares them with the plugin's dated baseline. Changed rules win, and the report says what changed.
2. **Runs automated checks** on whatever you give it:
   - **Project source:** deployment and target SDK levels, iOS purpose strings, privacy manifests, Android restricted permissions and foreground services, account deletion, Sign in with Apple, App Tracking Transparency, Restore Purchases, subscription disclosures, chat moderation, third-party AI data sharing, placeholder text, staging endpoints, other-platform mentions, embedded secrets, 16 KB native-library readiness, fastlane store metadata, and an SDK data inventory.
   - **.ipa:** SDK and Xcode used, minimum iOS, signing profile, purpose strings, background modes, privacy manifests in the app, frameworks and bundles, required-reason API symbols, and Apple-listed SDKs missing manifests.
   - **.aab / .apk:** 16 KB ELF and zip alignment, 64-bit coverage, R8, and (with bundletool or apkanalyzer) the merged manifest: targetSdk, every SDK-added permission, foreground service types, debuggable.
   - **URLs:** privacy, support, terms and account-deletion pages load without a sign-in wall.
3. **Reviews the judgment calls** the scripts can't make: listing accuracy, privacy label and Data safety versus what the app collects, payments per storefront, reviewer access, minimum functionality, age rating, UGC and kids rules.
4. **Writes a report** with a verdict (Not ready / Ready with risks / Ready), blockers and high risks with evidence and fixes, what it couldn't verify, a checklist, a data inventory, upcoming rule changes, and the rules snapshot it used.

It only reviews: it doesn't submit builds, change App Store Connect or Play Console settings, or edit your code unless you ask.

## Install

In a Claude Code session:

```
/plugin install app-store-preflight --marketplace benchi/claude-code-plugins
```

Or from a shell:

```bash
claude plugin marketplace add benchi/claude-code-plugins
claude plugin install app-store-preflight@benchi-code-plugins
```

## Usage

Ask in plain language, pointing at what you have:

- "Preflight my app before we submit": from the repo root
- "Here's the IPA we exported for the App Store. Anything that'll bounce?"
- "Check app-release.aab before I upload it to Play Console"
- "We got rejected under 5.1.1(v); review the rest of the app before we resubmit"

The more you provide (source, release builds, store listing or `fastlane/metadata`, privacy label and Data safety answers, review notes), the less ends up under "Not verified".

## Requirements

- **Python 3.8+** for the bundled scripts (standard library only).
- **Optional:** [bundletool](https://github.com/google/bundletool/releases) (and Java) to read the merged manifest of an `.aab`, or `apkanalyzer` from the Android SDK for an `.apk`. Without them, the native-library checks still run and the skill tells you the one command to run.
- **Web access** for the rules refresh and the URL checks. Without it, the review uses the dated baseline and says so.
- Recommended alongside it: Xcode Organizer → **Validate App**, for signing, icons and entitlements the scripts can't check.

## What's inside

```
skills/app-store-preflight/
  SKILL.md                      workflow
  references/pitfalls.md        ~40 rejection pitfalls with validate/avoid steps, checklist, reviewer-notes template
  references/live-sources.md    official pages to refresh each run, baseline values, script flags
  references/report-template.md report layout, severity and verdict rules
  scripts/scan_project.py       project scan
  scripts/inspect_ipa.py        .ipa checks
  scripts/inspect_android.py    .aab/.apk checks
  scripts/check_urls.py         store URL checks
  scripts/common.py             shared rules and baseline values
  evals/                        test cases with fixture apps (React Native repo, .ipa, .aab)
```

The rule baseline is dated **2026-12-16**. Each run checks the live sources, so a stale baseline shows up in the report's "Reference updates" section; update `references/` and `scripts/common.py` from there and bump the plugin version.

## Tests

`skills/app-store-preflight/evals/` has three cases, each with planted problems and graded statements: a React Native repo, an `.ipa`, and an `.aab` with a bundletool-format manifest. With Claude Code, run them from the skill directory:

```bash
cd skills/app-store-preflight
claude plugin eval . --allow-tools Write,Edit,Bash,WebFetch --scaffold
```

The fixtures include a fake API key (`sk-proj-FAKE0…`) on purpose, to test secret detection.

## Limitations

- Script findings are leads with a confidence level; the skill confirms anything serious in the code or build before calling it a blocker.
- No review guarantees approval: reviewers use judgment.
- Legal questions (licensing, US state age-assurance laws, export compliance) are flagged for counsel, not decided.
