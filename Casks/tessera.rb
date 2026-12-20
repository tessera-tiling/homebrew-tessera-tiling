# Template: scripts/sync-cask.py fills @VERSION@, @DMG_SHA256@ and the URL from each public release.
cask "tessera" do
  version "1.0.0-alpha.2"
  sha256 "932f5aabe6b3f306170665a4354bfe583fc6c9038c8d3e0749c42eb995cb498b"

  url "https://github.com/tessera-tiling/tessera-tiling/releases/download/1.0.0-alpha.2/tessera-1.0.0-alpha.2-macos-universal.dmg"
  name "Tessera"
  desc "Tiling application that arranges windows through the system's window manager"
  homepage "https://tesseratiling.app/"

  depends_on macos: :golden_gate

  app "Tessera.app"

  # Puts `tessera` on the PATH of new terminals without linking into any bin dir.
  postflight do
    system_command "/usr/bin/tee",
                   args:  ["/etc/paths.d/tessera"],
                   input: "#{appdir}/Tessera.app/Contents/MacOS\n",
                   sudo:  true
  end

  uninstall delete: "/etc/paths.d/tessera"

  zap trash: "~/Library/Application Support/Tessera"

  caveats do
    unsigned_accessibility
    <<~EOS
      This build has no Apple Developer ID signature and is not notarized, so macOS
      blocks it the first time you open it. Apple documents how to allow it:
        System Settings > Privacy & Security > Open Anyway
      Step by step: https://github.com/tessera-tiling/homebrew-tessera-tiling#read-this-before-the-command
      Profile guide: https://tesseratiling.app/en/docs/profile-macos/
    EOS
  end
end
