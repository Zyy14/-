"""Replace the desktop build after backing up the application and its draft."""
from pathlib import Path
from datetime import datetime
import os
import plistlib
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
desktop_dir = (Path.home() / "Desktop").resolve()
target = desktop_dir / "vie.app"
legacy_target = desktop_dir / "Vue 样式台.app"
staged = desktop_dir / "vie-更新.app"
source = root / "dist/vie.app"
identifier = "studio.local.VueStyleStudio"
assert root.name in {"vie", "vue-style-studio"} and source.is_dir()
assert target.resolve() == target and staged.resolve() == staged
assert not staged.exists(), "An unfinished desktop update already exists."
if target.exists():
    assert plistlib.loads((target / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"] == identifier
if legacy_target.exists():
    assert legacy_target.resolve() == legacy_target
    assert plistlib.loads((legacy_target / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"] == identifier
assert plistlib.loads((source / "Contents/Info.plist").read_bytes())["CFBundleIdentifier"] == identifier

stop = '''import AppKit; import Foundation
let apps = NSRunningApplication.runningApplications(withBundleIdentifier: "studio.local.VueStyleStudio")
for app in apps { if !app.terminate() { exit(1) } }
let deadline = Date().addingTimeInterval(8)
while apps.contains(where: { !$0.isTerminated }) && Date() < deadline {
    RunLoop.current.run(until: Date().addingTimeInterval(0.1))
}
if apps.contains(where: { !$0.isTerminated }) { exit(1) }
'''
subprocess.run(["xcrun", "swift", "-e", stop], check=True)
backups = root / "dist/backups"
backups.mkdir(exist_ok=True)
stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
backup = backups / f"VueStyleStudio-before-update-{stamp}.app"
assert not backup.exists() and backup.resolve().parent == backups.resolve()
draft = Path.home() / "Library/Application Support/VueStyleStudio/draft.json"
if draft.is_file():
    shutil.copy2(draft, backups / f"draft-before-update-{stamp}.json")
subprocess.run(["ditto", str(source), str(staged)], check=True)
subprocess.run(["codesign", "--verify", "--deep", "--strict", str(staged)], check=True)
print("Verified replacement paths:", target, staged, backup, flush=True)
if target.exists():
    shutil.move(str(target), str(backup))
legacy_backup = backups / f"VueStyleStudio-before-rename-{stamp}.app"
if legacy_target.exists():
    assert not legacy_backup.exists() and legacy_backup.resolve().parent == backups.resolve()
    print("Back up legacy app before rename:", legacy_target, legacy_backup, flush=True)
    shutil.move(str(legacy_target), str(legacy_backup))
try:
    shutil.move(str(staged), str(target))
except Exception:
    if not target.exists() and backup.exists():
        shutil.move(str(backup), str(target))
    if not legacy_target.exists() and legacy_backup.exists():
        shutil.move(str(legacy_backup), str(legacy_target))
    raise
os.utime(target, None)
register = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
subprocess.run([register, "-f", str(target)], check=True)
launch = ["open", str(target)]
if "--mini" in sys.argv:
    launch += ["--args", "--mini"]
subprocess.run(launch, check=True)
info = plistlib.loads((target / "Contents/Info.plist").read_bytes())
print("Installed and launched desktop version", info["CFBundleShortVersionString"])
