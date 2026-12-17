"""One XFixes connection per kiosk, controlled through a private local socket."""
import ctypes as c
import os
from pathlib import Path
from socketserver import BaseRequestHandler, UnixStreamServer


class CursorRequest(BaseRequestHandler):
    def handle(self):
        self.request.settimeout(1)
        try:
            command = self.request.recv(1)
            if command in (b"0", b"1"):
                self.server.set_visible(command == b"1")
            elif command == b"!":
                if not self.server.visible:
                    self.server.refresh()
            elif command != b"?":
                return
            self.request.sendall(b"1" if self.server.visible else b"0")
        except OSError:
            # A disconnected client or failed write must not stop the kiosk.
            return


class CursorServer(UnixStreamServer):
    def __init__(self, path, marker, apply, refresh=lambda: None):
        self.marker = marker
        self.apply = apply
        self.refresh = refresh
        self.visible = True  # A new X client has no outstanding hide request.
        path.unlink(missing_ok=True)
        super().__init__(str(path), CursorRequest)
        if not marker.is_file():
            self.set_visible(False)

    def set_visible(self, visible):
        if visible == self.visible:
            return  # XFixes hide/show calls must be balanced.
        if visible:
            self.marker.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.marker.touch(mode=0o600)
        else:
            self.marker.unlink(missing_ok=True)
        self.apply(visible)
        self.visible = visible


def main():
    os.umask(0o077)
    x11 = c.CDLL("libX11.so.6")
    fixes = c.CDLL("libXfixes.so.3")
    x11.XOpenDisplay.restype = c.c_void_p
    display = c.c_void_p(x11.XOpenDisplay(None))
    if not display:
        raise SystemExit("Cannot open kiosk display")
    x11.XDefaultRootWindow.restype = c.c_ulong
    root = c.c_ulong(x11.XDefaultRootWindow(display))

    def apply(visible):
        change = fixes.XFixesShowCursor if visible else fixes.XFixesHideCursor
        change(display, root)
        x11.XSync(display, False)

    def refresh():
        # Nested Weston can keep the old sprite until the first pointer motion.
        # Refresh once, without clicking or moving a pressed/dragged pointer.
        root_id, child = c.c_ulong(), c.c_ulong()
        x, y, wx, wy, mask = c.c_int(), c.c_int(), c.c_int(), c.c_int(), c.c_uint()
        if not x11.XQueryPointer(display, root, *map(c.byref, (root_id,child,x,y,wx,wy,mask))):
            return
        if mask.value & 0x1f00:
            return
        step = -1 if x.value else 1
        for dx in (step, -step):
            x11.XWarpPointer(display, 0, 0, 0, 0, 0, 0, dx, 0)
        x11.XSync(display, False)

    path = Path(os.environ["RUNTIME_DIRECTORY"]) / "cursor.sock"
    marker = Path.home() / ".config/fluxo-r1/cursor-visible"
    with CursorServer(path, marker, apply, refresh) as server:
        while True:
            server.handle_request()  # Block until the next request, no polling.


if __name__ == "__main__":
    main()
