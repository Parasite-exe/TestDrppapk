"""QuickDrop helper - run this, then use the Chrome extension."""
import http.server, socketserver, os, socket, secrets, shutil
import subprocess, threading, re, json, time, io, sys, urllib.request, mimetypes
from urllib.parse import quote, urlparse, parse_qs

try:
    import qrcode, qrcode.image.svg
except ImportError:
    qrcode = None

PORT = 8080
ANDROID = bool(os.environ.get("QUICKDROP_ANDROID"))   # running inside the QuickDrop Android app
FROZEN = getattr(sys, "frozen", False)     # True when running as the installed QuickDrop Helper
BASE = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))   # where the program lives
RES = os.environ.get("QUICKDROP_RES") or getattr(sys, "_MEIPASS", BASE)   # files bundled inside the helper (phone.html)
# Installed: settings and temporary files go to %LOCALAPPDATA%\QuickDrop. From the folder: next to server.py.
DATA = os.environ.get("QUICKDROP_DATA") or (os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "QuickDrop") if FROZEN else BASE)
os.makedirs(DATA, exist_ok=True)
SHARED = os.path.join(DATA, "shared")      # copies of files you send (PC -> phone)


def downloads_dir():
    """The real Windows Downloads folder (follows OneDrive/relocated folders)."""
    if os.name == "nt":
        try:
            import ctypes, ctypes.wintypes as wt, uuid

            class GUID(ctypes.Structure):
                _fields_ = [("a", wt.DWORD), ("b", wt.WORD), ("c", wt.WORD), ("d", ctypes.c_ubyte * 8)]

            g = uuid.UUID("374DE290-123F-4565-9164-39C4925E467B")
            guid = GUID(g.time_low, g.time_mid, g.time_hi_version, (ctypes.c_ubyte * 8)(*g.bytes[8:]))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) == 0:
                path = out.value
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path:
                    return path
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Downloads")


CONFIG_FILE = os.path.join(DATA, "config.json")
_cfg = {}
try:
    with open(CONFIG_FILE, encoding="utf-8") as _f:
        _cfg = json.load(_f)
except (OSError, ValueError):
    pass



# files from your phone are saved here (default: Downloads\QuickDrop)
RECEIVED = _cfg.get("received_dir") or os.environ.get("QUICKDROP_RECEIVED") or os.path.join(downloads_dir(), "QuickDrop")
os.makedirs(SHARED, exist_ok=True)
try:
    os.makedirs(RECEIVED, exist_ok=True)
except OSError:
    RECEIVED = os.path.join(DATA, "received")
    os.makedirs(RECEIVED, exist_ok=True)

KEY = secrets.token_urlsafe(6)             # secret part of the phone page address
state = {"public": None, "tunnel": None, "stopping": False}
items = []
lock = threading.Lock()
NO_WINDOW = 0x08000000 if os.name == "nt" else 0   # never pop up a console window
PID_FILE = os.path.join(DATA, "tunnel.pid")
HOST_PID_FILE = os.path.join(DATA, "host.pid")

_bundled_cf = os.path.join(BASE, "cloudflared.exe")      # the installer puts it next to the helper
CLOUDFLARED = _cfg.get("cloudflared") or (_bundled_cf if os.path.isfile(_bundled_cf) else "cloudflared")
uploads = {}          # phone uploads in progress: uid -> {"path", "next"}
done_uploads = {}          # finished phone uploads: uid -> item id
cancelled_uploads = set()
up_lock = threading.Lock()
UID_RE = re.compile(r"^[a-z0-9]{8,40}$")


LAN_IP = None


def set_lan_ip(ip):
    global LAN_IP
    LAN_IP = ip or None


def set_public(url):
    """The Android app creates the internet link itself and tells the server about it."""
    state["public"] = url or None


def item_path(item_id):
    """Where a file from the list is stored on this device (used by the app's Open button)."""
    with lock:
        it = next((i for i in items if i["id"] == item_id and i["kind"] == "file"), None)
    return it["path"] if it and os.path.isfile(it["path"]) else None


