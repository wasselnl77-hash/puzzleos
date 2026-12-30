# From Coal (tests/desktop.py), MIT licence, https://github.com/wasselnl77-hash/coal
"""A pretend Wayland desktop for one program: it checks what the program says, sends it a mouse and keys, and keeps its picture."""
import os, socket, struct, subprocess, sys, tempfile, time, zlib, array, ctypes

GLOBALS = [("wl_compositor", 4), ("wl_shm", 1), ("xdg_wm_base", 2), ("wl_seat", 7), ("zxdg_decoration_manager_v1", 1), ("wp_cursor_shape_manager_v1", 1), ("wl_output", 4), ("wl_data_device_manager", 3)]

def keymap(layout=b"de"):
    """The text a real desktop sends, made by the library all of them use."""
    x = ctypes.CDLL("libxkbcommon.so.0")
    class Names(ctypes.Structure): _fields_ = [(n, ctypes.c_char_p) for n in ("rules", "model", "layout", "variant", "options")]
    for f in (x.xkb_context_new, x.xkb_keymap_new_from_names): f.restype = ctypes.c_void_p
    x.xkb_keymap_new_from_names.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
    x.xkb_keymap_get_as_string.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x.xkb_keymap_get_as_string.restype = ctypes.c_char_p
    return x.xkb_keymap_get_as_string(x.xkb_keymap_new_from_names(x.xkb_context_new(0), ctypes.byref(Names(b"evdev", b"pc105", layout, b"", b"")), 0), 1)

