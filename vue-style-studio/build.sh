#!/bin/bash
set -euo pipefail
project_root="$(cd "$(dirname "$0")" && pwd)"
output_root="$project_root/dist"
app_bundle="$output_root/vie.app"
mkdir -p "$app_bundle/Contents/MacOS" "$app_bundle/Contents/Resources"
xcrun swiftc -O -target arm64-apple-macos11.0 \
  -framework AppKit -framework WebKit \
  "$project_root/native/App.swift" -o "$app_bundle/Contents/MacOS/vie"
cp "$project_root/native/Info.plist" "$app_bundle/Contents/Info.plist"
ditto "$project_root/web" "$app_bundle/Contents/Resources/web"
if [[ -f "$project_root/native/StudioLogo.icns" ]]; then
  cp "$project_root/native/StudioLogo.icns" "$app_bundle/Contents/Resources/StudioLogo.icns"
fi
codesign --force --sign - "$app_bundle"
codesign --verify --deep --strict --verbose=2 "$app_bundle"
"$app_bundle/Contents/MacOS/vie" --self-test
stage="$(mktemp -d "$output_root/installer.XXXXXX")"
ditto "$app_bundle" "$stage/vie.app"
cp "$project_root/使用说明.txt" "$stage/使用说明.txt"
ln -s /Applications "$stage/Applications"
image="$output_root/vie-1.3.1-AppleSilicon.dmg"
if [[ -e "$image" ]]; then
  image="$output_root/vie-1.3.1-AppleSilicon-$(date +%Y%m%d-%H%M%S).dmg"
fi
hdiutil create -volname 'vie' -srcfolder "$stage" -format UDZO "$image"
hdiutil verify "$image"
printf '\nDMG: %s\nApp: %s\n' "$image" "$app_bundle"