def lan_ip():
    if LAN_IP:
        return LAN_IP
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "localhost"
    finally:
        s.close()


def safe_name(n):
    n = os.path.basename((n or "file").replace("\\", "/")).strip() or "file"
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", n)


def unique_path(folder, name):
    name = safe_name(name)
    base, ext = os.path.splitext(name)
    p = os.path.join(folder, name)
    i = 1
    while os.path.exists(p):
        p = os.path.join(folder, "%s (%d)%s" % (base, i, ext))
        i += 1
    return p


def add_item(direction, kind, name=None, path=None, text=None):
    it = {
        "id": secrets.token_hex(6), "dir": direction, "kind": kind,
        "name": name, "path": path, "text": text, "time": time.time(),
        "size": os.path.getsize(path) if path else len(text.encode("utf-8")),
    }
    with lock:
        items.append(it)
    return it


def public(it):
    d = {k: it[k] for k in ("id", "dir", "kind", "name", "text", "size", "time")}
    d["thumb"] = bool(it.get("thumb"))
    d["preview"] = it.get("preview")
    return d


def qr_svg(text):
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue()


TEXT_EXT = {".txt", ".md", ".log", ".csv", ".json", ".xml", ".yml", ".yaml", ".ini", ".cfg", ".conf", ".py",
            ".js", ".ts", ".css", ".html", ".htm", ".java", ".c", ".cpp", ".h", ".cs", ".go", ".rs", ".php",
            ".sh", ".bat", ".sql", ".rtf", ".tsv"}


def inline_type(name):
    ext = os.path.splitext(name)[1].lower()
    if ext in TEXT_EXT:
        return "text/plain; charset=utf-8"      # html and scripts are shown as text, never run
    guess = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return guess


