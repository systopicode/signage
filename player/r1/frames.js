(async () => {
    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
    const page = document.querySelector('[data-island]');
    const links = page.querySelectorAll('nav a[href^="#"]');
    const canvas = document.createElement('canvas');
    const ctx = document.createElement('canvas').getContext('2d');
    ctx.fillStyle = '#ff8000';
    ctx.fillRect(0, 0, 10, 10);
    const gl = canvas.getContext('webgl2');
    const info = gl?.getExtension('WEBGL_debug_renderer_info');
    const results = {
        viewport: [innerWidth, innerHeight, devicePixelRatio],
        canvas: ctx.getImageData(5, 5, 1, 1).data.join(',') === '255,128,0,255',
        webgl: info && gl.getParameter(info.UNMASKED_RENDERER_WEBGL),
        touchPoints: navigator.maxTouchPoints
    };
    async function frames(ms) {
        console.timeStamp("start");
        const times = [];
        await new Promise(resolve => {
            function tick(now) {
                times.push(now);
                if (now - times[0] < ms) requestAnimationFrame(tick);
                else resolve();
            }
            requestAnimationFrame(tick);
        });
        console.timeStamp("end");
        return times.slice(1).map((t, i) => Math.round((t - times[i]) * 10) / 10);
    }
    page.querySelector('.splash[data-island-wake]')?.click();
    await wait(600);
    results.scroll = [];
    for (const link of [links[links.length - 1], links[0]]) {
        page.querySelector('[data-island-menu]').click();
        await wait(150);
        const start = page.scrollTop;
        link.click();
        results.scroll.push({start, intervals: await frames(1300), end: page.scrollTop});
    }
    if (page.dataset.island !== 'insel02') {
        const video = document.createElement('video');
        video.muted = true;
        video.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;z-index:9999;background:black';
        document.body.append(video);
        video.src = '/v1/var/original/000/50/Gleichschaltung.mp4';
        await video.play();
        await wait(1800);
        const q = video.getVideoPlaybackQuality();
        results.video = {width: video.videoWidth, height: video.videoHeight, total:q.totalVideoFrames, dropped:q.droppedVideoFrames};
        video.pause();
        video.remove();
    }
    const idle = page.dataset.idleSeconds;
    page.dataset.idleSeconds = '1';
    window.dispatchEvent(new Event('pointermove'));
    await wait(1250);
    const logo = document.querySelector('body > .screensaver img');
    const before = logo.getBoundingClientRect();
    results.saver = await frames(1600);
    const after = logo.getBoundingClientRect();
    results.moving = before.x !== after.x && before.y !== after.y;
    const rect = document.querySelector('body.screensaver .screensaver').getBoundingClientRect();
    results.bounds = [rect.x, rect.y, rect.width, rect.height];
    if (idle === undefined) delete page.dataset.idleSeconds;
    else page.dataset.idleSeconds = idle;
    return results;
})()