class Desktop:
    def __init__(self, argv, layout=b"de", bars=True, shapes=True, **more):
        self.dir = tempfile.mkdtemp()
        s = socket.socket(socket.AF_UNIX); s.bind(self.dir + "/wayland-t"); s.listen(1)
        env = dict(os.environ, XDG_RUNTIME_DIR=self.dir, WAYLAND_DISPLAY="wayland-t", **more.pop("env", {}))
        self.program = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **more)
        s.settimeout(5); self.sock, _ = s.accept(); self.sock.settimeout(5)
        self.layout, self.bars, self.shapes = layout, bars, shapes
        self.asked = []; self.offer = 0xFF000000; self.theirs = b""; self.source = 0; self.kinds = {}; self.arrow = False; self.limits = {}
        self.what = {1: "wl_display"}; self.data = b""; self.fds = []; self.shows = 0; self.pool = None; self.title = self.app = None
        self.size = None; self.cursor = 0; self.damage = []; self.gone = False; self.serial = 100
        self.ids = {}
    def event(self, obj, op, body=b"", fd=None):
        msg = struct.pack("<II", obj, (len(body) + 8) << 16 | op) + body
        extra = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))] if fd is not None else []
        self.sock.sendmsg([msg], extra)
    def string(self, t):
        b = t.encode() + b"\0"
        return struct.pack("<I", len(b)) + b + b"\0" * (-len(b) % 4)
    def read(self, wait=0.3):
        """Answers everything the program says until it is quiet."""
        self.sock.settimeout(wait)
        while True:
            try: data, anc, _, _ = self.sock.recvmsg(65536, 1024)
            except (TimeoutError, socket.timeout): return
            except ConnectionResetError: data = b""
            if not data: self.gone = True; return
            for level, kind, raw in anc: self.fds += list(array.array("i", raw[:len(raw) // 4 * 4]))
            self.data += data
            while len(self.data) >= 8:
                obj, head = struct.unpack("<II", self.data[:8]); n = head >> 16
                assert n >= 8 and n % 4 == 0, f"a message with {n} bytes"
                if len(self.data) < n: break
                body, self.data = self.data[8:n], self.data[n:]
                self.request(obj, head & 0xFFFF, body)
    def text_at(self, b, at):
        n = struct.unpack_from("<I", b, at)[0]
        t = b[at + 4:at + 4 + n]; assert t.endswith(b"\0"), "a text without its end"
        return t[:-1].decode(), at + 4 + n + (-n % 4)
    def new(self, i, kind):
        assert i not in self.what and i == max(k for k in self.what if k < 0xFF000000) + 1, f"{i} is no good number for a new {kind}"
        self.what[i] = kind; self.ids[kind] = i
    def request(self, obj, op, b):
        kind = self.what[obj]; u = lambda k: struct.unpack_from("<I", b, k * 4)[0]
        if kind == "wl_display" and op == 0: self.new(u(0), "wl_callback"); self.event(u(0), 0, struct.pack("<I", 1)); self.event(1, 1, struct.pack("<I", u(0)))
        elif kind == "wl_display" and op == 1:
            self.new(u(0), "wl_registry")
            for k, (name, v) in enumerate(GLOBALS):
                if (self.bars or "decoration" not in name) and (self.shapes or "cursor" not in name): self.event(u(0), 0, struct.pack("<I", k + 1) + self.string(name) + struct.pack("<I", v))
        elif kind == "wl_registry":
            name, at = self.text_at(b, 4); v, i = struct.unpack_from("<II", b, at)
            assert GLOBALS[u(0) - 1][0] == name and v <= GLOBALS[u(0) - 1][1]
            self.new(i, name)
            if name == "wl_seat": self.event(i, 0, struct.pack("<I", 3)); self.event(i, 1, self.string("seat0"))
            if name == "wl_shm": [self.event(i, 0, struct.pack("<I", f)) for f in (0, 1)]
        elif (kind, op) == ("wl_compositor", 0): self.new(u(0), "wl_surface")
        elif (kind, op) == ("wl_shm", 0):
            self.new(u(0), "wl_shm_pool"); self.pool = (self.fds.pop(0), u(1))
            assert os.fstat(self.pool[0]).st_size >= self.pool[1]
        elif (kind, op) == ("wl_shm_pool", 0):
            self.new(u(0), "wl_buffer"); assert u(4) == u(2) * 4 and u(1) + u(4) * u(3) <= self.pool[1]
            if u(5) == 1: self.size = (u(2), u(3)); assert u(1) == 0
        elif (kind, op) == ("wl_buffer", 0): assert self.attached != obj; self.what[obj] = "gone"
        elif (kind, op) == ("xdg_wm_base", 2): self.new(u(0), "xdg_surface"); self.ids["xdg_for"] = u(1)
        elif (kind, op) == ("xdg_wm_base", 3): self.pong = u(0)
        elif (kind, op) == ("xdg_surface", 1): self.new(u(0), "xdg_toplevel")
        elif (kind, op) == ("xdg_surface", 4): self.configured = u(0)
        elif (kind, op) == ("xdg_toplevel", 2): self.title = self.text_at(b, 0)[0]
        elif (kind, op) == ("xdg_toplevel", 3): self.app = self.text_at(b, 0)[0]
        elif (kind, op) == ("xdg_toplevel", 5): self.dragged = u(1)
        elif (kind, op) == ("xdg_toplevel", 6): self.dragged = u(1); self.asked.append(("resize", u(2)))
        elif kind == "xdg_toplevel" and op in (7, 8): self.limits[op] = (u(0), u(1))
        elif kind == "xdg_toplevel" and op in (9, 10, 13): self.asked.append({9: "big", 10: "small again", 13: "away"}[op])
        elif (kind, op) == ("wl_data_device_manager", 0): self.new(u(0), "source"); self.source = u(0); self.kinds[u(0)] = []
        elif (kind, op) == ("wl_data_device_manager", 1): self.new(u(0), "device")
        elif (kind, op) == ("source", 0): self.kinds[obj].append(self.text_at(b, 0)[0])
        elif (kind, op) == ("source", 1): self.what[obj] = "gone"
        elif (kind, op) == ("device", 1): assert self.serial - 1 <= u(1) <= self.serial, "copying needs the last key or button"; self.selected = u(0)
        elif (kind, op) == ("offer", 1):
            assert obj == self.offer and self.text_at(b, 0)[0] == "text/plain;charset=utf-8"
            f = self.fds.pop(0)
            if self.theirs is not None: os.write(f, self.theirs); os.close(f)
        elif (kind, op) == ("offer", 2): self.what[obj] = "gone"
        elif (kind, op) == ("wl_pointer", 0): self.arrow = self.what[u(1)] == "wl_surface"
        elif (kind, op) == ("zxdg_decoration_manager_v1", 1): self.new(u(0), "decoration")
        elif (kind, op) == ("wl_seat", 0): self.new(u(0), "wl_pointer")
        elif (kind, op) == ("wl_seat", 1):
            self.new(u(0), "wl_keyboard"); t = keymap(self.layout) + b"\0"
            f = tempfile.TemporaryFile(); f.write(t); f.flush()
            self.event(u(0), 0, struct.pack("<II", 1, len(t)), f.fileno()); self.event(u(0), 5, struct.pack("<II", 25, 150))
        elif (kind, op) == ("wp_cursor_shape_manager_v1", 1): self.new(u(0), "cursor")
        elif (kind, op) == ("cursor", 1): self.cursor = u(1)
        elif (kind, op) == ("wl_surface", 1): self.attached = u(0)
        elif (kind, op) == ("wl_surface", 9): self.damage.append(struct.unpack("<4I", b))
        elif (kind, op) == ("wl_surface", 6):
            if obj != self.ids["xdg_for"]: return
            if not hasattr(self, "first"): self.first = 1; self.event(self.ids["xdg_toplevel"], 0, struct.pack("<III", 0, 0, 0)); self.event(self.ids["xdg_surface"], 0, struct.pack("<I", 7))
            else: assert self.configured >= 7; self.shows += 1
        elif (kind, op) == ("decoration", 1): assert u(0) == 2
        else: raise AssertionError(f"unknown request {op} to {kind}")
    def fixed(self, *xy): return b"".join(struct.pack("<i", round(v * 256)) for v in xy)
    def enter(self, x, y): self.event(self.ids["wl_pointer"], 0, struct.pack("<II", 5, self.ids["wl_surface"]) + self.fixed(x, y)); self.read()
    def move(self, x, y): self.event(self.ids["wl_pointer"], 2, struct.pack("<I", 1) + self.fixed(x, y)); self.read(0.1)
    def button(self, down, which=272): self.serial += 1; self.event(self.ids["wl_pointer"], 3, struct.pack("<IIII", self.serial, 1, which, down)); self.read(0.1)
    def click(self, x, y): self.move(x, y); self.button(1); self.button(0)
    def wheel(self, much): self.event(self.ids["wl_pointer"], 4, struct.pack("<II", 1, 0) + self.fixed(much)); self.read(0.1)
    def mods(self, held, group=0): self.event(self.ids["wl_keyboard"], 4, struct.pack("<IIIII", 1, held, 0, 0, group))
    def key(self, code, held=0):
        self.mods(held)
        for down in (1, 0): self.serial += 1; self.event(self.ids["wl_keyboard"], 3, struct.pack("<IIII", self.serial, 1, code, down))
        self.mods(0); self.read(0.1)
    def resize(self, w, h, *states):
        """What a desktop says when somebody pulls at the edge."""
        self.configures = getattr(self, "configures", 7) + 1
        self.event(self.ids["xdg_toplevel"], 0, struct.pack("<III", w, h, 4 * len(states)) + b"".join(struct.pack("<I", s) for s in states))
        self.event(self.ids["xdg_surface"], 0, struct.pack("<I", self.configures)); self.read(0.2); assert self.configured == self.configures
    def pasted(self, kind="UTF8_STRING"):
        """What another program gets when it pastes."""
        assert kind in self.kinds[self.selected]
        r, w = os.pipe(); self.event(self.selected, 1, self.string(kind), w); os.close(w); t = b""
        while part := os.read(r, 65536): t += part
        os.close(r); return t.decode()
    def copied(self, t, kinds=("image/png", "UTF8_STRING", "text/plain;charset=utf-8", "text/plain")):
        """Another program copied something."""
        if self.source and self.what[self.source] == "source": self.event(self.source, 2)
        self.theirs = t.encode() if t is not None else None; self.offer += 1; self.what[self.offer] = "offer"; d = self.ids["device"]
        self.event(d, 0, struct.pack("<I", self.offer))
        for k in kinds: self.event(self.offer, 0, self.string(k))
        self.event(d, 5, struct.pack("<I", self.offer)); self.read(0.1)
    def ping(self): self.event(self.ids["xdg_wm_base"], 0, struct.pack("<I", 4242)); self.read(0.1); return getattr(self, "pong", 0) == 4242
    def close(self): self.event(self.ids["xdg_toplevel"], 1); self.read(0.5)
    def pixels(self): return os.pread(self.pool[0], self.size[0] * self.size[1] * 4, 0)
    def at(self, x, y): b = self.pixels(); i = (y * self.size[0] + x) * 4; return b[i + 2] << 16 | b[i + 1] << 8 | b[i]
    def png(self, path):
        w, h = self.size; b = self.pixels(); rows = b"".join(b"\0" + b"".join(b[i + 2:i + 3] + b[i + 1:i + 2] + b[i:i + 1] for i in range(y * w * 4, (y + 1) * w * 4, 4)) for y in range(h))
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
