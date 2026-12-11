"""Chrome native-messaging host for QuickDrop.
Chrome starts this when the QuickDrop panel opens and closes it when the panel closes.
"""
import os, sys, json, struct, ctypes, re

os.chdir(os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)))

# Chrome talks to us over stdout, so nothing else may print there.
_out = sys.stdout.buffer
sys.stdout = open(os.devnull, "w")

import server


def send(obj):
    data = json.dumps(obj).encode("utf-8")
    _out.write(struct.pack("<I", len(data)) + data)
    _out.flush()


def read():
    raw = sys.stdin.buffer.read(4)
    if len(raw) < 4:
        return None
    n = struct.unpack("<I", raw)[0]
    return json.loads(sys.stdin.buffer.read(n).decode("utf-8"))


def hide_console():
    if os.name == "nt":
        try:
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 0)
        except Exception:
            pass


def open_folder(path):
    """Open a folder in Explorer and raise it above Chrome (Windows hides windows opened in the background)."""
    import time, threading

    def work():
        try:
            os.startfile(path)
            user32 = ctypes.windll.user32
            title = os.path.basename(path.rstrip("\\/"))
            enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
            user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
            user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
            for _ in range(15):
                time.sleep(0.2)
                found = []

                def cb(hwnd, _lp):
                    cls = ctypes.create_unicode_buffer(64)
                    user32.GetClassNameW(hwnd, cls, 64)
                    if cls.value == "CabinetWClass":
                        txt = ctypes.create_unicode_buffer(260)
                        user32.GetWindowTextW(hwnd, txt, 260)
                        if txt.value == title:
                            found.append(hwnd)
                    return True

                user32.EnumWindows(enum_proc(cb), 0)
                if found:
                    user32.keybd_event(0x12, 0, 0, 0)   # tap Alt so Windows allows the focus change
                    user32.keybd_event(0x12, 0, 2, 0)
                    user32.ShowWindow(found[0], 9)      # restore if minimized
                    user32.SetForegroundWindow(found[0])
                    return
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


# Files that are opened with the PC's default app. Everything else (programs, scripts,
# archives, web pages...) is only shown in its folder, never started, so a file sent by
# someone else can not run by accident.
OPEN_EXT = set((
    "mp4 mkv mov avi webm m4v wmv flv mpg mpeg 3gp ogv mp3 wav m4a aac ogg flac opus wma "
    "jpg jpeg png gif webp bmp tif tiff heic heif avif ico pdf txt md log csv json xml rtf "
    "doc docx xls xlsx ppt pptx odt ods odp").split())


def open_decision(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    return "open" if ext in OPEN_EXT else "reveal"


def open_item(item_id):
    """Open a file from the helper's list on this PC. Reply to the panel with what happened."""
    with server.lock:
        it = next((i for i in server.items if i["id"] == item_id and i["kind"] == "file"), None)
    if not it or not os.path.isfile(it["path"]):
        send({"type": "notice", "text": "That file is no longer on this PC. It may have been moved or deleted."})
        return
    if os.name != "nt":
        return
    try:
        if open_decision(it["path"]) == "open":
            os.startfile(it["path"])
        else:
            import subprocess
            subprocess.Popen('explorer /select,"%s"' % it["path"], creationflags=server.NO_WINDOW)
            send({"type": "notice", "text": "For safety this file type is not opened automatically. It is shown in its folder."})
    except OSError:
        send({"type": "notice", "text": "Windows could not open this file. It is shown in its folder instead."})
        try:
            import subprocess
            subprocess.Popen('explorer /select,"%s"' % it["path"], creationflags=server.NO_WINDOW)
        except OSError:
            pass


# ---------- registration with the browser (done by the installer, no admin needed) ----------
HOST_NAME = "com.quickdrop.host"
DEV_EXTENSION_ID = "chcnllhbkmbonkkpembhiddgioajggij"     # the ID the "key" in manifest.json gives
BROWSER_KEYS = (r"Software\Google\Chrome\NativeMessagingHosts",
                r"Software\Microsoft\Edge\NativeMessagingHosts",
                r"Software\BraveSoftware\Brave-Browser\NativeMessagingHosts",
                r"Software\Chromium\NativeMessagingHosts")
HOST_JSON = os.path.join(server.DATA, "host.json")


def host_manifest(exe_path, extension_ids):
    ids = [DEV_EXTENSION_ID] + [i for i in extension_ids if re.fullmatch(r"[a-p]{32}", i) and i != DEV_EXTENSION_ID]
    return {"name": HOST_NAME, "description": "QuickDrop helper", "path": exe_path, "type": "stdio",
            "allowed_origins": ["chrome-extension://%s/" % i for i in ids]}


def register(extension_ids):
    import winreg
    with open(HOST_JSON, "w", encoding="utf-8") as f:
        json.dump(host_manifest(sys.executable, extension_ids), f, indent=2)
    for key in BROWSER_KEYS:
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, key + "\\" + HOST_NAME)
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, HOST_JSON)
        winreg.CloseKey(k)


def unregister():
    import winreg
    for key in BROWSER_KEYS:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key + "\\" + HOST_NAME)
        except OSError:
            pass
    try:
        os.remove(HOST_JSON)
    except OSError:
        pass


def main():
    if "--register" in sys.argv and getattr(sys, "frozen", False):
        register([a.split("=", 1)[1] for a in sys.argv if a.startswith("--extension-id=")])
        return
    if "--unregister" in sys.argv and getattr(sys, "frozen", False):
        unregister()
        return
    hide_console()
    try:
        httpd = server.start_server()
    except OSError:
        send({"type": "error", "message":
              "Port %d is already in use. Close any old QuickDrop window (start.bat) and try again." % server.PORT})
        return
    send({"type": "started"})
    try:
        while True:
            msg = read()
            if msg is None or msg.get("cmd") == "stop":
                break
            if msg.get("cmd") == "open_received" and os.name == "nt":
                open_folder(server.RECEIVED)
            elif msg.get("cmd") == "open_file":
                open_item(str(msg.get("id", "")))
    finally:
        server.stop_server(httpd)


if __name__ == "__main__":
    main()
