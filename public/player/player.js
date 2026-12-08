/*
 * Fluxo Signage player (systopic/signage, plan §4).
 *
 * The kiosk browser opens `/player/?key=<player key>` on its server. This
 * script loads `structure.json` of the active version, finds the player by
 * its key and shows the page it hangs on: the layer file of that address
 * (`layers/<node>.json`) goes into the body; the stylesheets and scripts of
 * the project are loaded once. Links to other pages of the version load
 * their layer instead of a request to the CMS. The address stays
 * `/player/?key=…&url=<page>` so a reload shows the same page.
 *
 * Without a key the version's first page is shown (preview); with an
 * unknown key the player shows its key, to be assigned in the CMS.
 */
(() => {
    'use strict';

    // the folder above player/: `/` on the server, a path of the CMS in the preview
    const root = new URL('../', document.currentScript?.src || location.href).pathname;
    const params = new URLSearchParams(location.search);
    const key = params.get('key') || '';
    const state = {structure: null, player: null, url: null, assets: null};

    const fetchJson = async path => {
        const response = await fetch(root + path, {cache: 'no-store'});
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
        query.set('url', url);
        return location.pathname + '?' + query.toString() + hash;
    }

    /** The page of an address of the version, or null. */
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
        return node === undefined ? null : {url: path, hash: target.hash};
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
        document.dispatchEvent(new CustomEvent('signage:page', {detail: {url, node, player: state.player}}));
    }

    document.addEventListener('click', event => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
        const link = event.target.closest?.('a[href]');
        if (!link || link.target || !state.structure) return;
        const page = pageOf(link.getAttribute('href'));
        if (!page) return;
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

    async function start() {
        try {
            state.structure = await fetchJson('structure.json');
        } catch (error) {
            notice('No content', 'This server has no active version yet.');
            return;
        }
        if (key) {
            state.player = state.structure.players[key] || null;
            if (!state.player) {
                notice(key, 'Unknown player: assign this key in the CMS.');
                return;
            }
        }
        const wanted = params.get('url');
        const url = (wanted && state.structure.urls[wanted] !== undefined) ? wanted : (state.player?.url || state.structure.start);
        if (!url) {
            notice(state.player?.name || 'Player', 'No page assigned.');
            return;
        }
        await show(url, location.hash);
    }

    /*
     * The server tells its players over Centrifugo (`/connection/websocket`
     * on the same host, plan §4/§5): `reload` when it switched to another
     * version. Channels `signage:all` and `signage:player.<key>`. The raw
     * JSON protocol, no library: connect, subscribe, answer pings. Not in
     * the preview of the CMS (root is not `/` there): the CMS has no such
     * hub for players.
     */
    function listen(attempt = 0) {
        if (root !== '/' || !('WebSocket' in window)) return;
        const socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/connection/websocket');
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
                    send({subscribe: {channel: 'signage:all'}});
                    if (key) send({subscribe: {channel: 'signage:player.' + key}});
                }
                const data = message.push?.pub?.data;
                if (data) command(data);
            }
        };
        // the server restarts, the network drops: try again, slower each time (max. 30 s)
        socket.onclose = () => setTimeout(() => listen(connected ? 0 : attempt + 1), Math.min(30000, 1000 * 2 ** attempt));
    }

    function command(data) {
        if (data.type === 'reload') location.reload();
        document.dispatchEvent(new CustomEvent('signage:command', {detail: data}));
    }

    window.signagePlayer = {state, show};
    listen();
    document.documentElement.classList.add('signage-loading');
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
    else start();
})();
