#!/usr/bin/env python3
"""Syncs Casks/tessera.rb with an exact published release of tessera-tiling/tessera-tiling."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASK_PATH = ROOT / "Casks" / "tessera.rb"
DEFAULT_REPO = "tessera-tiling/tessera-tiling"
VERSION_RE = re.compile(r'^(\s*version\s+)"[^"]+"', re.MULTILINE)
URL_RE = re.compile(r'^(\s*url\s+)"[^"]+"', re.MULTILINE)
SHA256_RE = re.compile(r'^(\s*sha256\s+)"[^"]+"', re.MULTILINE)
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
TAG_RE = re.compile(r"^v?[0-9A-Za-z][0-9A-Za-z._-]{0,63}$")
CURRENT_VERSION_RE = re.compile(r'^\s*version\s+"([^"]+)"', re.MULTILINE)


def _part_key(part: str) -> tuple:
    return (0, int(part), "") if part.isdigit() else (1, 0, part)


def _version_key(version: str) -> tuple:
    # Light ordering for stale-event protection: core parts compare
    # numerically (alpha.2 < alpha.10); a stable release sorts after the
    # prereleases on its base (0.1.0-alpha.1 < 0.1.0).
    core, _, pre = version.partition("-")
    nums = tuple(_part_key(p) for p in core.split("."))
    suffix = tuple(_part_key(p) for p in pre.split(".")) if pre else ()
    return (nums, 0 if pre else 1, suffix)


def _current_cask_version(cask_text: str) -> str | None:
    match = CURRENT_VERSION_RE.search(cask_text)
    return match.group(1) if match else None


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
    # Homebrew calls a URL without `#{version}` unversioned, and its audit then asks to drop the checksum.
    cask_version = "#{version}"
    url = f"https://github.com/{DEFAULT_REPO}/releases/download/{tag.removesuffix(version)}{cask_version}/{dmg_filename(cask_version)}"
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


def verify_license(image: Path, cask: str) -> None:
    caveats = re.search(r"^  caveats do$(.*?)^  end$", cask, re.MULTILINE | re.DOTALL)
    if not caveats:
        raise ValueError("Missing cask license caveat")
    declared = re.findall(r'^\s*license\s+"([^"]+)"\s*$', caveats.group(1), re.MULTILINE)
    if declared != ["https://tesseratiling.app/license/"]:
        raise ValueError("Unexpected cask license URL")
    with tempfile.TemporaryDirectory() as mount:
        subprocess.run(["hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, image], check=True)
        try:
            path = Path(mount).resolve() / "Tessera.app/Contents/Resources/LICENSE"
            if path.resolve() != path or not path.is_file():
                raise ValueError("Invalid bundle LICENSE path")
            with path.open("rb") as license_file:
                if license_file.readline(256).rstrip(b"\r\n") != b"TESSERA END USER LICENSE AGREEMENT (LicenseRef-Tessera-EULA)":
                    raise ValueError("Bundle LICENSE disagrees with cask")
        finally:
            subprocess.run(["hdiutil", "detach", mount], check=True)


def sha256_of_url(url: str, cask: str, expected: str | None) -> str:
    headers = {"User-Agent": "tessera-homebrew-tap-sync"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(suffix=".dmg") as image, urllib.request.urlopen(req, timeout=120) as resp:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            image.write(chunk)
        if expected and digest.hexdigest() != expected:
            raise ValueError("DMG SHA-256 mismatch")
        image.flush()
        verify_license(Path(image.name), cask)
    return digest.hexdigest()


def resolve_release_cask(
    release: dict | None,
    cask_text: str,
    fetch_text=None,
    hash_url=None,
    expected_tag=None,
) -> tuple[str, bool, str | None]:
    explicit = expected_tag is not None
    if explicit:
        if not expected_tag or not TAG_RE.match(expected_tag):
            raise ValueError(f"Invalid expected tag: {expected_tag!r}")
        if not release:
            raise ValueError(f"Release {expected_tag} not found")
        if release.get("draft"):
            raise ValueError(f"Release {expected_tag} is a draft")
        tag_name = str(release.get("tag_name") or "")
        if tag_name != expected_tag:
            raise ValueError(f"Release tag mismatch: expected {expected_tag}, got {tag_name!r}")
    else:
        if not release or release.get("draft") or release.get("prerelease"):
            return cask_text, False, None
        tag_name = str(release.get("tag_name") or "")
        if not tag_name:
            return cask_text, False, None

    if not TAG_RE.match(tag_name):
        if explicit:
            raise ValueError(f"Invalid release tag: {tag_name!r}")
        return cask_text, False, None
    version = tag_name[1:] if tag_name.startswith("v") else tag_name
    if not TAG_RE.match(version):
        if explicit:
            raise ValueError(f"Invalid release version: {version!r}")
        return cask_text, False, None

    target_dmg = dmg_filename(version)
    assets = {str(a.get("name") or ""): a for a in (release.get("assets") or [])}
    dmg_asset = assets.get(target_dmg)
    if not dmg_asset:
        if explicit:
            raise ValueError(f"Release {tag_name} has no asset {target_dmg}")
        return cask_text, False, None

    current = _current_cask_version(cask_text)
    if current and TAG_RE.match(current) and _version_key(version) < _version_key(current):
        return cask_text, False, None

    sha256: str | None = None
    # The macOS files join a release later, with a checksum file of their own.
    sums_asset = assets.get("SHA256SUMS-macos") or assets.get("SHA256SUMS")
    if sums_asset and sums_asset.get("browser_download_url"):
        reader = fetch_text or (
            lambda u: (request_bytes(u, "application/octet-stream") or b"").decode("utf-8", "replace")
        )
        sha256 = parse_sha256sums(reader(sums_asset["browser_download_url"]), target_dmg)

    dmg_url = dmg_asset.get("browser_download_url")
    if not dmg_url:
        raise ValueError(f"Missing browser_download_url for {target_dmg}")
    if hash_url:
        actual = hash_url(dmg_url)
        if sha256 and actual != sha256:
            raise ValueError("DMG SHA-256 mismatch")
        sha256 = actual
    else:
        sha256 = sha256_of_url(dmg_url, cask_text, sha256)

    updated, changed = update_cask_text(cask_text, version, tag_name, sha256)
    return updated, changed, version


def run_selftest() -> None:
    # Pin the fixture below every fixture release: the live cask version moves
    # with each sync, and stale-event protection would turn the cases into no-ops.
    sample_cask = VERSION_RE.sub(r'\1"0.0.1"', CASK_PATH.read_text(encoding="utf-8"), count=1)
    assert _current_cask_version(sample_cask) == "0.0.1"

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
    updated_1, changed_1, ver_1 = resolve_release_cask(rel_1, sample_cask, hash_url=lambda _: digest_1, fetch_text=lambda _: sums_1)
    assert changed_1
    assert ver_1 == "0.1.0"
    assert 'version "0.1.0"' in updated_1
    assert f'sha256 "{digest_1}"' in updated_1

    assert "/download/v#{version}/tessera-#{version}-macos-universal.dmg" in updated_1

    # The checksum file of the macOS files comes before the one of the other systems.
    rel_own = {**rel_1, "assets": rel_1["assets"] + [{"name": "SHA256SUMS-macos", "browser_download_url": "https://example.invalid/own"}]}
    own = {"https://example.invalid/own": sums_1, "https://example.invalid/SHA256SUMS": ""}
    try:
        resolve_release_cask(rel_own, sample_cask, hash_url=lambda _: "f" * 64, fetch_text=own.__getitem__)
    except ValueError as exc:
        assert "mismatch" in str(exc)
    else:
        raise AssertionError("a .dmg that differs from SHA256SUMS-macos must raise")

    # 3. Idempotent when already synced
    updated_idem, changed_idem, _ = resolve_release_cask(rel_1, updated_1, hash_url=lambda _: digest_1, fetch_text=lambda _: sums_1)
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

    assert "/download/#{version}/tessera-#{version}-macos-universal.dmg" in updated_2
    # 5. Explicit tag: published prerelease (R14 alpha replay) must sync
    alpha_digest = "d" * 64
    rel_alpha = {
        "tag_name": "v0.1.0-alpha.1",
        "draft": False,
        "prerelease": True,
        "assets": [
            {"name": "tessera-0.1.0-alpha.1-macos-universal.dmg", "browser_download_url": "https://example.invalid/alpha.dmg"},
            {"name": "SHA256SUMS", "browser_download_url": "https://example.invalid/SHA256SUMS"},
        ],
    }
    sums_alpha = f"{alpha_digest}  tessera-0.1.0-alpha.1-macos-universal.dmg\n"
    updated_a, changed_a, ver_a = resolve_release_cask(
        rel_alpha, sample_cask, hash_url=lambda _: alpha_digest, fetch_text=lambda _: sums_alpha, expected_tag="v0.1.0-alpha.1"
    )
    assert changed_a
    assert ver_a == "0.1.0-alpha.1"
    assert f'sha256 "{alpha_digest}"' in updated_a
    # 6. Explicit replay is a no-op; stale targets must not regress the cask.
    # v0.1.0 is NEWER than v0.1.0-alpha.1: a stable release supersedes its prerelease.
    updated_rep, changed_rep, _ = resolve_release_cask(
        rel_alpha, updated_a, hash_url=lambda _: alpha_digest, fetch_text=lambda _: sums_alpha, expected_tag="v0.1.0-alpha.1"
    )
    assert not changed_rep
    assert updated_rep == updated_a
    rel_old = {
        "tag_name": "v0.0.9",
        "draft": False,
        "prerelease": False,
        "assets": [
            {"name": "tessera-0.0.9-macos-universal.dmg", "browser_download_url": "https://example.invalid/0.0.9.dmg"},
            {"name": "SHA256SUMS", "browser_download_url": "https://example.invalid/SHA256SUMS"},
        ],
    }
    sums_old = f"{'e' * 64}  tessera-0.0.9-macos-universal.dmg\n"
    updated_stale, changed_stale, _ = resolve_release_cask(
        rel_old, updated_a, hash_url=lambda _: "e" * 64, fetch_text=lambda _: sums_old, expected_tag="v0.0.9"
    )
    assert not changed_stale
    assert updated_stale == updated_a
    # Prerelease replay must not regress the final on the same base.
    updated_pre, changed_pre, _ = resolve_release_cask(
        rel_alpha, updated_1, hash_url=lambda _: alpha_digest, fetch_text=lambda _: sums_alpha, expected_tag="v0.1.0-alpha.1"
    )
    assert not changed_pre
    assert updated_pre == updated_1
    # Stable supersedes its own prerelease.
    updated_up, changed_up, ver_up = resolve_release_cask(
        rel_1, updated_a, hash_url=lambda _: digest_1, fetch_text=lambda _: sums_1, expected_tag="v0.1.0"
    )
    assert changed_up
    assert ver_up == "0.1.0"
    assert 'version "0.1.0"' in updated_up
    # Ordering evidence: numeric suffixes order numerically, prerelease < stable.
    assert _version_key("0.1.0-alpha.2") < _version_key("0.1.0-alpha.10")
    assert _version_key("0.1.0-alpha.1") < _version_key("0.1.0")
    assert not (_version_key("0.1.0") < _version_key("0.1.0-alpha.1"))
    # 7. Explicit invalid/draft/mismatch targets must raise (nonzero in CI)
    bad_targets = [
        {"tag_name": "v0.1.0", "draft": True, "prerelease": False, "assets": []},
        {"tag_name": "v0.1.0", "draft": False, "prerelease": False, "assets": []},
        {**rel_alpha, "tag_name": "v9.9.9"},
    ]
    for bad in bad_targets:
        try:
            resolve_release_cask(bad, sample_cask, hash_url=lambda _: digest_1, fetch_text=lambda _: sums_1, expected_tag="v0.1.0-alpha.1")
        except ValueError:
            continue
        raise AssertionError(f"explicit target should raise: {bad.get('tag_name')}")
    for bad_tag in ["", "../evil", "v 1.0", "v" + "1" * 80]:
        try:
            resolve_release_cask(rel_alpha, sample_cask, hash_url=lambda _: alpha_digest, fetch_text=lambda _: sums_alpha, expected_tag=bad_tag)
        except ValueError:
            continue
        raise AssertionError(f"untrusted tag should raise: {bad_tag!r}")

    print("sync-cask selftest: ok")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub owner/repo")
    parser.add_argument("--tag", default=os.environ.get("RELEASE_TAG", ""),
                        help="Exact release tag to sync (e.g. v0.1.0-alpha.1); defaults to $RELEASE_TAG; required when GITHUB_ACTIONS=true")
    parser.add_argument("--fixture", type=Path, help="Local release JSON fixture")
    parser.add_argument("--dry-run", action="store_true", help="Do not write Casks/tessera.rb")
    parser.add_argument("--selftest", action="store_true", help="Run built-in self-tests")
    args = parser.parse_args()

    if args.selftest:
        run_selftest()
        return 0

    tag = (args.tag or "").strip()
    if args.fixture:
        release = json.loads(args.fixture.read_text(encoding="utf-8"))
    elif tag:
        raw = request_bytes(
            f"https://api.github.com/repos/{args.repo}/releases/tags/{urllib.parse.quote(tag, safe='')}",
            "application/vnd.github+json",
        )
        release = json.loads(raw.decode("utf-8")) if raw else None
    else:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print("sync-cask: error: exact --tag ($RELEASE_TAG) is required in CI; refusing stable-latest fallback", file=sys.stderr)
            return 2
        raw = request_bytes(
            f"https://api.github.com/repos/{args.repo}/releases/latest",
            "application/vnd.github+json",
        )
        release = json.loads(raw.decode("utf-8")) if raw else None

    cask_text = CASK_PATH.read_text(encoding="utf-8")
    try:
        updated, changed, version = resolve_release_cask(release, cask_text, expected_tag=(tag or None))
    except ValueError as exc:
        print(f"sync-cask: error: {exc}", file=sys.stderr)
        return 1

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