def phone_page():
    with open(os.path.join(RES, "phone.html"), "rb") as f:
        return f.read()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"      # keep-alive: no new connection per request
    timeout = 300

    def setup(self):
        super().setup()
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4 * 1024 * 1024)
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
        except OSError:
            pass

    def log_message(self, *a):
        pass

    # ---------- helpers ----------
    def via_proxy(self):
        """True when the request came in through an internet tunnel (they all add one of these headers)."""
        return any(h in self.headers for h in ("Cf-Connecting-Ip", "Cf-Ray", "X-Forwarded-For",
                                               "X-Forwarded-Host", "X-Forwarded-Proto", "Forwarded", "X-Real-Ip"))

    def admin(self):
        local = self.client_address[0] in ("127.0.0.1", "::1")
        tunneled = self.via_proxy()
        token = os.environ.get("QUICKDROP_TOKEN")     # Android app: only its own page knows this
        ok = (local and not tunneled and self.headers.get("X-QuickDrop") == "1"
              and (not token or self.headers.get("X-QuickDrop-Token") == token))
        if not ok:
            self.send_error(403)
        return ok

    def send_bytes(self, data, ctype, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, obj, code=200):
        self.send_bytes(json.dumps(obj).encode("utf-8"), "application/json", code)

    def read_json(self):
        n = min(int(self.headers.get("Content-Length", 0)), 1024 * 1024)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return {}

    def save_body(self, folder, name):
        os.makedirs(folder, exist_ok=True)       # the folder may have been deleted since start-up
        path = unique_path(folder, name)
        left = int(self.headers.get("Content-Length", 0))
        with open(path, "wb") as f:
            while left > 0:
                chunk = self.rfile.read(min(1024 * 1024, left))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        if left > 0:                    # connection dropped: do not keep a half file
            os.remove(path)
            raise ConnectionError("incomplete upload")
        return path

    def handle_chunk(self, q):
        """Phone uploads arrive as pieces (several at once, written at their offset),
        so a dropped connection only repeats one piece and the link is kept busy."""
        try:
            uid = q["uid"][0]
            i = int(q["i"][0])
            n = int(q["n"][0])
            cs = int(q["cs"][0])
        except (KeyError, IndexError, ValueError):
            return self.send_error(400)
        name = q.get("name", ["file"])[0]
        if not UID_RE.match(uid) or n < 1 or not 0 <= i < n or not 1 <= cs <= 64 * 1024 * 1024:
            return self.send_error(400)
        length = int(self.headers.get("Content-Length", 0))
        if length > cs:
            return self.send_error(400)
        data = bytearray()
        while len(data) < length:
            part = self.rfile.read(min(1024 * 1024, length - len(data)))
            if not part:
                break
            data += part
        if len(data) != length:
            return                      # connection dropped mid-piece; the phone will retry it
        finished = None
        with up_lock:
            if uid in cancelled_uploads:
                return self.send_json({"ok": False, "cancelled": True})
            if uid not in done_uploads:
                os.makedirs(RECEIVED, exist_ok=True)   # recreate the folder if it was deleted
                up = uploads.get(uid)
                if up is not None and not os.path.exists(up["path"]):
                    uploads.pop(uid, None)         # the half-written file vanished (folder deleted mid-upload)
                    return self.send_json({"ok": False, "error": "restart"}, 410)
                if up is None:
                    path = os.path.join(RECEIVED, ".part-" + uid)
                    open(path, "wb").close()
                    up = uploads[uid] = {"path": path, "got": set()}
                with open(up["path"], "r+b") as f:
                    f.seek(i * cs)
                    f.write(data)
                up["got"].add(i)
                if len(up["got"]) == n:
                    finished = uploads.pop(uid)
                    done_uploads[uid] = None
        if finished:
            os.makedirs(RECEIVED, exist_ok=True)
            final = unique_path(RECEIVED, name)
            shutil.move(finished["path"], final)
            it = add_item("in", "file", os.path.basename(final), final)
            with up_lock:
                done_uploads[uid] = it["id"]
            print("Received file:", os.path.basename(final))
        self.send_json({"ok": True, "id": done_uploads.get(uid)})

    def serve_app(self, p):
        """The QuickDrop panel page for the Android app. Only the phone itself may load it."""
        local = self.client_address[0] in ("127.0.0.1", "::1")
        if not local or self.via_proxy():
            return self.send_error(403)
        name = p[5:].strip("/") or "app.html"
        if name not in ("app.html", "app.css", "app.js", "chrome-shim.js", "logo.svg"):
            return self.send_error(404)
        try:
            with open(os.path.join(RES, name), "rb") as f:
                data = f.read()
        except OSError:
            return self.send_error(404)
        ctype = (mimetypes.guess_type(name)[0] or "application/octet-stream")
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # ---------- GET ----------
    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        try:
            if p == "/api/info":
                if self.admin():
                    self.send_json({"lan": "http://%s:%d" % (lan_ip(), PORT),
                                    "public": state["public"], "key": KEY,
                                    "qr": qrcode is not None, "received": RECEIVED})
            elif p == "/api/items":
                if self.admin():
                    with lock:
                        self.send_json([public(i) for i in items])
            elif p == "/qr":
                text = parse_qs(u.query).get("text", [""])[0]
                if qrcode and text:
                    self.send_bytes(qr_svg(text), "image/svg+xml")
                else:
                    self.send_error(404)
            elif p == "/app" or p.startswith("/app/"):
                self.serve_app(p)
            elif p.startswith("/d/"):
                self.download(p[3:])
            elif p.startswith("/o/"):
                self.download(p[3:], inline=True)      # open in the browser without saving
            elif p.startswith("/t/"):
                self.send_thumb(p[3:])
            elif p in ("/p/" + KEY, "/p/" + KEY + "/"):
                self.send_bytes(phone_page(), "text/html; charset=utf-8")
            elif p == "/p/" + KEY + "/sent":
                with lock:
                    self.send_json([public(i) for i in items if i["dir"] == "in"])
            elif p == "/p/" + KEY + "/alive":
                ids = set(parse_qs(u.query).get("ids", [""])[0].split(","))
                with lock:
                    alive = [i["id"] for i in items if i["dir"] == "in" and i["id"] in ids]
                self.send_json({"alive": alive})
            elif p == "/p/" + KEY + "/result":
                uid = parse_qs(u.query).get("uid", [""])[0]
                self.send_json({"id": done_uploads.get(uid)})
            elif p == "/p/" + KEY + "/items":
                with lock:
                    self.send_json([public(i) for i in items if i["dir"] == "out"])
            else:
                self.send_error(404)
        except (ConnectionError, OSError):
            pass

    def send_thumb(self, item_id):
        with lock:
            it = next((i for i in items if i["id"] == item_id), None)
        data = it.get("thumb") if it else None
        if not data:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=3600")
        self.end_headers()
        self.wfile.write(data)

    def download(self, item_id, inline=False):
        with lock:
            it = next((i for i in items if i["id"] == item_id and i["kind"] == "file"), None)
        if not it or not os.path.isfile(it["path"]):
            return self.send_error(404)
        size = os.path.getsize(it["path"])
        start, end = 0, size - 1
        code = 200
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", "").strip())
        if m and (m.group(1) or m.group(2)):        # resume / partial download
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:                                   # last N bytes
                start = max(0, size - int(m.group(2)))
            if start >= size or start > end:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % size)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            code = 206
        count = end - start + 1
        self.send_response(code)
        ctype = "application/octet-stream"
        if inline:
            ctype = inline_type(it["name"])
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(count))
        if code == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.send_header("Content-Disposition",
                         ("inline" if inline else "attachment") + "; filename*=UTF-8''" + quote(it["name"]))
        if inline:                      # shown as a plain document: no scripts can run from a shared file
            self.send_header("Content-Security-Policy", "sandbox")
            self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(it["path"], "rb") as f:
            try:                                    # zero-copy from disk to the network card
                self.connection.sendfile(f, offset=start, count=count)
            except (AttributeError, NotImplementedError):
                f.seek(start)
                left = count
                while left > 0:
                    chunk = f.read(min(4 * 1024 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)

    def do_HEAD(self):
        if self.path.startswith("/d/"):
            self.download(urlparse(self.path).path[3:])
        elif self.path.startswith("/o/"):
            self.download(urlparse(self.path).path[3:], inline=True)
        else:
            self.send_error(404)

    def fetch_url(self, url):
        """Download an image that was dragged from a web page (the browser did not hand over the file)."""
        if not re.match(r"^https?://", url, re.I):
            return self.send_error(400)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                ctype = r.headers.get_content_type()
                if not ctype.startswith("image/"):
                    return self.send_error(415)
                name = os.path.basename(urlparse(url).path) or "image"
                if not os.path.splitext(name)[1]:
                    name += mimetypes.guess_extension(ctype) or ".jpg"
                path = unique_path(SHARED, name)
                left = 500 * 1024 * 1024
                with open(path, "wb") as f:
                    while left > 0:
                        chunk = r.read(min(1024 * 1024, left))
                        if not chunk:
                            break
                        f.write(chunk)
                        left -= len(chunk)
        except Exception:
            return self.send_error(502)
        self.send_json(public(add_item("out", "file", os.path.basename(path), path)))

    # ---------- POST ----------
    def do_POST(self):
        u = urlparse(self.path)
        p = u.path
        name = parse_qs(u.query).get("name", ["file"])[0]
        try:
            if p == "/api/upload":
                if self.admin():
                    path = self.save_body(SHARED, name)
                    self.send_json(public(add_item("out", "file", os.path.basename(path), path)))
            elif p == "/api/text":
                if self.admin():
                    t = str(self.read_json().get("text", "")).strip()
                    if t:
                        self.send_json(public(add_item("out", "text", text=t)))
                    else:
                        self.send_error(400)
            elif p == "/api/thumb":
                if self.admin():
                    q = parse_qs(u.query)
                    iid = q.get("id", [""])[0]
                    kind = q.get("kind", ["img"])[0]
                    n = int(self.headers.get("Content-Length", 0))
                    if n > 300 * 1024:
                        return self.send_error(413)
                    body = self.rfile.read(n)
                    with lock:
                        it = next((i for i in items if i["id"] == iid), None)
                        if it:
                            if kind == "text":
                                it["preview"] = body.decode("utf-8", "replace")[:500]
                            else:
                                it["thumb"] = body
                    self.send_json({"ok": bool(it)})
            elif p == "/api/fetch_url":
                if self.admin():
                    self.fetch_url(str(self.read_json().get("url", "")))
            elif p == "/api/delete":
                if self.admin():
                    iid = self.read_json().get("id")
                    with lock:
                        it = next((i for i in items if i["id"] == iid), None)
                        if it:
                            items.remove(it)
                    if it and it["dir"] == "out" and it["path"] and os.path.isfile(it["path"]):
                        try:
                            os.remove(it["path"])
                        except OSError:
                            pass
                    self.send_json({"ok": True})
            elif p == "/p/" + KEY + "/chunk":
                self.handle_chunk(parse_qs(u.query))
            elif p == "/p/" + KEY + "/cancel":
                uid = parse_qs(u.query).get("uid", [""])[0]
                if UID_RE.match(uid):
                    with up_lock:
                        cancelled_uploads.add(uid)
                        up = uploads.pop(uid, None)
                    if up:
                        try:
                            os.remove(up["path"])
                        except OSError:
                            pass
                self.send_json({"ok": True})
            elif p == "/p/" + KEY + "/thumb":
                q = parse_qs(u.query)
                iid = q.get("id", [""])[0]
                kind = q.get("kind", ["img"])[0]
                n = int(self.headers.get("Content-Length", 0))
                if n > 300 * 1024:
                    return self.send_error(413)
                body = self.rfile.read(n)
                with lock:
                    it = next((i for i in items if i["id"] == iid and i["dir"] == "in"), None)
                    if it:
                        if kind == "text":
                            it["preview"] = body.decode("utf-8", "replace")[:500]
                        else:
                            it["thumb"] = body
                self.send_json({"ok": bool(it)})
            elif p == "/p/" + KEY + "/remove":
                iid = parse_qs(u.query).get("id", [""])[0]
                with lock:
                    it = next((i for i in items if i["id"] == iid and i["dir"] == "in"), None)
                    if it:
                        items.remove(it)
                if it and it["path"] and os.path.isfile(it["path"]):
                    try:
                        os.remove(it["path"])           # the file the phone just sent is deleted from the PC
                    except OSError:
                        pass
                self.send_json({"ok": True, "removed": bool(it)})
            elif p == "/p/" + KEY + "/text":
                t = str(self.read_json().get("text", "")).strip()
                if t:
                    it = add_item("in", "text", text=t)
                    self.send_json({"ok": True, "id": it["id"]})
                else:
                    self.send_error(400)
            else:
                self.send_error(404)
        except ConnectionError:
            pass
        except OSError as e:
            print("Server error:", e)
            try:
                self.send_json({"ok": False, "error": "The PC could not save the file."}, 500)
            except OSError:
                pass


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = (os.name != "nt")
    request_queue_size = 64


def kill_stale_helper():
    """A helper left over from an earlier Chrome session must never keep serving: stop it (and its tunnel)."""
    if ANDROID:
        return
    try:
        with open(HOST_PID_FILE) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return
    if pid == os.getpid():
        return
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid], capture_output=True,
                                 text=True, creationflags=NO_WINDOW).stdout.lower()
            if "python" in out:
                subprocess.run(["taskkill", "/PID", str(pid), "/F", "/T"], capture_output=True,
                               creationflags=NO_WINDOW)
                time.sleep(1)
        else:
            os.kill(pid, 15)
            time.sleep(0.5)
    except OSError:
        pass


