"""Run with a disposable headless Chromium profile. Never attach to a live kiosk."""
import json
from pathlib import Path
import sys
import tempfile
from browser import Browser

with tempfile.TemporaryDirectory() as profile:
    browser = Browser([sys.argv[1], "--headless", "--no-first-run", "--user-data-dir="+profile, "about:blank"])
    try:
        def evaluate(expression):
            return browser.call("Runtime.evaluate", expression=expression, returnByValue=True)["result"]["value"]
        css = (Path(__file__).resolve().parents[2]/"public/player/index.html").read_text().split("<style>")[1].split("</style>")[0]
        evaluate("document.documentElement.dataset.fluxoPlayer=1;document.head.innerHTML="+json.dumps("<style>"+css+"</style>"))
        evaluate("document.body.innerHTML='<div style=background:#247;height:300vh></div>'")
        for w,h in [(1366,768),(820,1180),(390,844),(1440,2560)]:
            browser.call("Emulation.setDeviceMetricsOverride",width=w,height=h,deviceScaleFactor=1,mobile=False)
            evaluate("scrollTo(0,40)")
            browser.call("Page.captureScreenshot",format="jpeg")
            evaluate("window.changes=[];onresize=()=>changes.push(innerWidth)")
            image=browser.capture()
            assert image.startswith(b"\xff\xd8") and len(image)<=786432
            assert evaluate("[innerWidth,innerHeight,scrollY,document.body.firstChild.getBoundingClientRect().right,changes]")==[w,h,40,w,[]]
            if len(sys.argv)>2:
                Path(sys.argv[2],"capture-"+str(w)+".jpg").write_bytes(image)
            print("PASS capture without resize or edge gap",w,h)
    finally:
        browser.process.terminate()
        browser.process.wait(timeout=10)
