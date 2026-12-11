"""One-time setup: lets the QuickDrop extension start and stop the helper by itself."""
import os, sys, json, shutil, subprocess

EXT_ID = "chcnllhbkmbonkkpembhiddgioajggij"
HOST = "com.quickdrop.host"
here = os.path.dirname(os.path.abspath(__file__))

if os.name != "nt":
    sys.exit("This installer is for Windows.")
import winreg

# 1. QR code library
try:
    import qrcode  # noqa: F401
except ImportError:
    print("Installing the QR code library...")
    subprocess.call([sys.executable, "-m", "pip", "install", "qrcode"])

# 2. remember where cloudflared is (Chrome may not know your PATH)
cf = shutil.which("cloudflared")
cfg_path = os.path.join(here, "config.json")
cfg = {}
try:
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)          # keep settings such as the folder you chose
except (OSError, ValueError):
    pass
cfg["cloudflared"] = cf or cfg.get("cloudflared")
with open(cfg_path, "w", encoding="utf-8") as f:
    json.dump(cfg, f, indent=2)
print("cloudflared:", cfg["cloudflared"] or "NOT FOUND (internet link will be off; install it with winget)")

# 3. launcher that runs host.py with this exact Python
bat = os.path.join(here, "host.bat")
with open(bat, "w", newline="\r\n") as f:
    f.write('@echo off\r\ncd /d "%s"\r\n"%s" "%s"\r\n' % (here, sys.executable, os.path.join(here, "host.py")))

# 4. tell Chrome about the helper
manifest = os.path.join(here, "host.json")
with open(manifest, "w", encoding="utf-8") as f:
    json.dump({
        "name": HOST,
        "description": "QuickDrop helper",
        "path": bat,
        "type": "stdio",
        "allowed_origins": ["chrome-extension://%s/" % EXT_ID],
    }, f, indent=2)

key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Google\Chrome\NativeMessagingHosts\%s" % HOST)
winreg.SetValueEx(key, "", 0, winreg.REG_SZ, manifest)
winreg.CloseKey(key)

print("\nDone. Now open chrome://extensions and reload QuickDrop.")
