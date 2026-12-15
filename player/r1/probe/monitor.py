"""Read Chromium's diagnostic markers locally. Sample the GPU only during gestures."""
from collections import deque
from datetime import datetime
import os
from pathlib import Path
import re
import select
import sys
import time

# Only accept numeric data from the dedicated extension, never page console output.
MARKER = re.compile(rb':CONSOLE:\d+\] "FLUXO_RAF (ready|start|pulse|gap|end|stop)([ 0-9.]{0,64})", source: chrome-extension://[a-p]{32}/raf\.js ')
INTERVAL = 0.008


def describe(samples, start, duration):
    before = [mhz for t, mhz in samples if start - 24 <= t <= start]
    within = [mhz for t, mhz in samples if start < t <= start + duration]
    prior = str(before[-1]) if before else '?'
    span = '?'
    if within:
        span = str(min(within))
        if min(within) != max(within):
            span += '–' + str(max(within))
    return f'GPU vorher {prior} MHz | im Intervall {span} MHz ({len(within)} Messwerte)'


def report(message):
    print('R1-RAF', datetime.now().strftime('%H:%M:%S.%f')[:-3], message, flush=True)


def monitor(pipe, path):
    samples = deque(maxlen=256)
    lowest = highest = None
    pending = b''
    until = 0
    due = 0
    while True:
        now = time.monotonic()
        if now < until and now >= due:
            try:
                mhz = int(path.read_text()) // 1_000_000
                samples.append((time.time_ns() / 1e6, mhz))
                lowest = mhz if lowest is None else min(lowest, mhz)
                highest = mhz if highest is None else max(highest, mhz)
            except (OSError, ValueError):
                samples.clear()
            due = now + INTERVAL
        timeout = max(0, due - now) if now < until else None
        if not select.select([pipe], [], [], timeout)[0]:
            continue
        chunk = os.read(pipe, 16384)
        if not chunk:
            return
        *lines, pending = (pending + chunk).split(b'\n')
        pending = pending[-16384:]
        for line in lines:
            match = MARKER.search(line)
            if not match:
                if b':CONSOLE:' not in line and (b':ERROR:' in line or b':FATAL:' in line):
                    print(line.decode(errors='replace'), file=sys.stderr, flush=True)
                continue
            kind, fields = match.groups()
            args = fields.decode().split()
            if kind == b'ready':
                report('Insel 02 bereit | 60 Hz | Warnung über 25 ms | GPU alle 8 ms bei Eingabe')
            elif kind in (b'start', b'pulse'):
                # Inactivity also stops sampling if the page closes without an end marker.
                if kind == b'start':
                    samples.clear()
                    lowest = highest = None
                    due = 0
                until = time.monotonic() + 1.1
            elif kind == b'stop':
                until = 0
            elif kind == b'end' and len(args) == 3:
                until = 0
                gpu_range = '?' if lowest is None else f'{lowest}–{highest}'
                report(f'Scrollen | {args[0]} Intervalle | {args[1]} Aussetzer | max. {args[2]} ms | GPU {gpu_range} MHz')
            elif kind == b'gap' and len(args) == 2:
                try:
                    start, duration = map(float, args)
                except ValueError:
                    continue
                report(f'AUSSETZER {duration:.1f} ms | {describe(samples, start, duration)}')


if __name__ == '__main__':
    gpu = list(Path('/sys/class/devfreq').glob('*gpu*/cur_freq'))
    if len(gpu) != 1:
        report('GPU-Takt nicht eindeutig verfügbar')
    monitor(sys.stdin.fileno(), gpu[0] if len(gpu) == 1 else Path('/dev/null'))
