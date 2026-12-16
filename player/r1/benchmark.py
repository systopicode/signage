"""Short, attended X11 benchmark on the PLAYER. Run as signage with an offline export or the Insel 02 staging page."""
import argparse
import base64
from collections import defaultdict
from contextlib import ExitStack
import functools
import http.server
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import tempfile
import threading
import time

STAGING = 'https://staging.systopic.net/projects.signage/dekarium.screens/public/insel_02/'
SYS = Path('/sys')
VARIANTS = {'default': [], 'gles': ['--use-gl=angle', '--use-angle=gles'],
            'zero': ['--use-gl=angle', '--use-angle=gles', '--enable-zero-copy']}


def sample():
    def numbers(pattern):
        return [int(p.read_text()) for p in sorted(SYS.glob(pattern))]
    temp = max(numbers('class/thermal/thermal_zone*/temp')) / 1000
    if temp >= 65:
        raise RuntimeError(f'Stop short test at {temp} °C')
    free = next(int(s.split()[1]) for s in Path('/proc/meminfo').read_text().splitlines()
                if s.startswith('MemAvailable:'))
    return dict(monotonic_s=round(time.monotonic(), 3), celsius=temp, cpu_khz=numbers('devices/system/cpu/cpufreq/policy*/scaling_cur_freq'),
                gpu_hz=numbers('class/devfreq/*gpu*/cur_freq'), available_kib=free)


class Browser:
    """Chromium DevTools pipe, never a TCP debug port."""
    def __init__(self, profile, flags):
        self.stats = [sample()]
        self.last_sample = time.monotonic()
        self.errors = []
        self.notices = []
        self.media = {}
        self.trace = defaultdict(list)
        self.complete = False
        self.pending = b''
        self.seq = 0
        self.session = None
        reader, self.writer = os.pipe()
        self.reader, writer = os.pipe()
        # The child needs stdin for the command wrapper and descriptors 3/4 for CDP.
        self.proc = subprocess.Popen([
            'sh', '-c', f'exec 3<&{reader} 4>&{writer}; exec "$@"', 'chrome',
            'chromium', '--remote-debugging-pipe', '--user-data-dir=' + profile,
            '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
            '--kiosk', '--mute-audio', *flags, 'about:blank'
        ], pass_fds=(reader, writer), start_new_session=True)
        os.close(reader)
        os.close(writer)

    def close(self):
        os.close(self.writer)
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(self.proc.pid, signal.SIGTERM)
            self.proc.wait(timeout=3)
        finally:
            os.close(self.reader)

    def call(self, method, **params):
        self.seq += 1
        cmd = dict(id=self.seq, method=method, params=params)
        if self.session and not method.startswith(('Browser.', 'SystemInfo.', 'Target.')):
            cmd['sessionId'] = self.session
        data = json.dumps(cmd).encode() + b'\0'
        while data:
            data = data[os.write(self.writer, data):]
        end = time.monotonic() + 12
        while time.monotonic() < end:
            if b'\0' not in self.pending:
                if method != 'Browser.close' and time.monotonic() - self.last_sample > .3:
                    self.stats.append(sample())
                    self.last_sample = time.monotonic()
                if not select.select([self.reader], [], [], .5)[0]:
                    continue
                chunk = os.read(self.reader, 65536)
                if not chunk:
                    raise RuntimeError('Chromium pipe closed')
                self.pending += chunk
                continue
            line, self.pending = self.pending.split(b'\0', 1)
            msg = json.loads(line)
            if msg.get('method') == 'Media.playerPropertiesChanged':
                for prop in msg['params']['properties']:
                    if 'Decoder' in prop['name'] or 'Platform' in prop['name']:
                        self.media[prop['name']] = prop['value']
            if msg.get('method') == 'Tracing.tracingComplete':
                self.complete = True
            if msg.get('method') == 'Tracing.dataCollected':
                for event in msg['params']['value']:
                    name = event['name']
                    if name in ('TimeStamp', 'AnimationFrame::Presentation'):
                        self.trace[name].append(event['ts'])
            if msg.get('method') in ('Runtime.exceptionThrown', 'Inspector.targetCrashed', 'Log.entryAdded'):
                entry = msg['params'].get('entry', {})
                if entry.get('level', 'error') == 'error':
                    message = entry.get('text', msg['method'])[:200]
                    if entry.get('url', '').endswith('/favicon.ico') and '404' in message:
                        self.notices.append('favicon.ico 404')
                    else:
                        self.errors.append(message)
            if msg.get('id') == self.seq:
                if 'error' in msg:
                    raise RuntimeError(msg['error'])
                return msg['result']
        raise TimeoutError(method)

    def js(self, expression):
        r = self.call('Runtime.evaluate', expression=expression, returnByValue=True, awaitPromise=True)
        if 'exceptionDetails' in r:
            raise RuntimeError(r['result'].get('description', 'JavaScript error'))
        return r['result'].get('value')

    def graphics(self):
        gpu = self.call('SystemInfo.getInfo')['gpu']
        attrs = gpu.get('auxAttributes', {})
        return dict(renderer=attrs.get('glRenderer'), features=gpu.get('featureStatus'),
                    video=gpu.get('videoDecoding'), workarounds=gpu.get('driverBugWorkarounds'))


