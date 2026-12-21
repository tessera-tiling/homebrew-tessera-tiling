# Template: scripts/sync-cask.py fills @VERSION@, @DMG_SHA256@ and the URL from each public release.
cask "tessera" do
  version "1.0.0-alpha.5"
  sha256 "10f98e64bb5d1c41512b1ab453980a393fa236cafe3b5f7e0f86601b413f61eb"

  url "https://github.com/tessera-tiling/tessera-tiling/releases/download/1.0.0-alpha.5/tessera-1.0.0-alpha.5-macos-universal.dmg"
  name "Tessera"
  desc "Tiling application that arranges windows through the system's window manager"
  homepage "https://tesseratiling.app/"
  license "https://github.com/tessera-tiling/tessera-tiling/blob/main/LICENSE"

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
