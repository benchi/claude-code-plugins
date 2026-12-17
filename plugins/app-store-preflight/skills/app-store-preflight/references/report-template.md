# Report template

Use this structure. Leave out a section only when it would be empty (say "None" for Blockers and High so the reader knows they were checked). Keep each finding short: the reader is about to fix things, not read an essay.

```markdown
# Preflight review: <App name> <version> (<iOS / Android / both>)

<Date> · Reviewed: <repo path / IPA / AAB / listing / screenshots…> · Rules refreshed from live sources on <date>
(or: "Live refresh failed for <sources>; baseline from 2026-12-16 used for those")

## Verdict

**<Not ready | Ready with risks | Ready>**: <one or two sentences on why>.

| | Blocker | High | Medium | Low |
|---|---|---|---|---|
| iOS | n | n | n | n |
| Android | n | n | n | n |

## Blockers: fix before submitting

### B1. <Short title> (<store>, <guideline/policy>)
- **Evidence:** <file:line, artifact value, screenshot, or what you observed>
- **Why it fails:** <one sentence>
- **Fix:** <concrete change>
- **Verify:** <how to confirm the fix>

## High risk: likely rejection

### H1. …same fields…

## Medium and low

| # | Issue | Store | Rule | Fix |
|---|---|---|---|---|
| M1 | … | … | … | … |

## Not verified

What couldn't be checked with the inputs available, and how to check it (e.g. "Paywall disclosure: no screenshot provided; check it shows price, period, trial terms and Terms/privacy links").

## Checklist status

The pre-submission checklist from pitfalls.md section 5, each line marked
✅ pass · ❌ fail (see B/H/M#) · ⚠️ risk · ❓ not verified · ➖ not applicable.

## Data inventory vs. disclosures

| SDK / data flow | Data it implies | In Apple privacy label? | In Play Data safety? |
|---|---|---|---|

(Mark "unknown" when the form answers weren't provided.)

## Coming up

Dated rule changes in the next ~6 months that affect this app, with what to do.

## Rules snapshot

| Item | Value used | Source | Changed since 2026-12-16 baseline? |
|---|---|---|---|

## Reference updates

Only if the live sources differed from the skill's baseline: what to change in `references/pitfalls.md`, `references/live-sources.md` or `scripts/common.py`.
```

## Severity

- **Blocker**: upload refused, the build can't be submitted, or rejection is near-certain (hard gate missed, crash on launch, missing purpose string, debuggable or dev-signed build, no account deletion when accounts exist and you've confirmed it).
- **High**: a well-documented, frequently enforced rule the app appears to break (no Restore button, social login without Sign in with Apple, restricted permission without justification, missing ATT with ad SDKs, no UGC moderation).
- **Medium**: depends on reviewer judgment or on facts you couldn't confirm (vague purpose strings, staging URLs that may be debug-only, thin-wrapper risk).
- **Low**: best practice, or a rule that takes effect later.

A heuristic script finding becomes a Blocker or High only after you've confirmed it in the source or build. Otherwise report it as Medium with "confirm" in the fix, or under Not verified.

## Verdict

- **Not ready**: any confirmed Blocker.
- **Ready with risks**: no Blockers, but at least one High, or important areas Not verified.
- **Ready**: no Blockers or Highs, and the main areas (completeness, reviewer access, privacy, payments) were actually checked.
