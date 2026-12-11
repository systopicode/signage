/*
 * Fluxo Signage player (systopic/signage, plan §4).
 *
 * The kiosk browser opens `/player/?key=<player key>` on its server. The
 * loader there (`player/index.html`) reads `/current.json` — which version
 * plays, where its structure and this script lie (`/v<n>/…`, plan §12.3) —
 * and starts this script. It loads the structure, finds the player by its
 * key and shows the page it hangs on: the layer file of that address goes
 * into the body; the stylesheets and scripts of the project are loaded
 * once. Links to other pages of the version load their layer instead of a
 * request to the CMS. The `url` parameter tracks in-page navigation and
 * explicit previews. A deployed player with a key follows its current CMS
 * assignment on a full load.
 *
 * Content that is not there yet (no network, 404, 408, 429, 5xx) is waited
 * for on the server: the player tries again, slower each time (max. 30 s).
 *
 * Without a key the version's first page is shown (preview); with an
 * unknown key the player shows its key, to be assigned in the CMS.
 *
 * `&debug=1` (DEV): the debug tool of the CMS from `/_debug/sysdebug.js`
 * (only the DEV server has it, server/dev/dev-server-daemon.py). The player
 * prints what it does into the prompt `js` (version, each page with its
 * links and where they lead, blocked links, commands, the socket, script
 * errors) and draws the pages of the version as a tree (`panelTreeDebug`,
 * as the route tree in the CMS). The project's scripts may call p() too.
 */
