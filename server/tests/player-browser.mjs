import assert from 'node:assert/strict';
import { mkdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const { chromium } = await import(process.env.FLUXO_PLAYWRIGHT_MODULE
    ? pathToFileURL(process.env.FLUXO_PLAYWRIGHT_MODULE).href : 'playwright');
const loader = await readFile(new URL('../../public/player/index.html', import.meta.url), 'utf8');
const player = await readFile(new URL('../../public/player/player.js', import.meta.url), 'utf8');
const origin = 'http://127.0.0.1:8402';
const structure = {
    start: '/details/',
    urls: { '/lobby/': 1, '/details/': 2, '/restricted/': 3 },
    pages: { 1: { layer: '/v1/lobby.json' }, 2: { layer: '/v1/details.json' }, 3: { layer: '/v1/restricted.json' } },
    players: { lobby: { url: '/lobby/', pages: [1, 2] }, unassigned: { url: null, pages: [] } },
    assets: {},
};
const browser = await chromium.launch({ channel: 'chrome', headless: true });

try {
    for (const [width, height] of [[1280, 900], [768, 1024], [390, 844]]) {
        const context = await browser.newContext({ viewport: { width, height }, hasTouch: width < 1000 });
        const errors = [];
        let socket;
        let nextSocket;
        let version = 1;
        const layerRequests = [];
        await context.routeWebSocket(origin.replace('http:', 'ws:') + '/connection/websocket', (connection) => {
            socket = connection;
            nextSocket?.(connection);
            nextSocket = null;
            socket.onMessage(raw => {
                const message = JSON.parse(raw);
                if (message.connect) connection.send(JSON.stringify({ id: message.id, connect: {} }));
                if (message.subscribe) connection.send(JSON.stringify({ id: message.id, subscribe: {} }));
            });
        });
        await context.route(origin + '/**', async route => {
            const path = new URL(route.request().url()).pathname;
            if (path === '/player/') return route.fulfill({ contentType: 'text/html', body: loader });
            if (path === '/current.json') return route.fulfill({ json: {
                version, structure: '/v' + version + '/structure.json', player: '/v1/player/player.js',
            } });
            if (path === '/v1/player/player.js') return route.fulfill({ contentType: 'text/javascript', body: player });
            if (path === '/v1/structure.json') return route.fulfill({ json: structure });
            if (path === '/v2/structure.json') return route.fulfill({ json: {
                ...structure, pages: { ...structure.pages, 1: { layer: '/v2/lobby.json' } },
            } });
            if (path === '/v2/lobby.json') return route.fulfill({ json: {
                title: 'Updated lobby', body: '<h1>Updated lobby</h1>',
            } });
            if (path === '/v1/lobby.json') return route.fulfill({ json: {
                title: 'Lobby', body: '<h1>Lobby</h1><a href="/details/#%ZZ">Details</a> <a href="/restricted/">Restricted</a>',
            } });
            if (path === '/v1/details.json') {
                layerRequests.push(route.request().headers());
                return route.fulfill({ json: {
                    title: 'Details', body: '<h1>Details</h1><a href="/lobby/">Lobby</a>',
                } });
            }
            return route.fulfill({ status: 404 });
        });
        const page = await context.newPage();
        page.on('pageerror', error => errors.push(error.message));
        const heading = title => page.getByRole('heading', { name: title, exact: true }).waitFor();
        await page.goto(origin + '/player/?key=lobby&url=/restricted/');
        await heading('Lobby');
        // without the client of the website the address of the entry names the player on every page
        assert.equal(new URL(page.url()).searchParams.get('key'), 'lobby');
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        const artifacts = process.env.PLAYER_BROWSER_ARTIFACTS;
        if (artifacts) {
            await mkdir(artifacts, { recursive: true });
            await page.screenshot({ path: join(artifacts, 'player-' + width + '.png') });
        }
        await page.getByRole('link', { name: 'Restricted' }).click();
        await heading('Lobby');
        const link = page.getByRole('link', { name: 'Details' });
        await (width < 1000 ? link.tap() : link.click());
        await heading('Details');
        const details = new URL(page.url());
        assert.equal(details.searchParams.get('key'), 'lobby');
        assert.equal(details.searchParams.get('url'), '/details/');
        assert.ok(layerRequests.every(headers => !headers.referer));
        await page.goBack();
        await heading('Lobby');
        await page.goForward();
        await heading('Details');
        // a full load of the entry shows the page the CMS assigned, whatever `url` says
        await page.reload();
        await heading('Lobby');
        await page.getByRole('link', { name: 'Details' }).click();
        await heading('Details');
        assert.ok(socket);
        const nextConnection = new Promise((resolve, reject) => {
            const timeout = setTimeout(() => reject(new Error('The reloaded player did not connect')), 10000);
            nextSocket = connection => {
                clearTimeout(timeout);
                resolve(connection);
            };
        });
        socket.send(JSON.stringify({ push: { pub: { data: { type: 'reload' } } } }));
        await heading('Lobby');
        const playerSocket = await nextConnection;
        assert.equal(new URL(page.url()).searchParams.get('url'), '/lobby/');
        playerSocket.send(JSON.stringify({push:{pub:{data:{type:'identify'}}}}));
        const identify = page.locator('#signage-identify');
        await identify.waitFor();
        assert.equal(await identify.evaluate(e => getComputedStyle(e).userSelect), 'none');
        assert.equal(await identify.evaluate(e => e.dispatchEvent(new MouseEvent('contextmenu', {bubbles:true,cancelable:true}))), false);
        assert.equal(await identify.evaluate(e => getComputedStyle(e).backgroundColor), 'rgb(31, 58, 69)');
        assert.ok(await identify.evaluate(e => getComputedStyle(e, '::before').backgroundImage.includes('image/svg+xml')));
        if (process.env.FLUXO_SCREEN_DIR) await page.screenshot({path:join(process.env.FLUXO_SCREEN_DIR, 'identify'+width+'.png')});
        const preview = await context.newPage();
        await preview.goto(origin + '/player/');
        await preview.getByRole('heading', { name: 'Details' }).waitFor();
        await preview.goto(origin + '/player/?key=unassigned');
        await preview.getByText('No page assigned. Choose a page and publish it in Signage.', {exact: true}).waitFor();
        const newPlayer = 'fx-' + '0'.repeat(28);
        await preview.goto(origin + '/player/?key=' + newPlayer);
        await preview.getByText('Waiting for a page', {exact: true}).waitFor();
        assert.equal(await preview.getByText(newPlayer, {exact: true}).count(), 0);
        assert.equal(await preview.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        const box = preview.locator('.signage-notice');
        assert.equal(await box.evaluate(e => getComputedStyle(e).userSelect), 'none');
        assert.equal(await box.evaluate(e => e.dispatchEvent(new MouseEvent('contextmenu', {bubbles:true,cancelable:true}))), false);
        assert.equal(await box.evaluate(e => getComputedStyle(e).backgroundColor), 'rgb(31, 58, 69)');
        assert.ok(await box.evaluate(e => getComputedStyle(e, '::before').backgroundImage.includes('image/svg+xml')));
        if (process.env.FLUXO_SCREEN_DIR) await preview.screenshot({path:join(process.env.FLUXO_SCREEN_DIR, 'waiting'+width+'.png')});
        await preview.close();
        // The only remaining Player misses the activation while its relay is disconnected.
        version = 2;
        await playerSocket.close();
        await heading('Updated lobby');
        assert.deepEqual(errors, []);
        await context.close();
        console.log('PASS assignment, navigation, explicit reload and recovery after a missed activation at ' + width + 'px');
    }

    const appliance = await browser.newContext();
    let active = 1;
    let available = true;
    let contentEvents = false;
    let pointerRequests = 0;
    let socketCount = 0;
    await appliance.routeWebSocket(origin.replace('http:', 'ws:') + '/connection/websocket', () => socketCount++);
    await appliance.route(origin + '/**', async route => {
        const path = new URL(route.request().url()).pathname;
        if (path === '/player/') return route.fulfill({ contentType: 'text/html', body: loader });
        if (path === '/current.json') {
            pointerRequests++;
            return route.fulfill(available ? { json: {
                version: active, structure: `/v${active}/structure.json`, player: `/v${active}/player/player.js`,
                pollOnly: true, contentEvents,
            } } : { status: 503 });
        }
        if (/^\/v[12]\/player\/player\.js$/.test(path)) {
            return route.fulfill({ contentType: 'text/javascript', body: player });
        }
        const version = /^\/v([12])\//.exec(path)?.[1];
        if (version && path.endsWith('/structure.json')) return route.fulfill({ json: {
            ...structure, pages: { 1: { layer: `/v${version}/lobby.json` } },
        } });
        if (version && path.endsWith('/lobby.json')) return route.fulfill({ json: {
            title: `Version ${version}`, body: `<h1>Version ${version}</h1>`,
        } });
        return route.fulfill({ status: 404 });
    });
    const kiosk = await appliance.newPage();
    const kioskErrors = [];
    kiosk.on('pageerror', error => kioskErrors.push(error.message));
    await kiosk.clock.install();
    await kiosk.goto(origin + '/player/?key=lobby');
    await kiosk.getByRole('heading', { name: 'Version 1' }).waitFor();
    active = 2;
    available = false;
    const offline = kiosk.waitForResponse(response => response.url().endsWith('/current.json') && response.status() === 503);
    await kiosk.clock.fastForward(61000);
    await offline;
    assert.equal(await kiosk.getByRole('heading', { name: 'Version 1' }).isVisible(), true);
    available = true;
    await kiosk.clock.fastForward(61000);
    await kiosk.getByRole('heading', { name: 'Version 2' }).waitFor();
    assert.equal(socketCount, 0);
    assert.deepEqual(kioskErrors, []);
    console.log('PASS appliance keeps playing offline and loads the newly active version without a relay');

    await kiosk.close();
    active = 1;
    contentEvents = true;
    await appliance.addInitScript(() => {
        window.EventSource = class {
            constructor(url) {
                window.contentStream = this;
                this.url = url;
            }
            close() { this.closed = true; }
        };
    });
    const live = await appliance.newPage();
    live.on('pageerror', error => kioskErrors.push(error.message));
    await live.clock.install();
    await live.goto(origin + '/player/?key=lobby');
    await live.getByRole('heading', { name: 'Version 1' }).waitFor();
    assert.equal(await live.evaluate(() => window.contentStream.url), '/.well-known/fluxo-content-events');
    const currentRequests = pointerRequests;
    await live.clock.fastForward(61000);
    assert.equal(pointerRequests, currentRequests);
    active = 2;
    await live.evaluate(() => {
        window.contentStream.onmessage({ data: JSON.stringify({ channel: 'state:content', pub: { data: { type: 'reload' } } }) });
    });
    await live.getByRole('heading', { name: 'Version 2' }).waitFor();
    available = false;
    await live.evaluate(() => window.contentStream.onerror());
    await live.clock.fastForward(1100);
    assert.equal(await live.getByRole('heading', { name: 'Version 2' }).isVisible(), true);
    active = 1;
    available = true;
    await live.evaluate(() => {
        window.contentStream.onmessage({ data: JSON.stringify({ connect: { subs: { 'state:content': {} } } }) });
    });
    await live.getByRole('heading', { name: 'Version 1' }).waitFor();
    assert.deepEqual(kioskErrors, []);
    await appliance.close();
    console.log('PASS appliance follows push and recovers after reconnect without version polling');
} finally {
    await browser.close();
}
