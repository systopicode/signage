"""Exercise the unpacked DEB with intercepted browser responses in a disposable profile."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch


def main(lib, chrome, output):
    sys.path.insert(0, str(lib))
    from browser import Browser
    paused = []
    loads = json.loads
    def observe(packet):
        event = loads(packet)
        if event.get("method") == "Fetch.requestPaused":
            paused.append(event)
        return event

    class TestBrowser(Browser):
        def call(self, method, **params):
            if method == "Page.navigate" and params["url"].startswith("https:"):
                super().call("Fetch.enable", patterns=[{"urlPattern":"*"}])
            return super().call(method, **params)

    def serve():
        while paused:
            event=paused.pop(0)
            req=event["params"]
            args=dict(channel=event["sessionId"],requestId=req["requestId"],wait=False)
            path=req["request"]["url"].removeprefix(origin)
            if path=="/redirect":
                b.call("Fetch.fulfillRequest",**args,responseCode=302,responseHeaders=[dict(name="Location",value=origin+"/down")])
            elif path=="/lost":
                b.call("Fetch.failRequest",**args,errorReason="ConnectionRefused")
            elif path!="/slow":
                html=b"<title>fixture</title><a href='#play'>Ready</a>"
                b.call("Fetch.fulfillRequest",**args,responseCode=200 if path=="/ready" else 503,
                       responseHeaders=[dict(name="Content-Type",value="text/html")],
                       body=base64.b64encode(html).decode())

    with tempfile.TemporaryDirectory() as work, patch("browser.json.loads",observe):
        os.environ["HOME"] = work
        origin="https://player.invalid"
        b = TestBrowser([chrome,"--headless","--kiosk","--no-first-run","--no-default-browser-check",
                         "--use-mock-keychain","--disable-background-networking","--no-proxy-server",
                         "--user-data-dir="+work+"/profile","about:blank"])
        def js(source):
            return b.call("Runtime.evaluate", expression=source, returnByValue=True)["result"]["value"]

        try:
            for width,height in [(1366,768),(820,1180),(390,844)]:
                b.call("Emulation.setDeviceMetricsOverride",width=width,height=height,deviceScaleFactor=1,mobile=True)
                b.call("Emulation.setTouchEmulationEnabled",enabled=True)
                b.show((lib/"offline.html").as_uri())
                for _ in range(80):
                    if js("document.readyState==='complete' && !!document.querySelector('#retry')"):
                        break
                    time.sleep(.04)
                time.sleep(.2)
                assert js("document.documentElement.scrollWidth<=innerWidth")
                assert js("getComputedStyle(document.querySelector('#retry')).cursor")== "none"
                js("window.hiddenCount=0;document.addEventListener('visibilitychange',()=>hiddenCount++);true")
                before = b.capture()
                (output/f"offline-{width}.jpg").write_bytes(before)
                x,y = js("const r=document.querySelector('#retry').getBoundingClientRect();[r.x+r.width/2,r.y+r.height/2]")
                b.call("Input.dispatchTouchEvent",type="touchStart",touchPoints=[dict(x=x,y=y)])
                b.call("Input.dispatchTouchEvent",type="touchEnd",touchPoints=[])
                time.sleep(.1)
                js("true")
                assert b.retry
                b.retry = False
                for path in ("/redirect","/down","/lost","/slow","/ready"):
                    now=time.monotonic()
                    url=origin+path
                    b.start_retry(url,False,now)
                    assert b.candidate
                    if path=="/slow":
                        assert not b.finish_retry(url,now+21) and not b.candidate
                        continue
                    ok=False
                    while b.candidate and time.monotonic()-now<8:
                        assert js("document.visibilityState==='visible' && hiddenCount===0")
                        serve()
                        ok=b.finish_retry(url,time.monotonic())
                        time.sleep(.04)
                    assert not b.candidate and ok == (path=="/ready"),path
                    if not ok:
                        assert not js("hiddenCount") and b.capture()==before
                b.call("Fetch.disable")
                assert js("location.pathname==='/ready' && document.visibilityState==='visible'")
                assert js("getComputedStyle(document.querySelector('a')).cursor")== "none"
                assert len([t for t in b.call("Target.getTargets")["targetInfos"] if t["type"]=="page"])==1
                print("PASS stable offline screen, touch, redirect, 503, timeout, recovery and pointer",width)
            b.start_retry(origin+"/slow",True,time.monotonic())
            b.show((lib/"offline.html").as_uri())
            assert not b.candidate
        finally:
            b.process.terminate()
            b.process.wait(timeout=8)



if __name__=="__main__":
    main(Path(sys.argv[1]).resolve(),sys.argv[2],Path(sys.argv[3]))