def kill_stale_tunnel():
    """Stop a cloudflared left over from a helper that was killed."""
    if ANDROID:
        return
    try:
        with open(PID_FILE) as f:
            pid = int(f.read().strip())
        os.remove(PID_FILE)
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid], capture_output=True,
                                 text=True, creationflags=NO_WINDOW).stdout.lower()
            if "cloudflared" in out:
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                               creationflags=NO_WINDOW)
    except (OSError, ValueError):
        pass


def tunnel_once(protocol):
    """Run cloudflared until it exits. Returns None if it is not installed, else True if a link was made."""
    try:
        p = subprocess.Popen(
            [CLOUDFLARED, "tunnel", "--no-autoupdate", "--protocol", protocol,
             "--url", "http://127.0.0.1:%d" % PORT],
            stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            text=True, creationflags=NO_WINDOW)
    except OSError:
        print("cloudflared not found - internet link disabled (LAN still works).")
        return None
    state["tunnel"] = p
    try:
        with open(PID_FILE, "w") as f:
            f.write(str(p.pid))
    except OSError:
        pass

    def watchdog():                     # no link after 25 s: this protocol does not work here
        for _ in range(25):
            time.sleep(1)
            if state["public"] or p.poll() is not None or state["stopping"]:
                return
        p.terminate()

    threading.Thread(target=watchdog, daemon=True).start()
    got = False
    for line in p.stderr:
        m = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
        if m and not state["public"]:
            state["public"] = m.group(0)
            got = True
            print("Internet link ready (%s)." % protocol)
    p.wait()
    return got


