# Tessera Homebrew tap

> **Repositories.** Release assets are read from the public repository `tessera-tiling/tessera-tiling`, which also holds the open-core source; the Pro source is private (`tessera-tiling-pro`), and nothing here needs access to it.

Official Homebrew tap for [Tessera](https://tesseratiling.app) (`tessera-tiling/homebrew-tessera-tiling`).

The cask tracks the release version and the SHA-256 checksum of the macOS DMG.

## Read this before the command

The release `.dmg` is signed only with an ad-hoc signature and has no Apple Developer ID signature or notarization. Because of that:

1. **First open is blocked by macOS.** Attempt to open Tessera once, then open Apple menu > **System Settings** > **Privacy & Security**, scroll to **Security**, click **Open Anyway**, and enter your password (the button stays visible for about an hour after the attempt). Apple's steps: <https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unknown-developer-mh40616/mac>.
2. **Accessibility permission is required.** Open Apple menu > **System Settings** > **Privacy & Security** > **Accessibility** and enable Tessera (if it is not in the list, use the **+** button at the bottom of the list). Apple's steps: <https://support.apple.com/guide/mac-help/allow-accessibility-apps-to-access-your-mac-mh43185/mac>.
3. **After every update**, the old Accessibility entry stops applying even if System Settings still shows Tessera enabled. Remove Tessera from the Accessibility list (or run `tccutil reset Accessibility app.tesseratiling.Tessera`) and grant the permission again.

Do **not** disable Gatekeeper globally, remove quarantine attributes manually, or pass flags that skip Homebrew's security checks.

## Install

```sh
brew install --cask tessera-tiling/tessera-tiling/tessera
```

After install, `tessera` works in new terminal windows: the cask writes `/etc/paths.d/tessera` (it asks for your password) and `brew uninstall --cask tessera` removes it. Apps started from the Dock or Finder do not read it; MCP client configs use `/Applications/Tessera.app/Contents/MacOS/tessera`.

## Uninstall

```sh
brew uninstall --cask tessera
```

See the [macOS profile guide](https://tesseratiling.app/en/docs/profile-macos/) for full setup and troubleshooting.

## Automatic updates

`.github/workflows/sync-cask.yml` keeps `Casks/tessera.rb` synchronized with the exact published macOS `.dmg` release of `tessera-tiling/tessera-tiling`:

- Triggered by `tessera-tiling/tessera-tiling` via `repository_dispatch` (`tessera-release`, exact tag in `client_payload.version`) or manually via `workflow_dispatch` (`tag` input, e.g. to replay a skipped alpha).
- Executes `python3 scripts/sync-cask.py --tag "$RELEASE_TAG"` (exact `/releases/tags/` lookup; a published prerelease syncs when explicitly requested; draft/missing/mismatched targets fail instead of falling back to stable latest), validates `ruby -c Casks/tessera.rb`, and pushes the change directly to `main` (no PR) when the recipe changed.
- Run `python3 scripts/sync-cask.py --selftest` to test the sync logic locally.

If a release is signed and notarized, prefer a signed `.dmg` once it exists.
