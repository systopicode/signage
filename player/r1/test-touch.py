"""Exercise the unpacked DEB's kiosk on a disposable Chrome profile."""
import os
from pathlib import Path
import sys
import tempfile
import time


def main(lib, chrome):
    sys.path.insert(0, str(lib))
    from browser import Browser
    with tempfile.TemporaryDirectory() as work:
        os.environ["HOME"] = work
        page = Path(work)/"fixture.html"
        page.write_text("""<!doctype html><meta name="viewport" content="width=device-width">
            <style>body{height:4000px}a{display:block;height:100px;cursor:pointer}</style>
            <a href="#link">Touch test</a><p>Selectable text</p>
            <script>window.menus=0;oncontextmenu=()=>menus++</script>""")
        b = Browser([chrome, "--headless", "--no-first-run", "--no-default-browser-check",
                     "--user-data-dir="+work+"/profile", "about:blank"])
        def js(source):
            reply = b.call("Runtime.evaluate", expression=source, returnByValue=True)
            assert "exceptionDetails" not in reply
            return reply["result"]["value"]

        def gesture(x=55, y=55, hold=False, swipe=False):
            def touch(kind, points):
                b.call("Input.dispatchTouchEvent", type="touch"+kind, touchPoints=points)
            touch("Start", [dict(x=x,y=y)])
            if hold:
                time.sleep(.65)
            if swipe:
                for dy in range(10,210,10):
                    touch("Move", [dict(x=x,y=y-dy)])
            touch("End", [])

        try:
            for w,h in [(1366,768),(820,1180),(390,844)]:
                b.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=True)
                b.call("Emulation.setTouchEmulationEnabled", enabled=True)
                b.show(page.as_uri()+"?width="+str(w))
                for _ in range(60):
                    if js("location.search==='?width="+str(w)+"' && document.readyState==='complete'"):
                        break
                    time.sleep(.05)
                cursor = "getComputedStyle(document.querySelector('a')).cursor"
                assert js(cursor) == 'none'
                for visible in (True, True, False, True, False):
                    b.set_cursor(visible)
                    assert js(cursor) == ('pointer' if visible else 'none')
                assert js("getComputedStyle(document.querySelector('p')).userSelect") == "none"
                for event in ('contextmenu','selectstart','dragstart'):
                    assert not js("document.querySelector('a').dispatchEvent(new Event('"+event+"',{bubbles:true,cancelable:true}))")
                js("getSelection().selectAllChildren(document.querySelector('p'));true")
                time.sleep(.1)
                assert js("getSelection().isCollapsed")
                gesture(hold=True)
                time.sleep(.15)
                assert js("!location.hash && !menus && getSelection().isCollapsed")
                gesture()
                time.sleep(.15)
                assert js("location.hash") == "#link"
                gesture(y=370, swipe=True)
                time.sleep(.3)
                assert js("scrollY>0 && getSelection().isCollapsed") and not b.menu
                print("PASS cursor, touch, hold, tap, scroll", w, h)
            for i in range(7):
                gesture(y=300)
                time.sleep(.05)
                js("true")
                assert b.menu == (i == 6)
            print("PASS seven taps")
        finally:
            b.process.terminate()
            b.process.wait(timeout=8)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
