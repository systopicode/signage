// The R1 reference output is 60 Hz. Do no work between gestures.
(() => {
    const threshold = 1.5 * 1000 / 60;
    const emit = (...fields) => console.info('FLUXO_RAF ' + fields.join(' '));
    let frame = 0, lastInput, lastPulse, previous, scrolling;
    let count, gaps, longest;

    function finish() {
        cancelAnimationFrame(frame);
        if (scrolling) emit('end', count, gaps, longest.toFixed(1));
        else if (frame) emit('stop');
        frame = 0;
        scrolling = false;
    }

    function tick(timestamp) {
        const now = performance.now();
        if (document.hidden) return finish();
        if (scrolling && previous !== undefined) {
            const delta = timestamp - previous;
            ++count;
            longest = Math.max(longest, delta);
            if (delta > threshold) {
                ++gaps;
                emit('gap', (performance.timeOrigin + previous).toFixed(1), delta.toFixed(1));
            }
        }
        previous = timestamp;
        if (now - lastInput > 160) return finish();
        if (now - lastPulse > 750) {
            emit('pulse');
            lastPulse = now;
        }
        frame = requestAnimationFrame(tick);
    }

    function arm(event) {
        if (document.hidden) return;
        lastInput = performance.now();
        if (!frame) {
            previous = undefined;
            lastPulse = lastInput;
            count = gaps = longest = 0;
            emit('start');
            frame = requestAnimationFrame(tick);
        }
        if (event.type === 'scroll') scrolling = true;
    }

    for (const name of ['pointerdown', 'wheel', 'scroll']) {
        window.addEventListener(name, arm, { capture: true, passive: true });
    }
    document.addEventListener('visibilitychange', finish);
    window.addEventListener('pagehide', finish);
    emit('ready');
})();
