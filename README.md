# Claude Code plugins by Laurent Benchimol

A plugin marketplace for Claude. Add it once to get every plugin listed here, and updates as they ship.

## Plugins

| Plugin | Version | What it does |
|---|---|---|
| [app-store-preflight](plugins/app-store-preflight) | 0.1.0 | Reviews an iOS or Android app before App Store or Google Play submission. Refreshes the current Apple and Google rules, checks the project and the built .ipa/.aab, and reports likely rejection causes with evidence and fixes. |

## Install

**Claude Code**

```bash
claude plugin marketplace add benchi/claude-code-plugins
claude plugin install app-store-preflight@benchi-code-plugins
```

To get new versions: `claude plugin update app-store-preflight@benchi-code-plugins`

**claude.ai, the Claude desktop app, or Cowork**

1. Go to **Customize → Plugins → Add → Add marketplace**.
2. Enter `benchi/claude-code-plugins`.
3. Find the plugin under Discover and select **Add**.

The marketplace's name is `benchi-code-plugins` (the repository name, `claude-code-plugins`, is reserved as a marketplace name for Anthropic).

## Repository layout

```
.claude-plugin/marketplace.json   the marketplace catalog
plugins/<name>/                   one folder per plugin
  .claude-plugin/plugin.json      manifest, with an explicit version
  skills/…                        the plugin's skills (with evals/ test cases where present)
  README.md
scripts/check_versions.py         version check run by CI
```

## Versioning

Every plugin sets an explicit [semver](https://semver.org) `version` in its own `plugin.json`, and only there (not in `marketplace.json`).

- Bump the version in the same commit as any change to that plugin. Installed copies only update when the version changes.
- PATCH for fixes, MINOR for new behavior, MAJOR for changes that break how people use it.
- CI (`.github/workflows/validate.yml`) validates every plugin and fails a push or pull request that changes a plugin without bumping its version. Run the same check locally with `python3 scripts/check_versions.py origin/main`.

Never rename a published plugin: installs are recorded by name.

## License

[MIT](LICENSE)
