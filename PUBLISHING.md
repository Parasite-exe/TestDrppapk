# Publishing QuickDrop

QuickDrop has two parts, like most extensions that need to run something on your PC:

1. **The extension** (Chrome Web Store, or loaded manually).
2. **QuickDrop Helper** - a small Windows installer. Python and cloudflared are inside it, so users install nothing else.

## What goes where
| Place | What to upload |
|---|---|
| GitHub repository | The whole project folder (source code). `.gitignore` keeps your personal files out. |
| GitHub Release | `QuickDrop-Helper-Setup.exe` and `QuickDrop-extension-manual-install.zip` (made for you by the build) |
| Chrome Web Store | `QuickDrop-extension-for-Chrome-Store.zip` (made by the same build) |

## Build the files
- Push a tag: `git tag v1.8` then `git push --tags`. GitHub Actions builds everything and attaches the files to the release.
- Or on Windows: run `build_windows.bat` (needs Python and Inno Setup 6). Files appear in `release_out`.
- Only the extension zips, no installer: `python tools\make_store_zip.py`.

## One-time setup on GitHub
1. Create a repository and push this folder.
2. In `extension/app.js` set `HELPER_URL` to `https://github.com/<you>/<repo>/releases/latest`.

## Chrome Web Store
1. Pay the one-time developer fee and create a new item. Upload `QuickDrop-extension-for-Chrome-Store.zip`.
2. Copy the extension ID shown in the dashboard. In your GitHub repo add a variable named `CHROME_STORE_EXTENSION_ID` (Settings > Secrets and variables > Actions > Variables) and release again. The installer then lets that ID start the helper. Until you do this the Store version cannot start the helper.
3. In the listing, say clearly that a free companion app (QuickDrop Helper) is required, and link to the release.
4. Privacy: the extension and helper only talk to this PC (localhost) and, for the internet link, Cloudflare's tunnel. No account, and you collect no data. Write that in your privacy policy.
5. Permissions to justify: `nativeMessaging` (start the helper), `sidePanel` (the panel), `storage` (settings), `localhost:8080` (talk to the helper).

## What users do
- From the Chrome Web Store: install the extension, then run `QuickDrop-Helper-Setup.exe` once (the panel offers a download button if it is missing).
- From GitHub, before the Store listing exists: run `QuickDrop-Helper-Setup.exe`, extract `QuickDrop-extension-manual-install.zip` to a permanent folder, open `chrome://extensions`, turn on Developer mode, press Load unpacked and pick that folder. Chrome does not allow installing extensions from outside the Store any other way.

## Good to know
- The installer is per-user (no admin). It registers the helper for Chrome, Edge, Brave and Chromium, and the uninstaller removes it.
- Unsigned installers show a Windows SmartScreen warning ("Windows protected your PC") until the file builds reputation, and some antivirus tools dislike PyInstaller programs. Code signing fixes this (free for open-source through SignPath Foundation).
- Developers can still run from the folder: `install.bat` then "Load unpacked". That path needs Python.
- Third-party licenses are in `THIRD_PARTY_NOTICES.txt`. Add your own LICENSE file before publishing.

## Android app
The `android` folder builds the same app for phones. On GitHub open Actions > Build Android APK > Run workflow, then download `QuickDrop-apk`. Details are in `android/README_ANDROID.md`. Push a tag (for example `v1.9`) and the APK is attached to the release next to the Windows files.
