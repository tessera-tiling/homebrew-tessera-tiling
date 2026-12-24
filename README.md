# Tessera Homebrew tap

> **Repositories.** Release assets are read from the public repository `tessera-tiling/tessera-tiling`, which also holds the source: the core, and Tessera Pro in `crates/tessera-pro/`. Nothing here needs access to another repository.

Official Homebrew tap for [Tessera](https://tesseratiling.app) (`tessera-tiling/homebrew-tessera-tiling`).

The cask tracks the release version and the SHA-256 checksum of the macOS DMG.

## Read this before the command

From version 1.0.0-beta.4 on, the release `.dmg` has an Apple Developer ID signature and is notarized.

1. **Tessera needs one permission.** Give it in **System Settings** > **Privacy & Security**. The [macOS profile guide](https://tesseratiling.app/en/docs/profile-macos/) has the steps.
2. **If you used version 1.0.0-beta.3 or older**, give the permission again one time, because the signature changed in 1.0.0-beta.4. Remove Tessera from the list of the permission, then add it again.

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

## License

The cask installs the official build of Tessera. It is under the [Tessera End User License Agreement](https://tesseratiling.app/license/) (`LicenseRef-Tessera-EULA`), because it also holds Tessera Pro. The core of Tessera is free software under `GPL-3.0-or-later`; its source is at [`tessera-tiling/tessera-tiling`](https://github.com/tessera-tiling/tessera-tiling).

The [`LICENSE`](LICENSE) file of this repository is the GPL. It covers the cask and the scripts, not the installed program.

## Automatic updates

`.github/workflows/sync-cask.yml` keeps `Casks/tessera.rb` synchronized with the exact published macOS `.dmg` release of `tessera-tiling/tessera-tiling`:

- Triggered by `tessera-tiling/tessera-tiling` via `repository_dispatch` (`tessera-release`, exact tag in `client_payload.version`) or manually via `workflow_dispatch` (`tag` input, e.g. to replay a skipped alpha).
- Executes `python3 scripts/sync-cask.py --tag "$RELEASE_TAG"` (exact `/releases/tags/` lookup; a published prerelease syncs when explicitly requested; draft/missing/mismatched targets fail instead of falling back to stable latest), validates `ruby -c Casks/tessera.rb`, and pushes the change directly to `main` (no PR) when the recipe changed.
- Run `python3 scripts/sync-cask.py --selftest` to test the sync logic locally.