def run_tunnel():
    """QUIC (UDP) is usually much faster than http2 on weak or lossy upload lines, so try it
    first and fall back to http2 if this network blocks it. Remembers whichever worked."""
    order = ["quic", "http2"]
    failures = 0
    while not state["stopping"]:
        proto = order[0]
        started = time.time()
        got = tunnel_once(proto)
        if got is None:
            return
        state["public"] = None
        if state["stopping"]:
            return
        if got and time.time() - started > 20:
            failures = 0                # it worked for a while; keep this protocol
        else:
            failures += 1
            order.reverse()             # this protocol failed: try the other one
            if failures >= 6:
                return
        time.sleep(2)


def start_server():
    """Start the web server and the internet tunnel. Raises OSError if the port is busy."""
    kill_stale_helper()
    try:
        with open(HOST_PID_FILE, "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass
    httpd = Server(("0.0.0.0", PORT), Handler)
    state["stopping"] = False
    uploads.clear()
    done_uploads.clear()
    cancelled_uploads.clear()
    for f in os.listdir(RECEIVED):
        if f.startswith(".part-"):
            try:
                os.remove(os.path.join(RECEIVED, f))
            except OSError:
                pass
    for f in os.listdir(SHARED):          # old copies of shared files; their links are dead now
        try:
            os.remove(os.path.join(SHARED, f))
        except OSError:
            pass
    kill_stale_tunnel()
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    if not os.environ.get("QUICKDROP_NO_TUNNEL"):
        threading.Thread(target=run_tunnel, daemon=True).start()
    return httpd


def stop_server(httpd):
    state["stopping"] = True
    try:
        httpd.shutdown()
        httpd.server_close()
    except OSError:
        pass
    t = state["tunnel"]
    if t:
        t.terminate()
    state["tunnel"] = None
    state["public"] = None
    for f in (PID_FILE, HOST_PID_FILE):
        try:
            os.remove(f)
        except OSError:
            pass


if __name__ == "__main__":
    print("QuickDrop helper (manual mode)")
    print("  Same WiFi address : http://%s:%d" % (lan_ip(), PORT))
    print("  Sent files folder : " + SHARED)
    print("  Received folder   : " + RECEIVED)
    if qrcode is None:
        print("  QR codes are OFF. Run:  pip install qrcode")
    httpd = start_server()
    print("Running. Keep this window open. Press Ctrl+C to stop.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        stop_server(httpd)
