# App Store & Google Play Rejection Pitfalls: How to Validate and Avoid Them

A field guide to the most common reasons iOS and Android apps get rejected, each paired with a way to **validate** (catch it before review) and a way to **avoid** it (design it out).

> **Baseline as of 16 December 2026**, checked against Apple's and Google's own documentation where possible (see [Sources](#sources)).
> This is the preflight skill's knowledge base. It is a dated snapshot: when the live sources in `live-sources.md` say something different, the live sources win, and the report should note the difference.
> Jump to a pitfall with grep, e.g. `grep -n "^#### D6" pitfalls.md`, then read that entry.

---

## Contents

1. [What the data says](#1-what-the-data-says)
2. [Top 12 pitfalls at a glance](#2-top-12-pitfalls-at-a-glance)
3. [Hard gates: requirements enforced at upload or submission](#3-hard-gates-requirements-enforced-at-upload-or-submission)
4. [Pitfall catalog](#4-pitfall-catalog)
   - [A. Completeness and stability](#a-completeness-and-stability)
   - [B. Reviewer access](#b-reviewer-access)
   - [C. Store listing and metadata](#c-store-listing-and-metadata)
   - [D. Privacy and user data](#d-privacy-and-user-data)
   - [E. Sensitive permissions and background work](#e-sensitive-permissions-and-background-work)
   - [F. Payments, subscriptions and regulated services](#f-payments-subscriptions-and-regulated-services)
   - [G. Design, minimum functionality and spam](#g-design-minimum-functionality-and-spam)
   - [H. Safety, user-generated content, kids and age ratings](#h-safety-user-generated-content-kids-and-age-ratings)
   - [I. Account and process pitfalls](#i-account-and-process-pitfalls)
5. [Pre-submission checklist](#5-pre-submission-checklist)
6. [Automated checks you can script](#6-automated-checks-you-can-script)
7. [Reviewer notes template](#7-reviewer-notes-template)
8. [If you get rejected](#8-if-you-get-rejected)
9. [Upcoming changes to plan for](#9-upcoming-changes-to-plan-for)
10. [Sources](#sources)

---

## 1. What the data says

**Apple (2025 App Store Transparency Report)**

| Metric | 2025 |
|---|---|
| Submissions reviewed | 9,100,620 |
| Submissions rejected | 2,093,244 (≈23%) |
| Rejections citing **Performance** (crashes, bugs, incomplete apps, metadata) | 1,354,418 |
| Rejections citing **Legal** (privacy, data, IP) | 495,673 |
| Rejections citing **Design** (copycats, minimum functionality, spam) | 415,532 |
| Rejections citing **Business** (payments, IAP) | 283,820 |
| Rejections citing **Safety** (objectionable content, UGC, kids) | 151,159 |
| Approved after an initial rejection | 387,087 |

One submission can cite several guidelines, so the categories add up to more than the total. Apple also says that **over 40% of unresolved review issues relate to guideline 2.1, App Completeness**: crashes, placeholder content, incomplete information.

**Google Play (2025 ecosystem safety report)**

- 1.75 million policy-violating apps were prevented from being published.
- 255,000+ apps were blocked from getting excessive access to sensitive user data.
- 80,000+ developer accounts were banned.
- Google runs more than 10,000 safety checks on every app it publishes, and rechecks apps after publication.
- Google's own guidance warns that **repeated rejections can lead to account suspension**, so resubmitting blindly is risky.

Google doesn't publish a rejection breakdown by policy, but its help pages, policy updates and pre-review checks point to the same hot spots: broken functionality, reviewer access, metadata, Data safety mismatches and restricted permissions.

**The takeaway:** most rejections aren't about obscure rules. They come from unfinished apps, reviewers who can't get in, disclosures that don't match what the app (and its SDKs) actually do, and permissions or payments that break well-documented rules.

---

## 2. Top 12 pitfalls at a glance

| # | Pitfall | Store | Fastest check |
|---|---|---|---|
| 1 | Crash, freeze or dead-end flow on the reviewer's device | Both | Fresh install on the latest OS, on a clean account, on iPad as well (iOS) |
| 2 | Reviewer can't sign in (no demo account, 2FA, expired password, region lock, backend down) | Both | Have someone outside the team use only the reviewer notes |
| 3 | Placeholder content, "coming soon", test data, broken links | Both | Grep for placeholders; curl every store URL |
| 4 | Privacy label or Data safety form doesn't match what the app and its SDKs do | Both | Diff your SDK list and network traffic against the form |
| 5 | Missing or vague permission purpose strings; forcing permissions | Both | `plutil` the Info.plist; walk through every "deny" path |
| 6 | No in-app account deletion (plus a web link on Play) | Both | Create an account, then delete it in the app |
| 7 | Digital goods sold outside IAP or Play Billing (outside the US exceptions) | Both | Map every purchase path to the allowed mechanism for each storefront |
| 8 | Subscription paywall missing price, period, terms or Restore | Both | Screenshot the paywall and check it against the store rules |
| 9 | Web wrapper, template or near-duplicate app | Both | Ask: what does this app do that the website or competitors don't? |
| 10 | Restricted Android permission without a declaration (photos, storage, all packages, background location, foreground service types) | Play | `bundletool dump manifest` and review merged permissions |
| 11 | Outdated SDK or target: Xcode 26 / iOS 26 SDK; targetSdk 36; 16 KB pages | Both | Inspect the built artifact, not the project settings |
| 12 | User-generated content with no filter, report, block or contact | Both | Try to report and block another user in the app |

---

## 3. Hard gates: requirements enforced at upload or submission

These aren't judgment calls. Miss them and the upload is refused, the build can't be submitted, or updates are blocked.

### Apple

| Requirement | In force since | Notes |
|---|---|---|
| Built with **Xcode 26+ and the iOS/iPadOS/tvOS/visionOS/watchOS 26 SDK** | 28 Apr 2026 | Check the built `DTSDKName` and `DTXcode` values, not just the Xcode you have installed |
| iOS/iPadOS apps must **target iOS 13 or later** | 9 Sep 2026 | Minimum deployment target |
| **Updated age-rating questionnaire** answered (new 13+, 16+, 18+ tiers) | 31 Jan 2026 | Unanswered questions block update submissions |
| **Privacy manifest with approved reasons** for required-reason APIs, including those used by third-party SDKs | 1 May 2024 | Error `ITMS-91053: Missing API declaration` |
| **EU trader status** (Digital Services Act) for apps distributed in the EU | 17 Feb 2025 | Apps without verified trader status are removed from the EU storefront |
| **In-app account deletion** if the app supports account creation (5.1.1(v)) | 30 Jun 2022 | |
| **App Tracking Transparency** prompt before tracking or reading the IDFA | iOS 14.5 (2021) | |
| App privacy details ("nutrition label") in App Store Connect, including third-party SDK practices | Dec 2020 | |

### Google Play

| Requirement | In force since | Notes |
|---|---|---|
| New apps and updates **target Android 16 (API 36)** | 31 Aug 2026 (the extension option ran to 1 Nov 2026) | Wear OS and Automotive OS: API 35. Android TV and XR: API 34. Existing apps below API 35 stop being offered to new users on newer devices |
| **16 KB memory page size** support for apps targeting Android 15+ | 1 Nov 2025 | Only matters if you ship native `.so` code, directly or through an SDK |
| **Closed test with 12+ testers opted in for 14 continuous days** before production access | Personal accounts created after 13 Nov 2023 | Organization accounts are exempt |
| **Account deletion**: an in-app path and a web link, plus the deletion questions in the Data safety form | 2023–2024 | |
| **Data safety form** complete and accurate, including SDK behavior | Ongoing | |
| **Content rating** questionnaire completed. Unrated apps aren't allowed | Clarified Jul 2026 | |
| **Foreground service type declarations** (manifest and Play Console, with a demo video) | Apps targeting Android 14+ | |
| **Photo and Video Permissions** declaration, or removal of `READ_MEDIA_IMAGES`/`READ_MEDIA_VIDEO` | Jan 2025 | |
| Any other App content declarations that apply (Advertising ID, financial features, health, news, government) | Varies | Play Console lists the ones that are outstanding for your app |
| **Trader status** declared in Play Console | Nov 2026 | |

---

## 4. Pitfall catalog

Each entry lists the rule it breaks, **why** reviewers reject it, how to **validate** before submission, and how to **avoid** it by design.

### A. Completeness and stability

#### A1. Crashes, freezes, ANRs and dead ends
- **Rule:** Apple 2.1 App Completeness · Play *Broken Functionality*
- **Why it fails:** Reviewers install a fresh build on a current device and OS. An app that crashes, hangs, shows a blank screen, or has a button that goes nowhere is treated as unfinished. Apple tests iPhone apps on iPad too, and expects apps to work on an IPv6-only network.
- **Validate:**
  - Fresh install (no cached data, no dev flags) on the **latest OS release** and the oldest OS you support.
  - iOS: run on an iPad even if you target iPhone only. Test on an IPv6-only network (macOS Internet Sharing can create a NAT64 network).
  - Android: check the **pre-launch report** (it runs automatically on Firebase Test Lab devices when you upload to a testing track) and **Android vitals** for crash and ANR rates.
  - Exercise airplane mode, slow networks (Network Link Conditioner on iOS, emulator network throttling on Android), permission denials, rotation, background/foreground, and a low-storage device.
- **Avoid:**
  - Ship release builds through **TestFlight** and **internal or closed testing** before production.
  - Handle every error state with a visible message and a way back.
  - Gate unfinished features with server-side flags that are **off and invisible** in the review build.

#### A2. Placeholder content, test data, "coming soon"
- **Rule:** Apple 2.1 · Play *Limited Functionality and Content* / *Broken Functionality*
- **Why it fails:** Lorem ipsum, stock "Test User" data, empty lists, or tabs labelled "coming soon" signal an incomplete app.
- **Validate:** Grep source and resources for placeholder strings (see [section 6](#6-automated-checks-you-can-script)). Walk every screen with a brand-new account, because your own account has months of realistic data and hides empty states.
- **Avoid:** Design real empty states ("No saved items yet: tap + to add one"). Seed the demo account with realistic content. Remove unfinished tabs rather than labelling them.

#### A3. Broken links and missing support or privacy URLs
- **Rule:** Apple 2.1 and 5.1 · Play User Data policy and pre-review checks (broken privacy policy links are a common catch)
- **Why it fails:** Every app needs a working **support URL with current contact information** and a **privacy policy link**, both in the store listing and inside the app.
- **Validate:** `curl` every URL in the store listing, in-app settings, paywall (Terms/EULA, privacy) and account-deletion page. Each should return 200 without a login wall.
- **Avoid:** Host legal pages on a stable domain you control. Add a link checker to CI.

#### A4. Backend not live or not reachable from the reviewer's region
- **Rule:** Apple *Before You Submit* and 2.1 · Play *Broken Functionality*
- **Why it fails:** Review happens on Apple's or Google's schedule, from their locations. A staging server that sleeps, an IP allowlist, a region block, or a feature flag pointing at a dev backend makes the app look broken.
- **Validate:** Point the review build at production. Test through a VPN from the US and another region. Monitor backend uptime during the review window.
- **Avoid:** No geo-blocking or IP allowlists on endpoints the reviewer touches. If content is legitimately region-limited, say so in the notes and provide a way in.

#### A5. In-app purchases the reviewer can't find or complete
- **Rule:** Apple 2.1(b) · Play Payments policy and *Broken Functionality*
- **Why it fails:** Reviewers must be able to see and buy (in sandbox) every IAP item submitted. Hidden paywalls, A/B tests that hide the paywall, or products not attached to the submission cause rejections.
- **Validate:** Buy every product in the sandbox or with a license tester. Confirm the products are submitted alongside the build (Apple) and active (Play).
- **Avoid:** In the review notes, say exactly where each purchase lives ("Settings → Upgrade"). Disable paywall experiments for the reviewer account.

---

### B. Reviewer access

#### B1. No demo account, or a demo account that doesn't work
- **Rule:** Apple 2.1 "Information Needed" (one of the most common holds) · Play *App access* requirements
- **Why it fails:** If the reviewer can't sign in, they can't review the app.
- **Play's specific requirements:** credentials must work **at all times, be reusable, be valid from any location**, **bypass 2-step verification and one-time passwords**, and be provided **in English**.
- **Validate:** Give the reviewer notes to someone outside the team. They should reach every gated feature using **only** what's in the notes, on a fresh install.
- **Avoid:**
  - Create a permanent review account with realistic data, a non-expiring password and **no 2FA or OTP**, or a documented static code.
  - Exclude it from password-rotation jobs, fraud rules and inactivity purges.
  - If the app needs hardware, an invite code, a membership or a specific location, supply it (or a demo video) and explain it in the notes.
  - Apple: a built-in demo mode in place of a demo account needs Apple's prior approval.

#### B2. Non-obvious features left unexplained
- **Rule:** Apple *Before You Submit* · Play app access instructions
- **Why it fails:** Reviewers spend limited time with each app. Features behind gestures, QR scans, Bluetooth devices, or specific account states get missed and marked as missing or broken.
- **Validate:** Can a stranger find every feature in your store listing within 5 minutes using the notes alone?
- **Avoid:** Use the [reviewer notes template](#7-reviewer-notes-template). Attach a short screen recording for anything hardware- or location-dependent.

---

### C. Store listing and metadata

#### C1. Screenshots or descriptions that don't match the app
- **Rule:** Apple 2.3, 2.3.3 · Play *Metadata*, *Deceptive Behavior*
- **Why it fails:** Screenshots must show the app in use (not just a splash screen, login page or title art). Every feature in the listing must exist in the build. Play explicitly rejects apps where a listed feature isn't present.
- **Validate:** For every claim and screenshot in the listing, find it in the current build. Re-capture screenshots for every release that changes the UI.
- **Avoid:** Generate screenshots from the real build (fastlane `snapshot`/`screengrab` or UI tests). Keep marketing copy in the repo and review it alongside code changes.

#### C2. Keyword stuffing, trademarks, competitor names, promo claims
- **Rule:** Apple 2.3.7 (name of 30 characters or fewer, no trademarks, popular app names or pricing in metadata) · Play *Metadata* (title of 30 characters or fewer; no emojis, emoticons or repeated special characters in the title, icon or developer name; no store-ranking, price or promotional claims such as "#1", "Best" or "Free" there; no misleading icon symbols like fake notification dots)
- **Validate:** Read the title, subtitle, keywords, icon and developer name aloud. Anything that isn't simply describing the app is a risk.
- **Avoid:** Describe what the app does. Put promotions in the description or promotional text, never in the title or icon.

#### C3. Mentioning other platforms
- **Rule:** Apple 2.3.10
- **Why it fails:** Android names, Play badges, Android-styled screenshots, or "also on Google Play" text in an iOS app or listing, including text delivered by server-driven content or a shared cross-platform codebase.
- **Validate:** Grep the iOS bundle and remote config for "Android", "Google Play" and "Play Store". Look at the iOS screenshots for Android status bars.
- **Avoid:** Make store badges and links platform-aware at runtime and in the CMS.

#### C4. Impersonation and unlicensed IP
- **Rule:** Apple 4.1, 5.2 · Play *Impersonation*, *Intellectual Property*
- **Why it fails:** Calling an app "official" without authorization, using another brand's logo, or streaming or downloading third-party content without rights.
- **Validate:** List every third-party brand, logo, character, font, music track and data feed in the app and listing. Do you have written permission for each?
- **Avoid:** Attach the authorization documents to the submission (Apple asks for this explicitly) and mention them in the notes.

#### C5. Hidden or undocumented functionality
- **Rule:** Apple 2.3.1 · Play *Deceptive Behavior* (including manipulating the review process, clarified Oct 2026)
- **Why it fails:** Behaving differently for reviewers (cloaking), hidden features unlocked remotely, or switching functionality after approval can lead to removal and account termination, not just rejection.
- **Avoid:** Never geo-fence or detect reviewers. Server-driven changes must stay within the reviewed purpose of the app.

---

### D. Privacy and user data

The **Legal** category was Apple's second-largest rejection bucket in 2025. On Play, Data safety and permission issues are what its pre-review checks target.

#### D1. Missing or inadequate privacy policy
- **Rule:** Apple 5.1.1(i) · Play User Data policy
- **Requirements (Apple):** the policy must say what data is collected, how, and every use of it. It must confirm that third parties receiving the data give equal protection, explain retention and deletion, and say how users revoke consent or request deletion. It must be linked both in the store listing and in the app.
- **Validate:** Check your policy against each of those points. Confirm it's reachable from inside the app without signing in.
- **Avoid:** Generate the policy from a maintained **data inventory** (see D2) rather than a generic template.

#### D2. Privacy labels or Data safety form don't match reality
- **Rule:** Apple App Privacy details · Play Data safety section (must cover SDK behavior and be consistent with the privacy policy)
- **Why it fails:** An analytics, ads, crash-reporting or attribution SDK collects data you didn't declare (for example, the advertising ID through AdMob, or location through a maps SDK).
- **Validate:**
  - Keep a data inventory: every SDK, what it collects, why, and whether it's shared or used for tracking.
  - Proxy a review build (Charles, mitmproxy, Proxyman) and list every domain and payload.
  - Xcode Organizer → **Generate Privacy Report** aggregates the privacy manifests of your app and its SDKs.
  - Compare the merged Android manifest permissions with the Data safety answers.
- **Avoid:** Make "update the data inventory and both store forms" part of the definition of done for adding or upgrading any SDK.

#### D3. Missing privacy manifest or required-reason API declarations (iOS)
- **Rule:** Apple upload requirement since May 2024
- **Why it fails:** Code that calls APIs in the required-reason categories (user defaults, file timestamps, system boot time, disk space, active keyboards) must declare an approved reason in `PrivacyInfo.xcprivacy`. Common third-party SDKs must ship their own manifests too. Typical errors are `ITMS-91053` (missing API declaration) and `ITMS-91061` (missing privacy manifest for a listed SDK).
- **Validate:** `find` every `PrivacyInfo.xcprivacy` in the built `.ipa`. Grep your own code for required-reason APIs (see [section 6](#6-automated-checks-you-can-script)). Read the warning email App Store Connect sends after each upload, because these warnings become rejections.
- **Avoid:** Update SDKs to versions that ship manifests. Static frameworks may need their declarations in the app's manifest, because the API symbols end up in your binary.

#### D4. Permission requests: vague purpose strings, no context, or forced consent
- **Rule:** Apple 5.1.1(ii)–(iv), 5.1.2(i) · Play User Data policy (*prominent disclosure* immediately before the runtime request) and *Permissions* policy
- **Why it fails:**
  - iOS purpose strings like "We need your location" don't say what the data is used for. A missing string causes `ITMS-90683` or a crash.
  - Apps may not **require** push notifications, location or tracking to use the app (or to earn rewards), and must offer an alternative path when a permission is declined.
  - Android apps must show an in-app disclosure, explaining what data and why, before the system dialog for sensitive data.
- **Validate:** List every `*UsageDescription` key and read each as a user would. Deny every permission and confirm the app still works for features that don't need it.
- **Avoid:** Ask in context, at the moment the feature needs it. Prefer pickers (PHPicker, the Android Photo Picker, the Contact Picker, the share sheet) that need no permission at all.

#### D5. Tracking without ATT, or ad ID without declaration
- **Rule:** Apple 5.1.2 and App Tracking Transparency · Play Advertising ID declaration (apps targeting Android 13+ using `AD_ID`)
- **Validate:** Search for IDFA or `AdSupport` usage and attribution SDKs. Confirm the ATT prompt appears before any tracking call and that the app respects "Ask App Not to Track". On Android, check for the `com.google.android.gms.permission.AD_ID` permission against your declaration.
- **Avoid:** Initialize ads and attribution SDKs only after ATT consent. Configure SDKs to not track when consent is denied.

#### D6. No account deletion
- **Rule:** Apple 5.1.1(v) · Play account deletion requirement
- **Requirements:**
  - Apple: deletion must be **initiated inside the app**, not just "email us".
  - Play: an **in-app path and a web link** (so users can delete without reinstalling), and deleting the account must delete its associated data. The web link goes in the Data safety form.
- **Validate:** Create an account, delete it in the app, and confirm the data is gone from your backend. Open the web deletion link in a private browser window.
- **Avoid:** Build deletion when you build sign-up. Document any legally required retention in the privacy policy.

#### D7. Forcing sign-in, or social login without an equivalent option
- **Rule:** Apple 5.1.1(v) (don't require sign-in unless the app has significant account-based features) · Apple 4.8 Login Services
- **4.8 in short:** if a third-party or social login is the primary login, also offer an option that limits data collection to name and email, lets users keep their email private, and doesn't collect ad-interaction data without consent. Sign in with Apple satisfies this. Listed exceptions apply (for example, enterprise or education logins, and the company's own account system).
- **Avoid:** Let users browse before signing in when the core value doesn't need an account.

#### D8. Sending personal data to third-party AI without disclosure and consent
- **Rule:** Apple 5.1.2(i) (explicitly names third-party AI since Nov 2025) · Play User Data policy (clarified Jul 2026 to cover third-party AI integrations, including limited use, disclosure and consent)
- **Why it fails:** Piping user text, photos, contacts or health data to an external model API without telling users and getting explicit permission.
- **Validate:** List every call to an external LLM or vision API and what personal data goes into the prompt. Is there an explicit, in-context consent screen before the first call? Is it in the privacy policy and in both store forms?
- **Avoid:** Add a consent step naming the provider and the data. Minimize or redact personal data in prompts. Offer a non-AI path where possible.

---

### E. Sensitive permissions and background work

Mostly a Google Play issue: several Android permissions need a **Play Console declaration** and are rejected if the core use case doesn't justify them. Many are pulled in silently by **SDK manifest merging**.

| Permission or feature | What Play expects | Privacy-friendly alternative |
|---|---|---|
| `READ_MEDIA_IMAGES`, `READ_MEDIA_VIDEO` | Only apps whose **core function** needs broad photo access (galleries, backup, editors), with a declaration | Android Photo Picker |
| `MANAGE_EXTERNAL_STORAGE` (all files access) | File managers, backup, antivirus, document management, with a declaration explaining why SAF/MediaStore isn't enough | Storage Access Framework, MediaStore |
| `QUERY_ALL_PACKAGES` | Only when the core function needs to see all installed apps | `<queries>` element for specific packages |
| `ACCESS_BACKGROUND_LOCATION` | Declaration, **video demo** and prominent in-app disclosure | Foreground-only location |
| `ACCESS_FINE_LOCATION` (from 27 Jan 2027 for API 37+) | Declaration if the location button or coarse location isn't enough | Android **location button** for one-time requests |
| `READ_CONTACTS` (from 27 Jan 2027) | Only apps that can't function without broad access | **Android Contact Picker** or the share sheet |
| SMS and Call Log permissions | Default handler or an approved exception only. Phone-call verification via `READ_CALL_LOG` is no longer allowed from 27 Jan 2027 | SMS Retriever API, SMS User Consent API |
| Foreground service types (apps targeting Android 14+) | Declare each type in the manifest **and** Play Console, with a description, user impact and demo video. Geofencing is no longer an approved use from 27 Jan 2027 | WorkManager, user-initiated data transfer jobs, Geofence API |
| `USE_FULL_SCREEN_INTENT` | Granted by default only to calling and alarm apps (Android 14+) | Regular high-priority notifications |
| Accessibility Service API | Must be for genuine accessibility use, with disclosure and the correct `isAccessibilityTool` flag | — |

- **Why it fails:** Declaring a restricted permission you don't use, or justifying it with a non-core feature ("users can pick a profile photo" doesn't justify `READ_MEDIA_IMAGES`).
- **Validate:**
  - Dump the **merged** manifest from the final AAB (`bundletool dump manifest`) and review every `uses-permission`. The pre-launch report and Play Console's pre-review checks flag many of these too.
  - **Play Policy Insights** in Android Studio flags policy issues while you code.
  - iOS analogue: every `UIBackgroundModes` entry must be used for its intended purpose (Apple 2.5.4). Remove unused entitlements.
- **Avoid:** Remove unwanted merged permissions with `tools:node="remove"` (the manifest needs `xmlns:tools="http://schemas.android.com/tools"`), and use pickers and narrowly scoped APIs by default.

```xml
<uses-permission android:name="android.permission.READ_MEDIA_IMAGES" tools:node="remove" />
<uses-permission android:name="android.permission.READ_MEDIA_VIDEO"  tools:node="remove" />
```

---

### F. Payments, subscriptions and regulated services

#### F1. Selling digital goods outside the required billing system
- **Rule:** Apple 3.1.1 (IAP for unlocking features or content; no license keys, QR codes or crypto as unlock mechanisms) · Play Payments policy
- **Current exceptions:**
  - **Apple, US storefront:** external purchase buttons and links are allowed without an entitlement. Elsewhere, links to other purchase methods need the relevant entitlement in the regions that permit it. Guideline 3.1.3 lists exempt categories (reader apps, multiplatform services, physical goods, person-to-person services, and others).
  - **Google Play, US users:** after the Epic v. Google injunction, developers can link out or offer alternative billing, **but only by enrolling in Google's external content links or alternative billing programs** (launched 9 Dec 2025, with transaction reporting and service fees announced since). Outside the US, steering users to other payment methods still violates the policy unless a regional program allows it.
- **Validate:** Map every purchase path in the app (including web views and server-driven banners) to the storefront and the allowed mechanism. Test with a non-US store account.
- **Avoid:** Make purchase UI storefront-aware at runtime (Apple: `Storefront.current`, Play: the billing country from Play Billing), not just locale-aware.

#### F2. Subscription paywall missing required disclosures
- **Rule:** Apple 3.1.2 (minimum 7-day periods, ongoing value, clearly describe what the user gets before they subscribe, seamless upgrades and downgrades) · Play Subscriptions policy (from 27 Jan 2027, eligibility-based discounts such as student plans need extra disclosures)
- **Common miss:** no visible price per period, trial terms buried, no **Terms of Use (EULA)** and **privacy policy** links on the paywall, a "Continue" button that hides that it's a subscription, or no close button.
- **Validate:** Screenshot each paywall variant. Can a user see the price, billing period, trial length and what happens after the trial, plus links to terms and privacy, without scrolling past a fold?
- **Avoid:** Put the billed amount in the most prominent price text. Keep paywall experiments within these rules on every variant.

#### F3. No "Restore Purchases"; expiring credits
- **Rule:** Apple 3.1.1
- **Validate:** Reinstall on a second device and restore every non-consumable and subscription.
- **Avoid:** A visible Restore button on the paywall and in Settings. Purchased credits must not expire.

#### F4. Regulated service submitted by the wrong entity
- **Rule:** Apple: apps in banking, financial services, crypto, healthcare, gambling, air travel, or that need sensitive personal data, must be submitted by the **legal entity providing the service**, not an individual. Play: financial features declaration, personal loans and crypto licensing rules, and similar regulated-category requirements.
- **Validate:** Is the developer account an **organization** account matching the licensed entity? Do you have the licenses for every country you distribute to?
- **Avoid:** Enroll as an organization from day one. Attach licenses or partnership documents to the submission and reference them in the review notes. Restrict distribution to the countries you're licensed in.

---

### G. Design, minimum functionality and spam

#### G1. Website in a wrapper, or too little functionality
- **Rule:** Apple 4.2 (must offer more than a repackaged website, with lasting value) · Play *Limited Functionality and Content* and the Spam policy (webview spam)
- **Why it fails:** A WebView of your mobile site, a link collection, or a single-purpose app with almost no content.
- **Validate:** List what the app does that the mobile website can't: offline use, push notifications, native UI, widgets, device features, platform integrations. If the list is short, expect a rejection.
- **Avoid:** Build native value: offline caching, notifications users opt into, widgets, share extensions, native navigation. Follow Apple's Human Interface Guidelines and Material guidance. Make sure iPad and large-screen layouts aren't stretched phone layouts.

#### G2. Template, generated or near-duplicate apps
- **Rule:** Apple 4.2.6 (apps from commercial templates or app generators are rejected unless the content provider submits them directly), 4.3 Spam · Play Spam / Repetitive Content
- **June 2026 change (Apple 4.3):** apps in saturated categories (Apple names dating, flashlights, sound effects, wallpapers, simple timers and fortune telling) aren't accepted unless they offer a meaningfully different or improved experience. Apple says it may remove such apps if they aren't updated or don't attract customers, and repeatedly submitting low-effort apps can get you removed from the Developer Program.
- **Validate:** If you're an agency or white-label platform, is each client's app submitted under the **client's** developer account? Do you have several apps that differ only in branding or content?
- **Avoid:** Consolidate variants into one app with in-app content selection. Have clients hold their own accounts.

#### G3. Copycats
- **Rule:** Apple 4.1 · Play *Impersonation* and Spam
- **Avoid:** Distinct name, icon, UI and features. Be ready to explain your differentiator in an appeal.

#### G4. Downloading executable code or using private APIs
- **Rule:** Apple 2.5.1 (public APIs only), 2.5.2 (no downloading code that adds or changes features) and 4.7 (mini apps, HTML5 games, plug-ins) · Play Device and Network Abuse policy (no self-updating outside Play, no downloading executable code such as dex, JAR or `.so` from outside Play; JavaScript running in a WebView is allowed)
- **The over-the-air update gray zone:** interpreted-code updates (for example React Native or Expo updates) are generally tolerated for fixes. They must not change the app's primary purpose or add features that bypass review.
- **Validate:** Audit OTA update channels and what they may change. Scan binaries for private API symbols, which some SDKs bundle.
- **Avoid:** Treat OTA updates as patch-only. Ship new features through store review.

#### G5. Abusing notifications or Live Activities
- **Rule:** Apple 4.5.3 (Live Activities may not be used for spam, phishing or unsolicited messages, added Jun 2026), 4.5.4 (marketing push needs explicit opt-in and an in-app opt-out; push can't be required for the app to work) · Play *Deceptive Behavior* and notification abuse rules
- **Avoid:** Separate transactional and marketing notification consent. Use Live Activities only for real-time status the user started.

---

### H. Safety, user-generated content, kids and age ratings

#### H1. User-generated content without moderation tools
- **Rule:** Apple 1.2 (filtering of objectionable content, a report mechanism with timely responses, the ability to block abusive users, published contact information). Since Feb 2026 this explicitly covers random and anonymous chat, and apps mainly for "Chatroulette-style" experiences may be removed. · Play UGC policy, Child Safety Standards (social and dating apps need published standards, in-app reporting, CSAM handling and a child-safety point of contact), and since 26 Aug 2026 Age-Restricted Content rules for anonymous and random chat
- **Validate:** From the demo account, report a post and block a user. Is the reporting path visible within two taps? Is there a documented response process?
- **Avoid:** Build reporting, blocking, a profanity filter and a moderation queue before launch, not after the first rejection. Generative-AI features count as content: Play's AI-Generated Content policy requires an in-app way to report or flag offensive AI output without leaving the app, and expects those reports to feed your filtering.

#### H2. Wrong or missing age rating
- **Rule:** Apple's updated questionnaire (4+, 9+, 13+, 16+, 18+), with new questions on in-app controls, capabilities, medical or wellness topics and violent themes · Play IARC content rating (unrated apps aren't allowed) and *Restrict Minor Access* for age-restricted functionality (for example dating, gambling, anonymous chat)
- **Why it fails:** Unrestricted web access, chat, AI chat or UGC in an app rated for young children. Apple in 2025 rejected more than 5,000 apps from appearing in the Kids category.
- **Validate:** Re-answer the questionnaire whenever you add chat, web views, AI generation, UGC or health content.
- **Avoid:** Set a higher rating yourself when your terms require a higher minimum age.

#### H3. Kids category and Families policy violations
- **Rule:** Apple 1.3 (no links out, purchases or distractions without a parental gate; no third-party analytics or ads except in limited cases; children's privacy law compliance) · Play Families policy (only SDKs self-certified for child-directed use)
- **Validate:** Inventory SDKs against the rules. Test parental gates.
- **Avoid:** Use a separate, minimal SDK configuration for kids' builds.

#### H4. Medical, health, gambling, VPN and other licensed functionality
- **Rule:** Apple 1.4 (medical hardware apps need regulatory clearance for each region) and section 5 (licensed services such as real-money gaming, lotteries and VPNs need authorization) · the matching Play policies and App content declarations (health, financial, VPN)
- **Avoid:** Prepare the documentation before submitting. Avoid unsupported medical claims in the listing.

#### H5. US state age-assurance laws (emerging)
- Texas, Utah, Louisiana and other states have passed "App Store Accountability" laws that put age-assurance and parental-consent duties on app stores **and** developers. Effective dates have shifted with litigation and amendments through 2026.
- Both stores provide APIs: Apple's **Declared Age Range** API (with the Significant Change API under PermissionKit) and Google's **Play Age Signals** API.
- This is a legal question rather than a review checklist item. Check the current status with counsel if you have users in these states.

---

### I. Account and process pitfalls

| Pitfall | Store | Validate / avoid |
|---|---|---|
| New personal account can't reach production | Play | Run a **closed** test (open testing doesn't count) with 12+ real, engaged testers for 14 continuous days, then answer the production access questions with real findings. Or register as an **organization** |
| Repeated rejections lead to suspension | Play | Fix the root cause and test it before resubmitting. Don't iterate by trial and error in review |
| Outdated contact info, trader status or agreements | Both | Accept updated agreements promptly. Keep App Review contact details current. Complete EU trader status (Apple) and trader status in Play Console |
| Forgotten App content declarations | Play | Clear the App content page and the Policy status page before each release |
| App not registered for Android developer verification | Play / Android | Since 30 Sep 2026 in Brazil, Indonesia, Singapore and Thailand, apps on certified devices must come from verified developers. Most Play apps were registered automatically. Check Play Console if you also distribute outside Play |
| Unanswered age-rating questionnaire | Apple | Update submissions are blocked until it's answered |
| Beta labels in a production build | Apple 2.2 | Betas belong in TestFlight, not App Store builds labelled "beta" |

---

## 5. Pre-submission checklist

Copy this into your release ticket.

**Build and platform**
- [ ] iOS: built with Xcode 26+ and the 26 SDKs. Deployment target iOS 13 or later. 1024 px App Store icon with **no alpha channel**.
- [ ] Android: `targetSdk` 36 (Wear OS/Auto 35, TV/XR 34). AAB format. 64-bit native libraries. 16 KB-aligned `.so` files. Not debuggable.
- [ ] Release build tested on a fresh install on the latest OS, the oldest supported OS, and iPad (iOS).
- [ ] iOS tested on an IPv6-only (NAT64) network.
- [ ] Pre-launch report (Play) and TestFlight testing show no crashes or ANRs.

**Content and access**
- [ ] No placeholder text, test data, "coming soon" or dead buttons.
- [ ] Demo account works from a fresh install, needs no 2FA or OTP, doesn't expire, and is seeded with data.
- [ ] Backend points to production and isn't geo-blocked. Feature flags for unfinished work are off and invisible.
- [ ] Reviewer notes cover login, IAP locations, hardware, and non-obvious features (see [section 7](#7-reviewer-notes-template)).

**Listing**
- [ ] Screenshots captured from this build. Every listed feature exists.
- [ ] No other-platform references in the iOS app or listing. No emojis or "#1/Best/Free" in the Play title or icon.
- [ ] Support URL, privacy URL, terms URL and account-deletion URL all return 200.
- [ ] Authorization documents attached for any third-party IP or regulated service.

**Privacy**
- [ ] Data inventory updated for every SDK added or upgraded since the last release.
- [ ] Apple privacy label and Play Data safety form match the inventory and the privacy policy.
- [ ] `PrivacyInfo.xcprivacy` covers your required-reason APIs. SDKs ship their own manifests. No `ITMS-91053`/`ITMS-91061` warnings on upload.
- [ ] Every `*UsageDescription` is specific. The app works after denying each permission.
- [ ] ATT shown before any tracking. Play Advertising ID declaration matches the `AD_ID` permission.
- [ ] Account deletion works in the app (and via the web link for Play).
- [ ] Third-party AI calls are disclosed, with explicit consent before personal data is sent.
- [ ] Sign in with Apple, or an equivalent private option, offered if social login is primary.

**Permissions (Android)**
- [ ] Merged manifest reviewed. Every restricted permission is either justified by core functionality with a declaration, or removed.
- [ ] Foreground service types declared in the manifest and Play Console, with demo videos.
- [ ] Prominent disclosure shown immediately before each sensitive runtime request.

**Payments**
- [ ] Every digital purchase path uses IAP or Play Billing, or a documented exception or program for that storefront.
- [ ] Paywall shows the price, period, trial terms, Terms/EULA and privacy links, and Restore Purchases.
- [ ] IAP products are attached to the submission and purchasable in sandbox.

**Safety**
- [ ] UGC and chat: filter, report, block and published contact all work.
- [ ] Age rating questionnaire re-answered if chat, web views, AI or UGC changed.
- [ ] Kids or Families: no non-certified SDKs, and parental gates in place.

---

## 6. Automated checks you can script

Run these in CI against the **built artifacts**, not the source settings.

### Cross-platform

```bash
# Placeholder and debug leftovers (review the hits manually)
grep -rniE "lorem ipsum|coming soon|under construction|test@|@example\.com|localhost|127\.0\.0\.1|staging\." \
  --include=*.{swift,m,kt,java,ts,tsx,js,dart,json,xml,strings,arb} . 2>/dev/null

# Every URL in the listing and in the app must resolve
for url in "$SUPPORT_URL" "$PRIVACY_URL" "$TERMS_URL" "$ACCOUNT_DELETION_URL"; do
  printf '%s  %s\n' "$(curl -s -o /dev/null -L -w '%{http_code}' "$url")" "$url"
done
```

### iOS (from an exported `.ipa`)

```bash
unzip -o -q MyApp.ipa -d /tmp/ipa
PLIST=$(ls -d /tmp/ipa/Payload/*.app)/Info.plist

# SDK, Xcode and deployment target the binary was actually built with
plutil -p "$PLIST" | grep -E 'DTSDKName|DTXcode|MinimumOSVersion'

# Purpose strings: read each one as a user would
plutil -p "$PLIST" | grep UsageDescription

# Privacy manifests in the app and its frameworks
find /tmp/ipa/Payload -name PrivacyInfo.xcprivacy

# Rough scan of your own code for required-reason APIs
grep -rnE "UserDefaults|NSUserDefaults|systemUptime|mach_absolute_time|creationDate|modificationDate|NSFileModificationDate|volumeAvailableCapacity|NSFileSystemFreeSize|activeInputModes" \
  --include=*.{swift,m,mm} .

# Other-platform references (guideline 2.3.10). Cross-platform frameworks produce noise;
# look for hits in your own strings, images' alt text, JS bundles and remote config
grep -rliE "android|google play|play store" /tmp/ipa/Payload
```

### Android (from the release `.aab`)

```bash
AAB=app-release.aab

# targetSdk that Play will see
bundletool dump manifest --bundle=$AAB --xpath /manifest/uses-sdk/@android:targetSdkVersion

# All permissions after SDK manifest merging
bundletool dump manifest --bundle=$AAB | grep uses-permission

# Restricted permissions that need a declaration or removal
bundletool dump manifest --bundle=$AAB | grep -oE 'android.permission.(READ_MEDIA_(IMAGES|VIDEO)|MANAGE_EXTERNAL_STORAGE|QUERY_ALL_PACKAGES|ACCESS_BACKGROUND_LOCATION|ACCESS_FINE_LOCATION|READ_CONTACTS|READ_SMS|RECEIVE_SMS|SEND_SMS|READ_CALL_LOG|SCHEDULE_EXACT_ALARM|USE_EXACT_ALARM|USE_FULL_SCREEN_INTENT|REQUEST_INSTALL_PACKAGES|FOREGROUND_SERVICE_[A-Z_]+|BIND_ACCESSIBILITY_SERVICE)' | sort -u

# 16 KB page-size check: build a universal APK, then check zip and ELF alignment
bundletool build-apks --bundle=$AAB --output=/tmp/app.apks --mode=universal
unzip -o -q /tmp/app.apks universal.apk -d /tmp
zipalign -c -P 16 -v 4 /tmp/universal.apk | tail -1          # build-tools 35.0.0+
for so in $(unzip -Z1 /tmp/universal.apk 'lib/arm64-v8a/*.so' 2>/dev/null); do
  unzip -o -q /tmp/universal.apk "$so" -d /tmp/apk
  echo "$so -> $(llvm-objdump -p /tmp/apk/$so | grep LOAD | awk '{print $NF}' | sort -u | tr '\n' ' ')"
done   # each LOAD segment should show 2**14 or higher

# On a 16 KB emulator image, this should print 16384
adb shell getconf PAGE_SIZE
```

### Built-in tools worth wiring into the release process

| Tool | Store | Catches |
|---|---|---|
| Xcode Organizer → **Validate App** | Apple | Signing, icon, Info.plist and entitlement errors before upload |
| App Store Connect upload warning email | Apple | `ITMS-*` issues (privacy manifests, purpose strings) |
| Xcode Organizer → **Generate Privacy Report** | Apple | Aggregated data collection from your app and its SDKs |
| **TestFlight** external testing (includes Beta App Review) | Apple | Early signal on crashes and some guideline issues |
| **Pre-launch report** (Firebase Test Lab robo crawl) | Play | Crashes, ANRs, accessibility, security warnings across devices |
| Play Console **pre-review checks** | Play | Credential, permission and privacy-policy-link problems before review |
| **Play Policy Insights** in Android Studio | Play | Policy problems flagged as lint while coding |
| **APK Analyzer** / lint | Play | 16 KB alignment, native libraries, merged manifest |
| **Android vitals** | Play | Crash and ANR rates against Play's bad-behavior thresholds |

---

## 7. Reviewer notes template

Paste into **App Review Information → Notes** (Apple) and **App content → App access** (Play), adapted to each.

```text
PURPOSE
<One sentence on what the app does and who it's for.>

SIGN-IN
Username: review@yourdomain.com
Password: <static password, does not expire>
No 2FA/OTP on this account. If a code is requested, use 000000.
Account is pre-loaded with sample <projects/orders/posts>.

WHERE THINGS ARE
- Subscription / IAP: Settings → Upgrade (products: Monthly, Annual, Lifetime)
- Restore purchases: Settings → Restore
- Account deletion: Settings → Account → Delete account
- Report / block user: long-press any post → Report / Block
- <Feature behind a gesture or QR>: <exact steps>

SPECIAL REQUIREMENTS
- <Hardware / location / invite code>: <how to test, or link to demo video>
- Region: service available in <countries>; review account is not region-restricted.

DATA & AI
- Third-party AI: <provider> receives <data> only after the consent screen shown at <location>.
- Tracking: ATT prompt shown at <moment>; no tracking if declined.

DOCUMENTATION
- <License / trademark authorization / regulatory clearance> attached.
```

---

## 8. If you get rejected

1. **Read the exact guideline or policy cited** and the reviewer's screenshots. Apple's message often points to one screen; Play's email names the policy and often the offending version code.
2. **Decide what needs a new build.** Metadata, screenshots, credentials and review notes can usually be fixed without one (Apple: reply in App Store Connect; Play: update the App content section and resubmit).
3. **Reproduce through the reviewer's path:** fresh install, the review account, their device class.
4. **Reply with specifics** when you think the reviewer missed something ("The feature is at Settings → X; see the attached video"). Apple allows appeals to the App Review Board. Play allows appeals from the Policy status page.
5. **Don't resubmit unchanged builds repeatedly.** On Play, multiple rejections can lead to account suspension. On Apple, it slows every future review.
6. **Add the root cause to this checklist** so it can't happen twice.

Rejections are recoverable: in 2025, Apple approved 387,087 submissions after an earlier rejection.

---

## 9. Upcoming changes to plan for

| Date | Store | Change |
|---|---|---|
| 27 Jan 2027 | Play | Apps targeting API 37+ must use the **location button** for one-time precise location. `ACCESS_FINE_LOCATION` needs a declaration |
| 27 Jan 2027 | Play | **Contacts Permissions policy**: use the Contact Picker unless broad access is core |
| 27 Jan 2027 | Play | `READ_CALL_LOG` no longer allowed for phone-call account verification. Geofencing removed as a foreground service use case. Student-plan (eligibility-based) subscription disclosures |
| 15 Feb 2027 | Play | App quality thresholds for **memory usage** and **DEX optimization** (shrinking, obfuscation) |
| 14 Apr 2027 | Play | AppFunctions API must follow Play policies and may not deceive or manipulate AI agents |
| 25 Aug 2027 | Play | Declarations for the **Local Network** permission (API 37+) and the **Manage Contacts** permission |
| Pattern: each spring | Apple | Minimum SDK moves to the previous fall's release (2026: Xcode 26). Expect a similar announcement for Xcode 27 SDKs; confirm on the Upcoming Requirements page |
| Pattern: 31 Aug each year | Play | Target API moves up one level (2026: API 36). Expect API 37 to follow; confirm on Play's target API page |
| Ongoing | Both | US state age-assurance laws; Apple and Play anti-steering and billing rules under court orders |

---

## Sources

**Apple**
- [App Review: avoiding common issues](https://developer.apple.com/distribute/app-review/)
- [App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/)
- [Upcoming Requirements](https://developer.apple.com/news/upcoming-requirements/)
- [2025 App Store Transparency Report](https://www.apple.com/legal/app-store/transparency/2025/)
- [Updated age ratings in App Store Connect](https://developer.apple.com/news/?id=ks775ehf)
- [Guideline 5.1.2(i) third-party AI update (Nov 2025)](https://developer.apple.com/news/?id=ey6d8onl)
- [Describing use of required reason API](https://developer.apple.com/documentation/bundleresources/describing-use-of-required-reason-api)
- [Submitting apps: SDK 26 requirement](https://developer.apple.com/app-store/submitting)
- [Texas age-assurance requirements and the Declared Age Range API](https://developer.apple.com/news/?id=btkirlj8)
- [App Store fraud and rejection figures for 2025 (Apple Newsroom)](https://www.apple.com/jo/newsroom/2026/05/the-app-store-stopped-over-2-point-2-billion-usd-in-fraudulent-transactions-in-2025/)

**Google**
- [Target API level requirements](https://support.google.com/googleplay/android-developer/answer/11926878?hl=en)
- [Play policy timeline](https://developer.android.com/distribute/play-policies)
- [Policy announcement, 29 Oct 2026](https://support.google.com/googleplay/android-developer/answer/18100766)
- [Policy announcement, 15 Jul 2026](https://support.google.com/googleplay/android-developer/answer/17134731?hl=en)
- [Contacts and location policy changes (Apr 2026)](https://android-developers.googleblog.com/2026/04/giving-users-clearer-choice-and-everyone-a-safer-more-trusted-app-ecosystem.html)
- [Tips to avoid common rejection issues](https://support.google.com/googleplay/android-developer/answer/15191715)
- [Login credentials for app access](https://support.google.com/googleplay/android-developer/answer/15748846)
- [Testing requirements for new personal accounts](https://support.google.com/googleplay/android-developer/answer/14151465)
- [Account deletion requirements](https://support.google.com/googleplay/android-developer/answer/13327111)
- [Photo and Video Permissions policy](https://support.google.com/googleplay/android-developer/answer/14115180)
- [Foreground service and full-screen intent requirements](https://support.google.com/googleplay/android-developer/answer/13392821)
- [Permissions and APIs that access sensitive information](https://support.google.com/googleplay/android-developer/answer/9888170)
- [Metadata policy](https://support.google.com/googleplay/android-developer/answer/9898842?hl=en)
- [AI-Generated Content policy](https://support.google.com/googleplay/android-developer/answer/13985936)
- [16 KB page size requirement](https://android-developers.googleblog.com/2025/05/prepare-play-apps-for-devices-with-16kb-page-size.html) and [developer guide](https://developer.android.com/guide/practices/page-sizes)
- [US external links and alternative billing programs](https://support.google.com/googleplay/android-developer/answer/15582165)
- [Play Age Signals and US state laws](https://support.google.com/googleplay/android-developer/answer/16569691)
- [Keeping Google Play safe in 2025](https://blog.google/security/keeping-google-play-android-app-ecosystem-safe-2025/)

**Secondary (used for context, not as the sole basis for rules)**
- [Expo: why apps get rejected](https://expo.dev/articles/shipping-to-the-app-stores/app-store-rejection-reasons)
- [Mac Observer: 2026 App Review Guidelines changes](https://www.macobserver.com/news/apple-app-review-guidelines-2026-changes-explained/)
- [MacRumors: June 2026 guideline update](https://macrumors.com/2026/06/09/app-store-guidelines-low-quality-apps/)
