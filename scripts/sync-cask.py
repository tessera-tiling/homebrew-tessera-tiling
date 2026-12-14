#!/usr/bin/env python3
"""Syncs Casks/tessera.rb with the latest published release of tessera-tiling/tessera-tiling."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASK_PATH = ROOT / "Casks" / "tessera.rb"
DEFAULT_REPO = "tessera-tiling/tessera-tiling"
VERSION_RE = re.compile(r'^(\s*version\s+)"[^"]+"', re.MULTILINE)
URL_RE = re.compile(r'^(\s*url\s+)"[^"]+"', re.MULTILINE)
SHA256_RE = re.compile(r'^(\s*sha256\s+)"[^"]+"', re.MULTILINE)
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def dmg_filename(version: str) -> str:
    return f"tessera-{version}-macos-universal.dmg"


def parse_sha256sums(text: str, filename: str) -> str | None:
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split(maxsplit=1)
        if len(parts) != 2:
            continue
        digest, name = parts[0].lower(), parts[1].lstrip("*").strip()
        if name == filename and HEX64_RE.match(digest):
            return digest
    return None


def update_cask_text(cask_text: str, version: str, tag: str, sha256: str) -> tuple[str, bool]:
    if not HEX64_RE.match(sha256):
        raise ValueError(f"Invalid SHA-256 digest: {sha256!r}")
    updated, v_count = VERSION_RE.subn(rf'\1"{version}"', cask_text, count=1)
    if v_count != 1:
        raise ValueError("Could not locate version line in Casks/tessera.rb")
    updated, s_count = SHA256_RE.subn(rf'\1"{sha256}"', updated, count=1)
    if s_count != 1:
        raise ValueError("Could not locate sha256 line in Casks/tessera.rb")
    url = f"https://github.com/{DEFAULT_REPO}/releases/download/{tag}/{dmg_filename(version)}"
    updated, url_count = URL_RE.subn(lambda match: f'{match[1]}"{url}"', updated, count=1)
    if url_count != 1:
        raise ValueError("Could not locate URL line in Casks/tessera.rb")
    return updated, updated != cask_text


def request_bytes(url: str, accept: str) -> bytes | None:
    headers = {
        "Accept": accept,
        "User-Agent": "tessera-homebrew-tap-sync",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def sha256_of_url(url: str) -> str:
    headers = {"User-Agent": "tessera-homebrew-tap-sync"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    digest = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=120) as resp:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def resolve_release_cask(
    release: dict | None,
    cask_text: str,
    fetch_text=None,
    hash_url=None,
) -> tuple[str, bool, str | None]:
    if not release or release.get("draft") or release.get("prerelease"):
        return cask_text, False, None

    tag_name = str(release.get("tag_name") or "")
    version = tag_name[1:] if tag_name.startswith("v") else tag_name
    if not version:
        return cask_text, False, None

    target_dmg = dmg_filename(version)
    assets = {str(a.get("name") or ""): a for a in (release.get("assets") or [])}
    dmg_asset = assets.get(target_dmg)
    if not dmg_asset:
        return cask_text, False, None

    sha256: str | None = None
    sums_asset = assets.get("SHA256SUMS")
    if sums_asset and sums_asset.get("browser_download_url"):
        reader = fetch_text or (
            lambda u: (request_bytes(u, "application/octet-stream") or b"").decode("utf-8", "replace")
        )
        sha256 = parse_sha256sums(reader(sums_asset["browser_download_url"]), target_dmg)

    if not sha256:
        dmg_url = dmg_asset.get("browser_download_url")
        if not dmg_url:
            raise ValueError(f"Missing browser_download_url for {target_dmg}")
        hasher = hash_url or sha256_of_url
        sha256 = hasher(dmg_url)

    updated, changed = update_cask_text(cask_text, version, tag_name, sha256)
    return updated, changed, version


def run_selftest() -> None:
    sample_cask = CASK_PATH.read_text(encoding="utf-8")

    # 1. None / draft / prerelease / missing DMG must be a no-op
    for payload in [
        None,
        {"tag_name": "v0.1.0", "draft": True, "assets": []},
        {"tag_name": "v0.1.0-rc.1", "prerelease": True, "assets": []},
        {"tag_name": "v0.1.0", "draft": False, "prerelease": False, "assets": []},
    ]:
        text, changed, _ = resolve_release_cask(payload, sample_cask)
        assert not changed
        assert text == sample_cask

    # 2. Placeholder replacement from SHA256SUMS
    digest_1 = "a" * 64
    rel_1 = {
        "tag_name": "v0.1.0",
        "draft": False,
        "prerelease": False,
        "assets": [
            {"name": "tessera-0.1.0-macos-universal.dmg", "browser_download_url": "https://example.invalid/0.1.0.dmg"},
            {"name": "SHA256SUMS", "browser_download_url": "https://example.invalid/SHA256SUMS"},
        ],
    }
    sums_1 = f"{'b' * 64}  tessera-0.1.0-linux-x86_64.tar.gz\n{digest_1}  tessera-0.1.0-macos-universal.dmg\n"
    updated_1, changed_1, ver_1 = resolve_release_cask(rel_1, sample_cask, fetch_text=lambda _: sums_1)
    assert changed_1
    assert ver_1 == "0.1.0"
    assert 'version "0.1.0"' in updated_1
    assert f'sha256 "{digest_1}"' in updated_1

    assert "/download/v0.1.0/tessera-0.1.0-macos-universal.dmg" in updated_1

    # 3. Idempotent when already synced
    updated_idem, changed_idem, _ = resolve_release_cask(rel_1, updated_1, fetch_text=lambda _: sums_1)
    assert not changed_idem
    assert updated_idem == updated_1

    # 4. Subsequent version bump
    digest_2 = "c" * 64
    rel_2 = {
        "tag_name": "0.2.0",
        "draft": False,
        "prerelease": False,
        "assets": [
            {"name": "tessera-0.2.0-macos-universal.dmg", "browser_download_url": "https://example.invalid/0.2.0.dmg"},
        ],
    }
    updated_2, changed_2, ver_2 = resolve_release_cask(rel_2, updated_1, hash_url=lambda _: digest_2)
    assert changed_2
    assert ver_2 == "0.2.0"
    assert 'version "0.2.0"' in updated_2
    assert f'sha256 "{digest_2}"' in updated_2

    assert "/download/0.2.0/tessera-0.2.0-macos-universal.dmg" in updated_2

    print("sync-cask selftest: ok")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub owner/repo")
    parser.add_argument("--fixture", type=Path, help="Local release JSON fixture")
    parser.add_argument("--dry-run", action="store_true", help="Do not write Casks/tessera.rb")
    parser.add_argument("--selftest", action="store_true", help="Run built-in self-tests")
    args = parser.parse_args()

    if args.selftest:
        run_selftest()
        return 0

    if args.fixture:
        release = json.loads(args.fixture.read_text(encoding="utf-8"))
    else:
        raw = request_bytes(
            f"https://api.github.com/repos/{args.repo}/releases/latest",
            "application/vnd.github+json",
        )
        release = json.loads(raw.decode("utf-8")) if raw else None

    cask_text = CASK_PATH.read_text(encoding="utf-8")
    updated, changed, version = resolve_release_cask(release, cask_text)

    if not changed:
        print("sync-cask: up to date (no changes)")
        return 0

    if args.dry_run:
        print(f"sync-cask (dry-run): would update Casks/tessera.rb to {version}")
        return 0

    CASK_PATH.write_text(updated, encoding="utf-8")
    print(f"sync-cask: updated Casks/tessera.rb to {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
