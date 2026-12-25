# Template: scripts/sync-cask.py fills @VERSION@, @DMG_SHA256@ and the URL from each public release.
cask "tessera" do
  version "1.0.0-beta.5"
  sha256 "883a336248cb22f8f040b835ec21abcf65c0dda1ade5b9a86d2138e3401c866d"

  url "https://github.com/tessera-tiling/tessera-tiling/releases/download/#{version}/tessera-#{version}-macos-universal.dmg"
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
