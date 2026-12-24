# Template: scripts/sync-cask.py fills @VERSION@, @DMG_SHA256@ and the URL from each public release.
cask "tessera" do
  version "1.0.0-beta.4"
  sha256 "785654f00d7f0a5bcc2f34b3d95b77eb276fdc09ce28d29fe708abbf338d00b4"

  url "https://github.com/tessera-tiling/tessera-tiling/releases/download/1.0.0-beta.4/tessera-1.0.0-beta.4-macos-universal.dmg"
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
    license "https://tesseratiling.app/license/"
    <<~EOS
      Tessera needs one permission in System Settings > Privacy & Security to arrange windows.
      Profile guide: https://tesseratiling.app/en/docs/profile-macos/
    EOS
  end
end
