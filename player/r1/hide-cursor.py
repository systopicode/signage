"""Hide the X11 cursor while this kiosk session holds the connection."""
import ctypes as c

x11 = c.CDLL("libX11.so.6")
fixes = c.CDLL("libXfixes.so.3")
x11.XOpenDisplay.restype = c.c_void_p
display = c.c_void_p(x11.XOpenDisplay(None))
if not display:
    raise SystemExit("Cannot open kiosk display")
x11.XDefaultRootWindow.restype = c.c_ulong
root = c.c_ulong(x11.XDefaultRootWindow(display))
fixes.XFixesHideCursor(display, root)
x11.XSync(display, False)
# No polling. X restores the cursor when systemd closes this session.
event = (c.c_long * 24)()
while True:
    x11.XNextEvent(display, c.byref(event))
