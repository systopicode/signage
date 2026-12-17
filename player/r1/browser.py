"""Control the kiosk and one hidden recovery tab through private inherited pipes."""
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
        self.candidate = None
        targets = self.call("Target.getTargets")["targetInfos"]
        tab = next(t for t in targets if t["type"] == "page")
        self.target = tab["targetId"]
        self.attach(self.target)

    def attach(self, target):
        self.session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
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
        self.cancel_retry()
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
            if self.candidate and event.get("sessionId") == self.candidate[1]:
                if event.get("method") == "Page.frameNavigated" and not event["params"]["frame"].get("parentId"):
                    self.recovery_loaded = False
                elif event.get("method") == "Page.loadEventFired":
                    self.recovery_loaded = True
            if event.get("method") == "Page.frameNavigated" and event.get("sessionId") == self.session:
                frame = event["params"]["frame"]
                if not frame.get("parentId"):
                    self.unreachable = bool(frame.get("unreachableUrl"))
            if event.get("id") == self.sequence:
                self.reply = event

    def call(self, method, wait=True, channel=None, **params):
        self.sequence += 1
        self.reply = None
        cmd = dict(id=self.sequence, method=method, params=params)
        if self.session and not method.startswith("Target."):
            cmd["sessionId"] = channel or self.session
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

    def set_scrolling(self, scroll):
        if self.scroll:
            self.call("Page.removeScriptToEvaluateOnNewDocument", identifier=self.scroll)
            self.scroll = None
        if not scroll:
            self.scroll = self.call("Page.addScriptToEvaluateOnNewDocument", worldName="fluxo-kiosk",
                source="for (const type of ['touchmove','wheel']) addEventListener(type,e=>e.preventDefault(),{passive:false,capture:true});")["identifier"]

    def show(self, url, scroll=True):
        self.cancel_retry()
        self.retry = False
        self.unreachable = False
        self.set_scrolling(scroll)
        # Navigation to our own HTTP listener must not block its event loop.
        self.call("Page.navigate", url=url, wait=False)

    def cancel_retry(self):
        if self.candidate:
            target = self.candidate[0]
            self.candidate = None
            self.call("Target.closeTarget", targetId=target, wait=False)

    def start_retry(self, url, scroll, now):
        # A HEAD request can succeed even when Chromium gets an error page.
        # Keep the actual offline document in front until the real GET commits.
        if self.candidate or not url.startswith("https://"):
            return
        current = self.session, self.scroll, self.cursor_script
        target = None
        try:
            target = self.call("Target.createTarget", url="about:blank", background=True)["targetId"]
            self.scroll = None
            self.attach(target)
            self.set_scrolling(scroll)
            self.call("Page.navigate", url=url, wait=False)
            self.recovery_loaded = False
            self.candidate = (target, self.session, self.scroll, self.cursor_script, url, now+20)
        except (ValueError, KeyError, TimeoutError):
            if target:
                self.call("Target.closeTarget", targetId=target, wait=False)
        finally:
            self.session, self.scroll, self.cursor_script = current

    def finish_retry(self, url, now):
        if not self.candidate:
            return False
        target, session, scroll, cursor, original, deadline = self.candidate
        if original != url or now >= deadline:
            self.cancel_retry()
            return False
        if not self.recovery_loaded:
            return False
        try:
            frame = self.call("Page.getFrameTree", channel=session)["frameTree"]["frame"]
            if frame.get("unreachableUrl"):
                self.cancel_retry()
                return False
            if frame["url"] == "about:blank":
                return False
            if not frame["url"].startswith("https://"):
                self.cancel_retry()
                return False
            world = self.call("Page.createIsolatedWorld", channel=session, frameId=frame["id"],
                              worldName="fluxo-kiosk")["executionContextId"]
            state = self.call("Runtime.evaluate", channel=session, contextId=world, returnByValue=True,
                              timeout=500, expression="""[
                document.readyState, performance.getEntriesByType('navigation')[0]?.responseStatus
            ]""")["result"]["value"]
            if state[0] != "complete":
                return False
            if not state[1] or not 200 <= state[1] < 300 or state[1] in (204, 205):
                self.cancel_retry()
                return False
            self.call("Page.bringToFront", channel=session)
        except (KeyError, ValueError, TimeoutError):
            self.cancel_retry()
            return False
        previous = self.target
        self.target, self.session, self.scroll, self.cursor_script = target, session, scroll, cursor
        self.candidate = None
        self.unreachable = self.retry = False
        self.call("Target.closeTarget", targetId=previous, wait=False)
        return True

    def capture(self):
        frame = self.call("Page.getFrameTree")["frameTree"]["frame"]
        if frame.get("url","").startswith("file:") and "/pairing-" in frame["url"]:
            raise ValueError("Screenshots disabled during pairing.")
        rect = self.call("Page.getLayoutMetrics")["cssVisualViewport"]
        w, h = rect["clientWidth"], rect["clientHeight"]
        if not w or not h:
            raise ValueError("No visible image.")
        # Scaling a CDP clip can resize the live kiosk during capture.
        for quality in (78, 55, 32):
            data = self.call("Page.captureScreenshot", format="jpeg", quality=quality,
                             fromSurface=True, captureBeyondViewport=False)["data"]
            if len(data) <= 1048576:
                break
        else:
            raise ValueError("Screenshot too large.")
        return base64.b64decode(data)
