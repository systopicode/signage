import assert from 'node:assert/strict';
import { spawn, execFileSync } from 'node:child_process';
import { createHash, createPublicKey } from 'node:crypto';
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const cms = new URL(process.env.PREVIEW_FIXTURE_CMS);
const preview = new URL(process.env.PREVIEW_FIXTURE_ORIGIN);
const ca = process.env.PREVIEW_FIXTURE_CA;
const artifacts = process.env.PREVIEW_FIXTURE_ARTIFACTS;
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

function pinnedKey(origin) {
    const chain = execFileSync('openssl', [
        's_client', '-connect', '127.0.0.1:' + origin.port, '-servername', origin.hostname,
        '-CAfile', ca, '-verify_hostname', origin.hostname, '-verify_return_error',
    ], {input: '', stdio: ['pipe', 'pipe', 'ignore'], timeout: 5000});
    const publicKey = execFileSync('openssl', ['x509', '-pubkey', '-noout'], {input: chain, timeout: 5000});
    return createHash('sha256').update(createPublicKey(publicKey).export({format: 'der', type: 'spki'})).digest('base64');
}

const profile = await mkdtemp(join(tmpdir(), 'fluxo-preview-browser-'));
const chrome = spawn(process.env.CHROME_BIN, [
    '--headless', '--disable-gpu', '--no-first-run', '--disable-background-networking',
    '--remote-debugging-port=0', '--user-data-dir=' + profile,
    '--host-resolver-rules=MAP ' + cms.hostname + ' 127.0.0.1, MAP ' + preview.hostname + ' 127.0.0.1',
    '--ignore-certificate-errors-spki-list=' + [cms, preview].map(pinnedKey).join(','),
    'about:blank',
], {stdio: 'ignore'});

let ws;
try {
    let debugPort;
    for (let attempt = 0; attempt < 120 && !debugPort; attempt++) {
        debugPort = await readFile(join(profile, 'DevToolsActivePort'), 'utf8')
            .then(text => text.split('\n')[0]).catch(() => null);
        if (!debugPort) await pause(50);
    }
    assert.ok(debugPort, 'Chromium did not start');
    const [page] = await fetch('http://127.0.0.1:' + debugPort + '/json/list').then(response => response.json());
    ws = new WebSocket(page.webSocketDebuggerUrl);
    const pending = new Map(), exceptions = [];
    let id = 0;
    ws.addEventListener('message', ({data}) => {
        const packet = JSON.parse(data);
        if (packet.id) {
            const work = pending.get(packet.id);
            pending.delete(packet.id);
            if (packet.error) work.reject(packet.error);
            else work.resolve(packet.result);
        }
        if (packet.method === 'Runtime.exceptionThrown') {
            exceptions.push(packet.params.exceptionDetails.exception?.description ?? packet.params.exceptionDetails.text);
        }
    });
    await new Promise((resolve, reject) => {
        ws.onopen = resolve;
        ws.onerror = reject;
    });
    const call = (method, params = {}) => new Promise((resolve, reject) => {
        pending.set(++id, {resolve, reject});
        ws.send(JSON.stringify({id, method, params}));
    });
    const evaluate = async expression => (await call('Runtime.evaluate', {expression, returnByValue: true})).result.value;
    async function waitFor(expression, description) {
        for (let attempt = 0; attempt < 120; attempt++) {
            if (await evaluate(expression)) return;
            await pause(75);
        }
        assert.fail(description + ' (' + await evaluate('document.body?.innerText') + ')');
    }

    await call('Page.enable');
    await call('Runtime.enable');
    await call('Network.enable');
    if (artifacts) await mkdir(artifacts, {recursive: true});
    for (const [width, height, mobile] of [[1280, 900, false], [768, 1024, true], [390, 844, true]]) {
        await call('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile});
        await call('Emulation.setTouchEmulationEnabled', {enabled: mobile});
        const start = await call('Page.navigate', {url: cms.origin + '/site/login-fixture?open=1'});
        assert.ok(!start.errorText, start.errorText);
        await waitFor(
            'location.origin === ' + JSON.stringify(preview.origin) +
            " && document.querySelector('h1')?.textContent === 'Isolated Player fixture'" +
            " && document.documentElement.dataset.cmsFetch === 'blocked'",
            'Preview page or CMS request isolation did not load'
        );
        assert.equal(await evaluate('document.documentElement.dataset.previewCookie'), 'empty');
        assert.equal(await evaluate("getComputedStyle(document.querySelector('h1')).color"), 'rgb(0, 0, 128)');
        const cmsCookies = await call('Network.getCookies', {urls: [cms.origin]});
        const previewCookies = await call('Network.getCookies', {urls: [preview.origin]});
        assert.ok(cmsCookies.cookies.some(cookie => cookie.name === 'cms_session' && cookie.httpOnly));
        assert.deepEqual(previewCookies.cookies, []);
        assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth'));
        if (artifacts) {
            const image = await call('Page.captureScreenshot', {format: 'png'});
            await writeFile(join(artifacts, 'preview-' + width + '.png'), Buffer.from(image.data, 'base64'));
        }
        await evaluate("document.querySelector('a').click()");
        await waitFor("document.querySelector('h1')?.textContent === 'Preview details'", 'Packaged navigation failed');
        assert.equal(await evaluate('location.origin'), preview.origin);
        assert.deepEqual(exceptions, []);
        console.log('PASS isolated preview', width + 'px: bundled assets and navigation, no CMS cookies or fetch access');
    }
} finally {
    ws?.close();
    await new Promise(resolve => {
        if (chrome.exitCode !== null || chrome.signalCode !== null) return resolve();
        chrome.once('exit', resolve);
        chrome.kill();
    });
    await rm(profile, {recursive: true, force: true});
}