(() => {
    'use strict';

    // the folder above player/ (the page, not this script: it lies in a version folder):
    // `/` on the server, a path of the CMS in the preview
    const root = new URL('../', location.href).pathname;
    // what the loader read from current.json; without it a version of the old layout
    const current = window.signageCurrent || null;
    const params = new URLSearchParams(location.search);
    const key = params.get('key') || '';
    // DEV (server/dev/dev-server-daemon.py): Centrifugo is not on this host, the kiosk URL names it
    const socketUrl = /^wss?:\/\//.test(params.get('ws') || '') ? params.get('ws') : null;
    // on a server (DEV too: the root of its host) a player with a key shows its page from the CMS, not `url`
    const assignedPlayer = root === '/' && key !== '';
    const state = {structure: null, player: null, url: null, assets: null};

    // DEV: the debug tool (header comment); without it every say() is nothing
    const debug = params.get('debug') === '1';
    const debugging = !debug ? Promise.resolve(false) : new Promise(resolve => {
        const script = document.createElement('script');
        script.src = '/_debug/sysdebug.js';
        script.onload = () => resolve(typeof window.p === 'function');
        script.onerror = () => {
            console.warn('signage: no debug tool at /_debug/ (only the DEV server has one)');
            resolve(false);
        };
        document.head.append(script);
    });
    const say = (...values) => {
        if (debug && window.sysdebug && typeof window.p === 'function') window.p(...values);
    };

    // content the server does not have yet, or cannot give now: start() tries again
    class ContentPending extends Error {}

    // an address of the version (`/v9/layers/2.json`) as it is, a bare name below the root
    const fetchJson = async path => {
        let response;
        try {
            // a file in a version folder never changes; anything else may
            response = await fetch(/^(\/|https?:)/.test(path) ? path : root + path, {cache: /\/v\d+\//.test(path) ? 'default' : 'no-store'});
        } catch (error) {
            throw new ContentPending(`${path}: ${error.message}`);
        }
        if ([404, 408, 429].includes(response.status) || response.status >= 500) {
            throw new ContentPending(`${path}: ${response.status}`);
        }
        if (!response.ok) throw new Error(`${path}: ${response.status}`);
        return response.json();
    };

    function notice(title, text) {
        document.documentElement.classList.add('signage-loading');
        document.body.innerHTML = '';
        const box = document.createElement('div');
        box.className = 'signage-notice';
        const strong = document.createElement('strong');
        strong.textContent = title;
        const line = document.createElement('span');
        line.textContent = text;
        box.append(strong, line);
        document.body.append(box);
    }

    function addMeta(html) {
        const template = document.createElement('template');
        template.innerHTML = html;
        const meta = template.content.firstElementChild;
        if (!meta) return;
        const name = meta.getAttribute('name');
        document.head.querySelector(`meta[name="${name}"]`)?.remove();
        document.head.append(meta);
    }

    const loadCss = href => new Promise(resolve => {
        const link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = href;
        link.onload = link.onerror = () => resolve();
        document.head.append(link);
    });

    const loadJs = src => new Promise(resolve => {
        const script = document.createElement('script');
        script.src = src;
        script.onload = script.onerror = () => resolve();
        document.body.append(script);
    });

    // inline scripts of a layer run like those of a loaded page
    function runScripts(container) {
        container.querySelectorAll('script').forEach(old => {
            const script = document.createElement('script');
            [...old.attributes].forEach(attribute => script.setAttribute(attribute.name, attribute.value));
            script.textContent = old.textContent;
            old.replaceWith(script);
        });
    }

    function addressOf(url, hash = '') {
        const query = new URLSearchParams();
        if (key) query.set('key', key);
        if (socketUrl) query.set('ws', socketUrl);
        if (debug) query.set('debug', '1');
        query.set('url', url);
        return location.pathname + '?' + query.toString() + hash;
    }

    /**
     * Whether the player may show a page: with `pages` in its structure only
     * those (its page, below, and with reach `links` what they link to).
     */
    function allowed(node) {
        const pages = state.player?.pages;
        return !Array.isArray(pages) || pages.includes(Number(node));
    }

    /** The page of an address of the version the player may show, or null. */
    function pageOf(href) {
        let target;
        try {
            target = new URL(href, location.href);
        } catch {
            return null;
        }
        if (target.origin !== location.origin) return null;
        const path = target.pathname.endsWith('/') ? target.pathname : target.pathname + '/';
        const node = state.structure.urls[path];
        return node === undefined || !allowed(node) ? null : {url: path, hash: target.hash};
    }

    /** The path of a link to a page of this host the player does not show, or null (a file, another host). */
    function outsidePage(href) {
        let target;
        try {
            target = new URL(href, location.href);
        } catch {
            return null;
        }
        if (target.origin !== location.origin || !target.pathname.startsWith(root)) return null;
        if (target.pathname === location.pathname) return null;   // only a hash or a query of this page
        return target.pathname.endsWith('/') ? target.pathname : null;
    }

    /** Debug: where a link of the page leads, in the words of the click handler. */
    function linkTarget(href) {
        if (href.startsWith('#')) return 'anchor';
        let target;
        try {
            target = new URL(href, location.href);
        } catch {
            return 'invalid';
        }
        if (target.origin !== location.origin) return 'other host';
        const path = target.pathname.endsWith('/') ? target.pathname : target.pathname + '/';
        const node = state.structure.urls[path];
        if (node !== undefined) return allowed(node) ? 'page ' + node : 'blocked: page ' + node + ' is not for this player';
        return outsidePage(href) ? 'blocked: not in the version' : 'file';
    }

    /** Debug: the pages of the version as a tree (parent in structure.json), the shown one selected. */
    function pageTree() {
        const pages = state.structure.pages;
        const path = new Set();
        for (let node = state.structure.urls[state.url]; pages[node]; node = pages[node].parent) path.add(String(node));
        const box = node => ({
            label: node + '  ' + pages[node].url,
            marks: ['page', String(state.structure.urls[state.url]) === node ? 'selected' : null, path.has(node) ? 'inPath' : null].filter(Boolean),
            info: {node: Number(node), url: pages[node].url, title: pages[node].title, layer: pages[node].layer,
                parent: pages[node].parent ?? null, player: allowed(node) ? 'may show' : 'blocked'},
            children: Object.keys(pages).filter(child => String(pages[child].parent) === node).map(box),
        });
        const roots = Object.keys(pages).filter(node => pages[pages[node].parent] === undefined).map(box);
        sysdebug.getPrompt('panelTreeDebug', 'boxTree').update({events: [{values: [{type: 'boxTree', content: roots}]}]});
    }

    async function show(url, hash = '', push = false) {
        const node = state.structure.urls[url];
        if (node === undefined) {
            notice('Not found', url);
            return;
        }
        const layer = await fetchJson(state.structure.pages[node].layer);
        if (state.assets === null) {
            state.assets = (async () => {
                (state.structure.assets.meta || []).forEach(addMeta);
                await Promise.all((state.structure.assets.css || []).map(loadCss));
            })();
        }
        await state.assets;
        document.documentElement.classList.remove('signage-loading');
        document.title = layer.title;
        if (layer.lang) document.documentElement.lang = layer.lang;
        document.body.className = layer.bodyClass || '';
        if (layer.bodyId) document.body.id = layer.bodyId; else document.body.removeAttribute('id');
        document.body.innerHTML = layer.body;
        lastError = null;
        runScripts(document.body);
        state.url = url;
        const address = addressOf(url, hash);
        if (push) history.pushState({url}, '', address);
        else history.replaceState({url}, '', address);
        const anchor = hash ? document.getElementById(decodeURIComponent(hash.slice(1))) : null;
        if (anchor) anchor.scrollIntoView(true);
        else window.scrollTo(0, 0);
        if (!state.scripts) {
            state.scripts = true;
            for (const src of state.structure.assets.js || []) await loadJs(src);
        }
        if (debug && window.sysdebug) {
            say('signage: page ' + url + (push ? ' (link)' : ''), {
                node: Number(node), title: layer.title, layer: state.structure.pages[node].layer,
                bodyClass: layer.bodyClass, bodyId: layer.bodyId || null,
                links: [...document.body.querySelectorAll('a[href]')].map(link => ({
                    href: link.getAttribute('href'), text: link.textContent.trim().slice(0, 60), to: linkTarget(link.getAttribute('href')),
                })),
            });
            pageTree();
        }
        document.dispatchEvent(new CustomEvent('signage:page', {detail: {url, node, player: state.player}}));
    }

    document.addEventListener('click', event => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
        const link = event.target.closest?.('a[href]');
        if (!link || link.target || !state.structure) return;
        const page = pageOf(link.getAttribute('href'));
        if (!page) {
            // a page the version does not hold, or not for this player: stay, and say so (Devices, Overview)
            const outside = outsidePage(link.getAttribute('href'));
            if (outside) {
                event.preventDefault();
                lastError = 'link to a page outside the version: ' + outside;
                say('signage: blocked link ' + outside, linkTarget(link.getAttribute('href')));
                sendStatus();
            }
            return;
        }
        event.preventDefault();
        if (page.url === state.url && page.hash) {
            location.hash = page.hash;
            return;
        }
        show(page.url, page.hash, true);
    });

    window.addEventListener('popstate', () => {
        const url = new URLSearchParams(location.search).get('url');
        if (state.structure && url && url !== state.url) show(url, location.hash);
    });

    async function initialPage() {
        state.structure = await fetchJson(current?.structure || 'structure.json');
        say('signage: version ' + (current?.version ?? '?'), {key, current, player: state.structure.players?.[key] ?? null, start: state.structure.start});
        if (key) {
            const players = state.structure.players || {};
            state.player = Object.prototype.hasOwnProperty.call(players, key) ? players[key] : null;
            if (!state.player) {
                notice(key, 'Unknown player: assign this key in the CMS.');
                return;
            }
        }
        const wanted = params.get('url');
        let url = state.player?.url;
        if (!assignedPlayer) {
            const node = wanted ? state.structure.urls[wanted] : undefined;
            url = node !== undefined && allowed(node) ? wanted : url || state.structure.start;
        }
        if (!url) {
            notice(state.player?.name || 'Player', 'No page assigned.');
            return;
        }
        await show(url, assignedPlayer && wanted && wanted !== url ? '' : location.hash);
    }

    async function start(attempt = 0) {
        if (attempt === 0) await debugging;
        try {
            await initialPage();
        } catch (error) {
            say('signage: no content' + (attempt ? ' (attempt ' + (attempt + 1) + ')' : ''), String(error), current);
            if (root !== '/' || !(error instanceof ContentPending)) {
                notice('Content unavailable', 'This server did not return a usable content version.');
                return;
            }
            notice('Waiting for content', 'The player will try again automatically.');
            setTimeout(() => start(attempt + 1), Math.min(30000, 1000 * 2 ** attempt));
        }
    }

    /*
     * The server and its players talk over Centrifugo (`/connection/websocket`
     * on the same host, plan §4/§5). The raw JSON protocol, no library:
     * connect, subscribe, publish, answer pings.
     *
     *   signage:all, signage:player.<key>   commands (reload, identify,
     *                                       screenOff, screenOn); being
     *                                       subscribed = online (presence)
     *   signage:status.<key>                what the player shows, on each
     *                                       page and every minute
     *   signage:hello                       its key, also when unknown
     *
     * Where one Centrifugo serves several servers (DEV: the hub of the CMS),
     * every name has the server's prefix from current.json (`channels`):
     * `signage:<prefix>all`. On a device the prefix is empty.
     *
     * Not in the preview of the CMS (root is not `/` there): the CMS has no
     * such hub for players. Elsewhere below the root only with `ws=` in the
     * kiosk URL (a DEV server on the machine of the CMS).
     */
    const STATUS_SECONDS = 60;
    let publish = null;
    const channel = name => 'signage:' + (current?.channels || '') + name;

    function listen(attempt = 0) {
        if ((root !== '/' && !socketUrl) || !('WebSocket' in window)) return;
        const socket = new WebSocket(socketUrl || (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/connection/websocket');
        let id = 0;
        let connected = false;
        const send = command => socket.send(JSON.stringify({id: ++id, ...command}));
        socket.onopen = () => send({connect: {name: 'signage-player'}});
        socket.onmessage = event => {
            for (const line of String(event.data).split('\n')) {
                if (!line) continue;
                const message = JSON.parse(line);
                if (Object.keys(message).length === 0) {
                    socket.send('{}');   // ping → pong
                    continue;
                }
                if (message.connect) {
                    connected = true;
                    say('signage: connected', {socket: socket.url, channels: [channel('all'), ...(key ? [channel('player.' + key)] : [])]});
                    send({subscribe: {channel: channel('all')}});
                    if (key) {
                        send({subscribe: {channel: channel('player.' + key)}});
                        publish = (channel, data) => send({publish: {channel, data}});
                        publish(channel('hello'), {key});
                        sendStatus();
                    }
                }
                const data = message.push?.pub?.data;
                if (data) command(data);
            }
        };
        // the server restarts, the network drops: try again, slower each time (max. 30 s)
        socket.onclose = () => {
            publish = null;
            const wait = Math.min(30000, 1000 * 2 ** (connected ? 0 : attempt));
            if (connected || attempt === 0) say('signage: socket closed, again in ' + wait / 1000 + ' s');
            setTimeout(() => listen(connected ? 0 : attempt + 1), wait);
        };
    }

    // the last script error of the page, until another page is shown
    let lastError = null;
    window.addEventListener('error', event => {
        lastError = String(event.message || 'script error').slice(0, 200);
        say('signage: script error', lastError, (event.filename || '') + ':' + (event.lineno || 0));
    });

    function sendStatus() {
        if (!publish) return;
        try {
            publish(channel('status.' + key), {
                url: state.url,
                error: lastError,
                time: new Date().toISOString(),
                screen: screenOff() ? 'off' : 'on',
            });
        } catch {
            // the socket closes: the next connect sends it again
        }
    }

    setInterval(sendStatus, STATUS_SECONDS * 1000);
    document.addEventListener('signage:page', () => sendStatus());

    function command(data) {
        say('signage: command ' + data.type, data);
        switch (data.type) {
            case 'reload':
                location.reload();
                break;
            case 'identify':
                identify();
                break;
            case 'screenOff':
            case 'screenOn':
                setScreen(data.type === 'screenOn');
                sendStatus();
                break;
        }
        document.dispatchEvent(new CustomEvent('signage:command', {detail: data}));
    }

    /*
     * Overlays sit outside the body: a page change replaces the body, the
     * overlays stay. Styles inline, so the project's CSS does not reach them.
     */
    function overlay(name, css, layer = 0) {
        let element = document.getElementById(name);
        if (!element) {
            element = document.createElement('div');
            element.id = name;
            element.style.cssText = `position:fixed;inset:0;z-index:${2147483647 - layer};` + css;
            document.documentElement.append(element);
        }
        return element;
    }

    // Identify: name and key big on the screen for a while
    let identifyTimer = 0;
    function identify() {
        const box = overlay('signage-identify', 'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1rem;'
            + 'background:rgba(0,0,0,.92);text-align:center;');
        box.textContent = '';
        // each line styled itself: the project's CSS may style every div
        const text = 'margin:0;padding:0;background:none;color:#fff;font-family:system-ui,sans-serif;line-height:1.2;';
        const name = document.createElement('div');
        name.style.cssText = text + 'font-size:7vmin;font-weight:700;';
        name.textContent = state.player?.name || 'Unknown player';
        const line = document.createElement('div');
        line.style.cssText = text + 'font-size:3vmin;font-weight:400;opacity:.85;';
        line.textContent = key + (state.url ? '  ·  ' + state.url : '');
        box.append(name, line);
        clearTimeout(identifyTimer);
        identifyTimer = setTimeout(() => box.remove(), 15000);
    }

    // Screen off: black over everything, kept over reloads until Screen on
    const screenKey = 'signage-screen-off:' + key;
    function screenOff() {
        try {
            return localStorage.getItem(screenKey) === '1';
        } catch {
            return document.getElementById('signage-screen-off') !== null;
        }
    }
    function setScreen(on) {
        try {
            if (on) localStorage.removeItem(screenKey); else localStorage.setItem(screenKey, '1');
        } catch {
            // no storage (private mode): only until the next reload
        }
        if (on) document.getElementById('signage-screen-off')?.remove();
        else overlay('signage-screen-off', 'background:#000;cursor:none;', 1);   // below Identify
    }
    if (key && screenOff()) setScreen(false);

    window.signagePlayer = {state, show};
    listen();
    document.documentElement.classList.add('signage-loading');
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => start(), {once: true});
    else start();
})();
