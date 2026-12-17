"""Control only our own kiosk tab through inherited pipes. No debugging listener."""
import base64
import json
import os
from pathlib import Path
import select
import subprocess
import time

HERE = Path(__file__).resolve().parent


class Browser:
    def __init__(self, argv):
        reader, self.writer = os.pipe()
        self.reader, writer = os.pipe()
        self.process = subprocess.Popen(
            ["sh", "-c", f'exec 3<&{reader} 4>&{writer}; exec "$@"', "kiosk",
             *argv, "--remote-debugging-pipe"], pass_fds=(reader, writer))
        os.close(reader)
        os.close(writer)
        self.buffer = bytearray()
        self.sequence = 0
        self.menu = False
        self.retry = False
        self.unreachable = False
        self.session = None
        self.scroll = None
        targets = self.call("Target.getTargets")["targetInfos"]
        tab = next(t for t in targets if t["type"] == "page")
        self.session = self.call("Target.attachToTarget", targetId=tab["targetId"], flatten=True)["sessionId"]
        self.call("Page.enable")
        self.call("Runtime.enable")
        self.call("Runtime.addBinding", name="fluxoService", executionContextName="fluxo-kiosk")
        offline = json.dumps((HERE/"offline.html").as_uri())
        self.call("Page.addScriptToEvaluateOnNewDocument", worldName="fluxo-kiosk",
                  source=(HERE/"service.js").read_text().replace("__OFFLINE_URL__", offline))
        # Weston draws its own pointer inside X11. Hide both layers.
        self.cursor_script = None
        self.set_cursor((Path.home()/".config/fluxo-r1/cursor-visible").is_file())

    def set_cursor(self, visible):
        if (self.cursor_script is None) == visible:
            return
        if visible:
            self.call("Page.removeScriptToEvaluateOnNewDocument", identifier=self.cursor_script)
            self.cursor_script = None
            # Run once in all live frames, including a local configuration page.
            once = self.call("Page.addScriptToEvaluateOnNewDocument", worldName="fluxo-kiosk",
                             runImmediately=True, source="""
                document.adoptedStyleSheets = document.adoptedStyleSheets.filter(s => s !== globalThis.fluxoCursor);
                delete globalThis.fluxoCursor;
            """)
            self.call("Page.removeScriptToEvaluateOnNewDocument", identifier=once["identifier"])
        else:
            self.cursor_script = self.call("Page.addScriptToEvaluateOnNewDocument", worldName="fluxo-kiosk",
                                            runImmediately=True, source="""
                globalThis.fluxoCursor = new CSSStyleSheet();
                fluxoCursor.replaceSync('*, *::before, *::after { cursor: none !important; }');
                document.adoptedStyleSheets = [...document.adoptedStyleSheets, fluxoCursor];
            """)["identifier"]

    def receive(self):
        data = os.read(self.reader, 65536)
        if not data:
            raise EOFError("Chromium exited")
        self.buffer.extend(data)
        while b"\0" in self.buffer:
            packet, _, rest = self.buffer.partition(b"\0")
            self.buffer = rest
            event = json.loads(packet)
            if (event.get("method") == "Runtime.bindingCalled" and event.get("sessionId") == self.session
                    and event["params"].get("name") == "fluxoService" and event["params"]["payload"] == "menu"):
                self.menu = True
            if (event.get("method") == "Runtime.bindingCalled" and event.get("sessionId") == self.session
                    and event["params"].get("name") == "fluxoService" and event["params"]["payload"] == "retry"):
                self.retry = True
            if event.get("method") == "Page.frameNavigated" and event.get("sessionId") == self.session:
                frame = event["params"]["frame"]
                if not frame.get("parentId"):
                    self.unreachable = bool(frame.get("unreachableUrl"))
            if event.get("id") == self.sequence:
                self.reply = event

    def call(self, method, wait=True, **params):
        self.sequence += 1
        self.reply = None
        cmd = dict(id=self.sequence, method=method, params=params)
        if self.session:
            cmd["sessionId"] = self.session
        data = json.dumps(cmd).encode()+b"\0"
        while data:
            data = data[os.write(self.writer, data):]
        if not wait:
            return
        stop = time.monotonic()+8
        while self.reply is None:
            if not select.select([self.reader], [], [], max(0, stop-time.monotonic()))[0]:
                raise TimeoutError("Browser timeout")
            self.receive()
        if "result" not in self.reply:
            raise ValueError("Browser action unavailable.")
        return self.reply["result"]

    def show(self, url, scroll=True):
        self.retry = False
        self.unreachable = False
        if self.scroll:
            self.call("Page.removeScriptToEvaluateOnNewDocument", identifier=self.scroll)
            self.scroll = None
        if not scroll:
            self.scroll = self.call("Page.addScriptToEvaluateOnNewDocument", worldName="fluxo-kiosk",
                source="for (const type of ['touchmove','wheel']) addEventListener(type,e=>e.preventDefault(),{passive:false,capture:true});")["identifier"]
        # Navigation to our own HTTP listener must not block its event loop.
        self.call("Page.navigate", url=url, wait=False)

    def capture(self):
        frame = self.call("Page.getFrameTree")["frameTree"]["frame"]
        if frame.get("url","").startswith("file:") and "/pairing-" in frame["url"]:
            raise ValueError("Screenshots disabled during pairing.")
        rect = self.call("Page.getLayoutMetrics")["cssVisualViewport"]
        w, h = rect["clientWidth"], rect["clientHeight"]
        if not w or not h:
            raise ValueError("No visible image.")
        data = self.call("Page.captureScreenshot", format="jpeg", quality=78,
                         clip=dict(x=rect["pageX"], y=rect["pageY"], width=w, height=h,
                                   scale=min(1,1280/max(w,h))))["data"]
        if len(data) > 1048576:
            raise ValueError("Screenshot too large.")
        return base64.b64decode(data)
