"""Run once after `flutter create .` to add the permissions CircularAI needs.

    python tools/patch_platforms.py

Android: internet, camera, location, and plain-http for local testing (remove for release if you use https only).
iOS:     camera, photo library and location descriptions.
Safe to run twice.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / 'android/app/src/main/AndroidManifest.xml'
PLIST = ROOT / 'ios/Runner/Info.plist'

PERMS = [
    'android.permission.INTERNET',
    'android.permission.CAMERA',
    'android.permission.POST_NOTIFICATIONS',
    'android.permission.ACCESS_FINE_LOCATION',
    'android.permission.ACCESS_COARSE_LOCATION',
]


def patch_android():
    if not MANIFEST.exists():
        print('! android folder not found. Run `flutter create .` first.')
        return False
    s = MANIFEST.read_text(encoding='utf-8')
    add = ''.join(
        f'    <uses-permission android:name="{p}" />\n' for p in PERMS if p not in s
    )
    if add:
        s = re.sub(r'(<manifest[^>]*>\s*\n)', lambda m: m.group(1) + add, s, count=1)
    if 'usesCleartextTraffic' not in s:
        s = s.replace('<application', '<application\n        android:usesCleartextTraffic="true"', 1)
    s = re.sub(r'android:label="[^"]*"', 'android:label="CircularAI"', s, count=1)
    MANIFEST.write_text(s, encoding='utf-8')
    print('ok android manifest')
    return True


PLIST_KEYS = {
    'NSCameraUsageDescription': 'CircularAI uses the camera to scan waste and recognise the material.',
    'NSPhotoLibraryUsageDescription': 'CircularAI lets you choose a photo of your waste.',
    'NSLocationWhenInUseUsageDescription': 'CircularAI uses your location to find pickups and buyers near you.',
}


def patch_ios():
    if not PLIST.exists():
        print('- ios folder not found (skipping iOS).')
        return
    s = PLIST.read_text(encoding='utf-8')
    add = ''.join(
        f'\t<key>{k}</key>\n\t<string>{v}</string>\n' for k, v in PLIST_KEYS.items() if k not in s
    )
    if add:
        s = s.replace('</dict>\n</plist>', add + '</dict>\n</plist>', 1)
        PLIST.write_text(s, encoding='utf-8')
    print('ok ios Info.plist')


if __name__ == '__main__':
    ok = patch_android()
    patch_ios()
    sys.exit(0 if ok else 1)
