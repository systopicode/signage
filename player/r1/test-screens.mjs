// Run with the extracted package's usr/lib/fluxo-r1 as the first argument.
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';
const { chromium } = await import(process.env.FLUXO_PLAYWRIGHT_MODULE
    ? pathToFileURL(process.env.FLUXO_PLAYWRIGHT_MODULE).href : 'playwright');
const source = (await readFile(join(process.argv[2], 'service.js'), 'utf8')).replace('__OFFLINE_URL__', '"file:///offline.html"');
const browser = await chromium.launch({ channel: 'chrome' });
const legacy = `<!doctype html><html class="signage-loading"><head><title>Fluxo Signage</title>
<style>html.signage-loading,html.signage-loading body{background:#000;color:#ccc;font:16px/1.5 system-ui}
.signage-notice{position:fixed;inset:0}.signage-notice strong{font-size:3rem;color:#fff}</style></head>
<body><div class="signage-notice"><strong>Waiting for a page</strong><span>Choose a page and publish it in Signage.</span></div></body></html>`;
// A first boot can run without the controller. Check the files themselves too.
async function checkGestures(page, cdp, selector) {
    const text = page.locator(selector).first();
    await text.scrollIntoViewIfNeeded();
    assert.equal(await text.evaluate(el => getComputedStyle(el).userSelect), 'none');
    const {x,y,width,height} = await text.boundingBox();
    await page.mouse.move(x+width*.3,y+height/2);
    await page.mouse.down();
    await page.mouse.move(x+width*.7,y+height/2,{steps:10});
    await page.mouse.up();
    assert.ok(await page.evaluate(() => getSelection().isCollapsed));
    assert.equal(await text.evaluate(el => el.dispatchEvent(new MouseEvent('contextmenu',
        {bubbles:true,cancelable:true}))), false);
    await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:x+width/2,y:y+height/2}]});
    await page.waitForTimeout(700);
    await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
    assert.ok(await page.evaluate(() => getSelection().isCollapsed));
}

try {
    for (const [width,height] of [[1366,768],[820,1180],[390,844]]) {
        const page = await browser.newPage({viewport:{width,height},hasTouch:true});
        const errors = [];
        page.on('pageerror', e => errors.push(e.message));
        page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
        const cdp = await page.context().newCDPSession(page);
        for (const name of ['welcome','offline','pairing','demo']) {
            await page.goto(pathToFileURL(join(process.argv[2],name+'.html')).href);
            await page.evaluate(() => document.fonts.ready);
            await checkGestures(page, cdp, 'h1');
            if (name==='offline') {
                await page.evaluate(() => document.querySelector('#retry').onclick = () => window.retried = true);
                await page.locator('#retry').tap();
                assert.ok(await page.evaluate(() => window.retried));
            }
            if (process.env.FLUXO_SCREEN_DIR) await page.screenshot({path:join(process.env.FLUXO_SCREEN_DIR,name+width+'.png')});
        }
        assert.deepEqual(errors,[]);
        await page.close();
        console.log('PASS local screens, mouse drag, long press, context menu and retry',width,height);
    }
    for (const [width, height] of [[1366,768],[820,1180],[390,844],[844,390],[2160,3840],[3840,2160]]) {
        const page = await browser.newPage({viewport:{width,height}, hasTouch:width < 1000});
        const errors = [];
        page.on('pageerror', e => errors.push(e.message));
        page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
        const cdp = await page.context().newCDPSession(page);
        await cdp.send('Page.enable');
        await cdp.send('Page.addScriptToEvaluateOnNewDocument', {worldName:'fluxo-kiosk',source});
        await page.route('https://fixture.invalid/**', route => route.fulfill({contentType:'text/html',
            body:route.request().url().endsWith('/player/') ? legacy : legacy.replace('Fluxo Signage','External')}));
        await page.goto('https://fixture.invalid/player/');
        async function check(selector, name) {
            await page.evaluate(() => document.fonts.ready);
            const el = page.locator(selector);
            assert.equal(await el.evaluate(e => getComputedStyle(e).backgroundColor), 'rgb(31, 58, 69)');
            assert.ok(await el.evaluate(e => getComputedStyle(e,'::before').backgroundImage.includes('image/svg+xml')));
            assert.ok(await el.evaluate(e => e.scrollWidth <= innerWidth && e.scrollHeight <= innerHeight));
            assert.ok(await page.evaluate(() => [...document.fonts].some(f => f.family.includes('Fluxo Screen') && f.status==='loaded')));
            if (process.env.FLUXO_SCREEN_DIR) await page.screenshot({path:join(process.env.FLUXO_SCREEN_DIR,name+width+'.png')});
        }
        await check('.signage-notice','legacy');
        await page.evaluate(() => {
            document.documentElement.classList.remove('signage-loading');
            document.body.innerHTML = '<div>Playback</div>';
            document.documentElement.insertAdjacentHTML('beforeend', '<div id="signage-screen-off" style="position:fixed;inset:0;background:#000"></div><div id="signage-identify" style="background:rgba(0,0,0,.92)"><div style="font:700 7vmin system-ui">Insel 02</div><div>fluxo-1002</div></div>');
        });
        await check('#signage-identify','identity');
        await page.locator('#signage-identify').evaluate(e => e.remove());
        assert.equal(await page.evaluate(() => getComputedStyle(document.elementFromPoint(10,10)).backgroundColor),'rgb(0, 0, 0)');
        await page.goto('https://fixture.invalid/other/');
        assert.equal(await page.evaluate(() => getComputedStyle(document.body).userSelect),'none');
        assert.equal(await page.evaluate(() => getComputedStyle(document.body).backgroundColor),'rgb(0, 0, 0)');
        assert.deepEqual(errors,[]);
        await page.close();
        console.log('PASS legacy UI, identification, screen off and external page',width,height);
    }
} finally { await browser.close(); }