class Export(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/favicon.ico':
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()

    def log_message(self, fmt, *args):
        if str(args[1]) not in ('200', '204', '304', '206'):
            super().log_message(fmt, *args)


def staging_video(browser, video):
    call, js = browser.call, browser.js
    def tap(selector, index=0):
        point = js("""(async (selector, index) => {
            const link = document.querySelectorAll(selector)[index];
            link.scrollIntoView({block:'center', behavior:'instant'});
            await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            const box = link.getBoundingClientRect();
            const x = box.x + box.width/2, y = box.y + box.height/2;
            if (!link.contains(document.elementFromPoint(x, y))) throw Error('Link covered: ' + selector);
            return {x, y};
        })""" + f"({json.dumps(selector)}, {index})")
        call('Input.dispatchTouchEvent', type='touchStart', touchPoints=[point])
        call('Input.dispatchTouchEvent', type='touchEnd', touchPoints=[])

    tap('[data-island] a.video', video-1)
    for _ in range(50):
        time.sleep(.15)
        if js("!!document.querySelector('video') && document.querySelector('video').currentTime > 0"):
            break
    else:
        raise RuntimeError(f'Video {video} did not start: {browser.errors}')
    for _ in range(5):
        time.sleep(.4)
        browser.stats.append(sample())
    quality = js('''(() => {
        const v = document.querySelector('video'), q = v.getVideoPlaybackQuality();
        return {file:new URL(v.currentSrc).pathname.split('/').pop(), width:v.videoWidth,
                height:v.videoHeight, seconds:v.currentTime, stalled:v.paused || !!v.error, total:q.totalVideoFrames,
                dropped:q.droppedVideoFrames};
    })()''')
    tap('a.closeLightbox')
    for _ in range(30):
        time.sleep(.1)
        if js("location.href") == STAGING and js("!document.querySelector('video:not([hidden])')"):
            break
    else:
        raise RuntimeError('Video did not close')
    if quality['stalled'] or quality['seconds'] < 1.5:
        raise RuntimeError(f'Video stalled: {quality}')
    return quality


def measure(browser, url, output, video, optimized):
    call, js = browser.call, browser.js
    target = next(t for t in call('Target.getTargets')['targetInfos'] if t['type'] == 'page')
    browser.session = call('Target.attachToTarget', targetId=target['targetId'], flatten=True)['sessionId']
    call('Runtime.enable')
    call('Log.enable')
    call('Page.enable')
    call('Media.enable')
    navigation = call('Page.navigate', url=url)
    if navigation.get('errorText'):
        raise RuntimeError(navigation['errorText'])
    for _ in range(50):
        time.sleep(.15)
        if js("document.documentElement.hasAttribute('data-dekarium-scaled') && !!document.querySelector('[data-island] nav a')"):
            break
    else:
        raise RuntimeError(f'Island not ready: {browser.errors}')
    print(json.dumps(browser.graphics()), flush=True)
    if url == STAGING:
        if js("location.href") != url or not js("document.querySelector('[data-island=insel02]') !== null"):
            raise RuntimeError('Unexpected staging page')
        if optimized:
            js('''{
                const css = document.createElement('style');
                css.textContent = `body.screensaver .splash {opacity:0;visibility:hidden;transition:none}
                                   html[data-dekarium-scaled] [data-island=insel02] > main:not(:has(.lightbox[data-open])) {will-change:opacity}`;
                document.head.append(css);
            }''')
    js("document.fonts.ready.then(()=>true)")
    call('Tracing.start', categories='viz,blink.user_timing,devtools.timeline', transferMode='ReportEvents')
    metrics = js(Path(__file__).with_name('frames.js').read_text())
    call('Tracing.end')
    for _ in range(25):
        if browser.complete:
            break
        time.sleep(.1)
        js("true")
    if not browser.complete or len(browser.trace['TimeStamp']) != 6:
        raise RuntimeError('Missing trace markers')
    trace = browser.trace
    stamps = trace['TimeStamp']
    presented = sorted(set(trace['AnimationFrame::Presentation']))
    gaps = []
    for start, end in zip(stamps[::2], stamps[1::2]):
        times = [t for t in presented if start <= t <= end]
        if len(times) < 2:
            raise RuntimeError('Missing presentation events')
        gaps.append([round((b-a)/1000, 2) for a, b in zip(times, times[1:])])
    metrics['presentation_ms'] = gaps
    output.with_suffix('.png').write_bytes(base64.b64decode(call('Page.captureScreenshot')['data']))
    call('Emulation.setTouchEmulationEnabled', enabled=True, maxTouchPoints=1)
    width, height, _ = metrics['viewport']
    call('Input.dispatchTouchEvent', type='touchStart', touchPoints=[dict(x=width/2, y=height/2)])
    call('Input.dispatchTouchEvent', type='touchEnd', touchPoints=[])
    time.sleep(.25)
    metrics['wake'] = js("!document.body.matches('.splash, .screensaver')")
    if url == STAGING and metrics['wake']:
        metrics['video'] = staging_video(browser, video)
    print(json.dumps(dict(url=url, optimized=optimized, metrics=metrics, media=browser.media,
                          errors=browser.errors, notices=browser.notices, samples=browser.stats)), flush=True)
    if (browser.errors or not metrics['wake'] or not metrics['webgl'] or not metrics['canvas']
            or metrics['bounds'] != [0, 0, width, height] or metrics['video']['total'] <= 0
            or metrics['video']['dropped'] or not metrics['moving']
            or any(t['start'] == t['end'] for t in metrics['scroll'])):
        raise RuntimeError('Island check failed, see metrics')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', help='Insel 03 export directory or staging02')
    parser.add_argument('--video', type=int, choices=(1, 2, 3), default=1)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--optimized', action='store_true')
    modes.add_argument('--preview', action='store_true', help='Use the Insel 02 kiosk extension and gesture settings')
    parser.add_argument('variant', choices=VARIANTS)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if not os.getuid():
        parser.error('Run as an unprivileged user')
    if args.output.with_suffix('.png').exists():
        parser.error('Choose an unused screenshot name')
    with tempfile.TemporaryDirectory() as profile, ExitStack() as stack:
        url = STAGING
        if args.site != 'staging02':
            site = Path(args.site)
            if args.video != 1 or args.optimized or args.preview:
                parser.error('These options require staging02')
            if not (site / 'insel_03/index.html').is_file() or any(p.is_symlink() for p in site.rglob('*')):
                parser.error('Use a self-contained Insel 03 export without symlinks')
            handler = functools.partial(Export, directory=str(site.resolve()))
            server = stack.enter_context(http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            url = f'http://127.0.0.1:{server.server_port}/insel_03/'
        flags = VARIANTS[args.variant].copy()
        if args.preview:
            kiosk = Path(__file__).resolve().with_name('kiosk')
            flags.extend(['--start-fullscreen', '--hide-scrollbars', '--disable-features=Translate,OverscrollHistoryNavigation',
                          '--disable-pinch', '--disable-pull-to-refresh-effect',
                          f'--load-extension={kiosk}', f'--disable-extensions-except={kiosk}'])
        browser = Browser(profile, flags)
        try:
            measure(browser, url, args.output, args.video, args.optimized)
            if args.preview and not browser.js('''(() => {
                const page = document.querySelector('[data-island=insel02]');
                return page && page.offsetWidth === page.clientWidth && !page.querySelector('img[loading=lazy]') &&
                    getComputedStyle(page).touchAction !== 'none' &&
                    getComputedStyle(page.querySelector('main')).willChange === 'opacity';
            })()'''):
                raise RuntimeError('Kiosk styles or preload missing')
        finally:
            if browser.proc.poll() is None:
                try:
                    browser.call('Browser.close')
                    browser.proc.wait(timeout=2)
                except (OSError, RuntimeError, subprocess.TimeoutExpired):
                    pass
            browser.close()


if __name__ == '__main__':
    main()
