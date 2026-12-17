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
 * Two ways to show a page:
 *
 *   body    the layer file of the page (`layers/<node>.json`) replaces the
 *           body; the address stays `/player/?key=…&url=<page>`. Versions
 *           without `client` in structure.json, the preview of the CMS,
 *           and `&mode=body`.
 *   client  the client of the website (plan signage-phase8.md): its scripts
 *           from the version, the same layer objects, and this script as
 *           the server - it answers the requests of `server.js` in the
 *           browser from the page and layer files (`pages/…`). Addresses
 *           are those of the pages (`/insel_02/jakob/`); every one of them
 *           holds a copy of the loader, so a reload of one shows that
 *           page again. The key comes with the entry address and stays
 *           in the tab (sessionStorage); *Reload* from the CMS goes back
 *           to the entry address, where the player shows its page from
 *           the CMS.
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

    // The root of the server: `/` on a device and on the DEV server, a path of the CMS in
    // the preview. The page is the entry `<root>player/`, or - with the client of the
    // website, on a server only - the address of a page (`/insel_02/`).
    const atEntry = /\/player\/$/.test(location.pathname);
    const root = atEntry ? new URL('../', location.href).pathname : '/';
    // what the loader read from current.json; without it a version of the old layout
    const current = window.signageCurrent || null;
    const pollOnly = current?.pollOnly === true;
    const contentEvents = current?.contentEvents === true;
    const params = new URLSearchParams(location.search);
    // What the entry address says about the player (key, ws, debug) stays in the tab: the
    // addresses of the pages carry none of it, and a reload of one finds it here. The entry
    // address is the whole truth (no key there: no player); elsewhere an address that names
    // a value wins over the kept one. Per tab, not per browser: two players side by side
    // (DEV) stay two, and a device that was given another key keeps nothing of the old one.
    const kept = name => {
        const given = params.get(name) || '';
        try {
            if (given !== '' || atEntry) {
                if (given !== '') sessionStorage.setItem('signage-' + name, given);
                else sessionStorage.removeItem('signage-' + name);
                return given;
            }
            return sessionStorage.getItem('signage-' + name) || '';
        } catch {
            return given;   // no storage: only what the address says
        }
    };
    const key = kept('key');
    // DEV (server/dev/dev-server-daemon.py): Centrifugo is not on this host, the kiosk URL names it
    const ws = pollOnly ? '' : kept('ws');
    const socketUrl = /^wss?:\/\//.test(ws) ? ws : null;
    // on a server (DEV too: the root of its host) a player with a key shows its page from the CMS, not `url`
    const assignedPlayer = root === '/' && key !== '';
    const state = {structure: null, player: null, url: null, assets: null};

    // DEV: the debug tool (header comment); without it every say() is nothing
    const debug = !pollOnly && kept('debug') === '1';
    const debugging = !debug ? Promise.resolve(false) : new Promise(resolve => {
        const script = document.createElement('script');
        script.src = '/_debug/sysdebug.js';
        script.onload = () => resolve(typeof window.p === 'function');
        script.onerror = () => {
            console.warn('signage: no debug tool at /_debug/ (only the DEV SERVER has one)');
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
    const fetchJson = async (path, signal) => {
        let response;
        try {
            // a file in a version folder never changes; anything else may
            response = await fetch(/^(\/|https?:)/.test(path) ? path : root + path, {
                cache: /\/v\d+\//.test(path) ? 'default' : 'no-store', signal,
            });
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
        if (node !== undefined) return allowed(node) ? 'page ' + node : 'blocked: page ' + node + ' is not for this PLAYER';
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

    // the newest call of show() wins: a page that arrives after a later one was asked for is dropped
    let renderRequest = 0;
    async function show(url, hash = '', push = false) {
        const request = ++renderRequest;
        const node = state.structure.urls[url];
        // also by the back button or `url`: only pages this player may show
        if (node === undefined || !allowed(node)) {
            notice('Not found', url);
            return;
        }
        const layer = await fetchJson(state.structure.pages[node].layer);
        if (request !== renderRequest) return;
        if (state.assets === null) {
            state.assets = (async () => {
                (state.structure.assets.meta || []).forEach(addMeta);
                await Promise.all((state.structure.assets.css || []).map(loadCss));
            })();
        }
        await state.assets;
        if (request !== renderRequest) return;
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
        let fragment = hash.slice(1);
        try {
            fragment = decodeURIComponent(fragment);
        } catch {
            // not an encoded name: as it stands
        }
        const anchor = fragment ? document.getElementById(fragment) : null;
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

    // a page that cannot be shown (its layer is not there) is said to the CMS, as a script error is
    function navigate(url, hash, push = false) {
        show(url, hash, push).catch(error => {
            lastError = error.message;
            say('signage: navigation failed', lastError);
            sendStatus();
        });
    }

    document.addEventListener('click', event => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
        const link = event.target.closest?.('a[href]');
        // with the client of the website its own events take the click, and serve() the request
        if (!link || link.target || !state.structure || client.on) return;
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
        navigate(page.url, page.hash, true);
    });

    window.addEventListener('popstate', () => {
        const url = new URLSearchParams(location.search).get('url');
        if (state.structure && !client.on && url && url !== state.url) navigate(url, location.hash);
    });

    /*
     * The client of the website (plan signage-phase8.md).
     *
     * The version brings the scripts a page of the website loads
     * (structure.json `client`), a page file per address and every layer as
     * a file of its own (`pages/…`, src/Export/Client.php). This script
     * starts the client as a page of the website does and stands in for
     * PHP: `server.js` sends its requests through XMLHttpRequest, and the
     * one of this window answers the pages of the version itself.
     *
     * A navigation is `GET <shown>~<wanted>` (http.diffUrl). The answer is
     * what PHP gives: the client data of the wanted page and its layer
     * tree, every layer `keep` or `new`. A layer is kept when the page
     * shown has the same file in the same place (the identity PHP uses:
     * caller, view, opened page - system panel-diff-rendering.md §6d); the
     * html of a kept layer is not fetched.
     */
    const client = {
        on: false,
        shown: null,          // the address the window shows: what the next diff starts from
        pages: new Map(),     // address of a page file => promise of the file
        layers: new Map(),    // address of a layer file => promise of its html
        lazy: [],             // the classes the loader adds, as it wants them
    };

    /**
     * The entry address with what the tab keeps (key, ws, debug). A full load
     * from there needs nothing but the entry itself: a player gets its page
     * from the CMS, a preview the page named.
     */
    function entryAddress(url) {
        const query = new URLSearchParams();
        if (key) query.set('key', key);
        if (ws) query.set('ws', ws);
        if (debug) query.set('debug', '1');
        if (params.get('mode') === 'body') query.set('mode', 'body');
        if (!key && url) query.set('url', url);
        const text = query.toString();
        return root + 'player/' + (text ? '?' + text : '');
    }

    // on a server only: the preview of the CMS plays below a path (and moves every `/` there)
    const clientMode = () => root.length === 1 && !!current && !!state.structure.client
        && Array.isArray(state.structure.client.scripts) && params.get('mode') !== 'body';

    /** The address as structure.json spells it, or null: `/insel_02/?x#y`, percent-encoded or not. */
    function pageAddress(href) {
        let path = String(href || '').replace(/^https?:\/\/[^/]+/, '').replace(/[?#].*$/, '');
        if (path !== '' && !path.endsWith('/')) path += '/';
        for (const candidate of [path, (() => { try { return decodeURI(path); } catch { return path; } })()]) {
            if (state.structure.urls[candidate] !== undefined) return candidate;
        }
        return null;
    }

    const pageFile = url => {
        const address = state.structure.pages[state.structure.urls[url]]?.page;
        if (!address) return Promise.reject(new Error('no page file for ' + url));
        if (!client.pages.has(address)) {
            client.pages.set(address, fetchJson(address).catch(error => {
                client.pages.delete(address);
                throw error;
            }));
        }
        return client.pages.get(address);
    };

    const layerHtml = address => {
        if (!client.layers.has(address)) {
            client.layers.set(address, fetchJson(address).then(file => String(file.html ?? '')).catch(error => {
                client.layers.delete(address);
                throw error;
            }));
        }
        return client.layers.get(address);
    };

    /** The same layer in the same place: the same file, or the same empty slot. */
    const sameLayer = (shown, wanted) => !!shown && shown.children.length === wanted.children.length && (wanted.file
        ? shown.file === wanted.file
        : !shown.file && shown.data.method === wanted.data.method && shown.data.viewName === wanted.data.viewName
            && (shown.html || '') === (wanted.html || ''));

    /**
     * The commands PHP answers a page request with (the order and the form
     * are those of a real answer): `reference` is the address the window
     * shows (null: nothing yet), `target` the one it wants.
     */
    async function respond(reference, target) {
        const wanted = await pageFile(target);
        const shown = reference && reference !== target ? await pageFile(reference).catch(() => null) : null;
        const loading = [];
        const layerOf = (node, old) => {
            const keep = sameLayer(old, node);
            const layer = {data: {...node.data, type: keep ? 'keep' : 'new'}, html: node.file ? '' : (node.html || ''), childLayers: []};
            if (!keep && node.file) loading.push(layerHtml(node.file).then(html => { layer.html = html; }));
            layer.childLayers = node.children.map((child, index) => layerOf(child, keep ? old.children[index] : null));
            return layer;
        };
        const body = layerOf(wanted.tree, shown ? shown.tree : null);
        await Promise.all(loading);
        const rendererOf = file => (file.data || []).find(entry => entry && entry.route === 'singletons.pages.renderer');
        const data = JSON.parse(JSON.stringify(wanted.data));
        const renderer = rendererOf({data});
        if (renderer) {
            renderer.data.bodyLayer = body;
            const head = renderer.data.headLayer;
            const before = shown ? rendererOf(shown)?.data.headLayer : null;
            if (head && before && JSON.stringify(before) === JSON.stringify(head)) head.data.type = 'keep';
        }
        return [
            {command: 'updateClientData', data},
            {command: 'requestResult', data: {ok: true}},
            {command: 'updateDocument'},
            {command: 'loadJS', scriptFiles: client.lazy},
        ];
    }

    /** Answers a request of the client: [status, body]. */
    async function serve(method, href) {
        if (method !== 'get') {
            // an action or a form: nobody is there to carry it out. An empty answer, and a word in the debug tool.
            say('signage: ' + method.toUpperCase() + ' ' + href + ' has no answer on a signage SERVER');
            return [200, '[]'];
        }
        const raw = String(href).replace(/^https?:\/\/[^/]+/, '');
        const cut = raw.indexOf('~');
        const reference = cut === -1 ? null : pageAddress(raw.slice(0, cut));
        const target = pageAddress(cut === -1 ? raw : raw.slice(cut + 1));
        if (target === null || !allowed(state.structure.urls[target])) {
            // a page the version does not hold, or not for this player: stay, and say so (Devices, Overview)
            lastError = 'link to a page outside the version: ' + (cut === -1 ? raw : raw.slice(cut + 1));
            say('signage: blocked ' + lastError);
            sendStatus();
            return [404, ''];
        }
        try {
            // only what the window really shows is a reference; anything else: the whole page
            const commands = await respond(reference !== null && reference === client.shown ? reference : null, target);
            client.shown = target;
            lastError = null;
            // after the client has applied the answer
            setTimeout(() => clientShows(target, true), 0);
            return [200, JSON.stringify(commands)];
        } catch (error) {
            say('signage: no answer for ' + target, String(error));
            return [503, ''];
        }
    }

    /** The window shows a page of the version: for the status, the debug tool and the project. */
    function clientShows(url, link) {
        const node = state.structure.urls[url];
        state.url = url;
        document.documentElement.classList.remove('signage-loading');
        if (debug && window.sysdebug) {
            say('signage: page ' + url + (link ? ' (link)' : ''), {node: Number(node), title: document.title, file: state.structure.pages[node]?.page});
            pageTree();
        }
        document.dispatchEvent(new CustomEvent('signage:page', {detail: {url, node, player: state.player}}));
    }

    /**
     * XMLHttpRequest of this window: a request to this host is answered by
     * serve(), any other goes out as it is. `server.js` uses open,
     * setRequestHeader, send, readyState, status, responseText,
     * onreadystatechange, the `loadend` event and `upload`.
     */
    function installServer() {
        const Real = window.XMLHttpRequest;
        window.XMLHttpRequest = class extends Real {
            #local = null;
            #state = 0;
            #status = 0;
            #text = '';
            open(method, url, ...rest) {
                let target = null;
                try {
                    target = new URL(url, location.href);
                } catch {
                    // the real one says what is wrong with it
                }
                if (!target || target.origin !== location.origin) {
                    this.#local = null;
                    return super.open(method, url, ...rest);
                }
                this.#local = {method: String(method).toLowerCase(), href: String(url)};
                this.#state = 1;
            }
            setRequestHeader(name, value) {
                if (!this.#local) super.setRequestHeader(name, value);
            }
            get readyState() { return this.#local ? this.#state : super.readyState; }
            get status() { return this.#local ? this.#status : super.status; }
            get statusText() { return this.#local ? (this.#status === 200 ? 'OK' : '') : super.statusText; }
            get responseText() { return this.#local ? this.#text : super.responseText; }
            get response() { return this.#local ? this.#text : super.response; }
            getResponseHeader(name) {
                if (!this.#local) return super.getResponseHeader(name);
                return String(name).toLowerCase() === 'content-type' ? 'application/json' : null;
            }
            getAllResponseHeaders() {
                return this.#local ? 'content-type: application/json\r\n' : super.getAllResponseHeaders();
            }
            abort() {
                if (!this.#local) super.abort();
            }
            send(body) {
                if (!this.#local) return super.send(body);
                serve(this.#local.method, this.#local.href).catch(error => {
                    say('signage: the local SERVER failed', String(error));
                    return [500, ''];
                }).then(([status, text]) => {
                    this.#status = status;
                    this.#text = text;
                    this.#state = 4;
                    this.dispatchEvent(new Event('readystatechange'));
                    this.dispatchEvent(new ProgressEvent(status >= 200 && status < 400 ? 'load' : 'error'));
                    this.dispatchEvent(new ProgressEvent('loadend'));
                });
            }
        };
    }

    const loadScript = src => new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = src;
        script.async = false;
        script.onload = () => resolve();
        script.onerror = () => reject(new ContentPending(src + ': not loaded'));
        document.head.append(script);
    });

    /**
     * Starts the client of the website on a page of the version, the way a
     * page of the website starts it: settings, the scripts in their order,
     * the client data of the page, then the classes the loader adds - when
     * they are there the client builds its objects and renders the page.
     */
    async function startClient(url) {
        const recipe = state.structure.client;
        client.on = true;
        // the address of the page, as on the website; what the entry address said is kept in the tab
        history.replaceState(null, '', url + (atEntry ? '' : location.hash));
        const first = await respond(null, url);

        window.settings = Object.assign({}, recipe.settings, {
            protocol: location.protocol.replace(':', ''),
            host: location.host,
            hostUrl: location.origin,
            root: '/',
            rootUrl: location.origin + '/',
            siteRoot: '/',
            siteUrl: location.origin + '/',
            projectRoot: recipe.roots.app,
            sysRoot: recipe.roots.sys,
            sysUrl: location.origin + recipe.roots.sys,
            packageRoots: {...recipe.roots.packages},
            requestRoot: url,
            requestUrl: location.origin + url,
            requestPath: url,
            PUBLIC_VERSIONAPPENDIX: '',
            debug: !!(debug && window.sysdebug),
        });
        // The loader builds the address of a class from a root and a path. A file of a version
        // lies in the folder of the version that brought it: every class gets the folder of
        // its file as a root of its own.
        client.lazy = (recipe.lazy || []).map(info => {
            const cut = info.address.lastIndexOf('/') + 1;
            const folder = 'signage:' + info.address.slice(0, cut);
            window.settings.packageRoots[folder] = info.address.slice(0, cut);
            const {address, ...rest} = info;
            return {...rest, root: folder, src: address.slice(cut)};
        });

        installServer();
        (state.structure.assets.meta || []).forEach(addMeta);
        await Promise.all((state.structure.assets.css || []).map(loadCss));
        // the title of the loader would stand before the one of the page (the client puts its meta tags last)
        document.head.querySelector('title:not([data-cms-meta])')?.remove();
        document.body.className = '';
        if (recipe.bodyId) document.body.id = recipe.bodyId;
        // where pagesRenderer.js mounts the body layer (cms site.php prints the same)
        document.body.innerHTML = '<template id="systemPagesBodyPlaceholder"></template>';
        for (const src of recipe.scripts) await loadScript(src);

        const sys = window.sys;
        if (!sys || !sys.lib || !sys.loader) throw new Error('the client of the website did not start');
        document.addEventListener('cms:loading', event => {
            if (event.detail === 'error') say('signage: the client could not load all its scripts');
        });
        // sys.js waits for DOMContentLoaded, which is long past in this window
        sys.DOMContentLoaded = true;
        sys.onloadFuncs.splice(0).forEach(func => func());
        const rendered = new Promise(resolve => document.addEventListener('cms:rendered', resolve, {once: true}));
        sys.lib.updateClientData(first[0].data);
        sys.loader.addScripts(client.lazy);
        await rendered;
        client.shown = url;
        lastError = null;
        try {
            sessionStorage.removeItem('signage-tries');
        } catch {
            // no storage
        }
        clientShows(url, false);
    }

    async function initialPage() {
        state.structure = await fetchJson(current?.structure || 'structure.json');
        say('signage: version ' + (current?.version ?? '?'), {key, current, player: state.structure.players?.[key] ?? null, start: state.structure.start});
        if (key) {
            const players = state.structure.players || {};
            state.player = Object.prototype.hasOwnProperty.call(players, key) ? players[key] : null;
            if (!state.player) {
                if (/^fx-[0-9a-f]{28}$/.test(key)) {
                    notice('Waiting for a page', 'In Signage, add this PLAYER, choose a page and publish it.');
                } else {
                    notice(key, 'Unknown PLAYER: assign this key in the CMS.');
                }
                return;
            }
        }
        // Which page. At the entry a player with a key shows its page from the CMS, whatever
        // `url` says (assignedPlayer) - a device starts there, and *Reload* returns there. At
        // the address of a page (client mode) the address counts: a reload of
        // `/insel_02/jakob/` shows that page, as on the website - if this player may show it;
        // else its own page. Without a key (preview): `url`, the address, the start page.
        const here = atEntry ? null : pageAddress(location.pathname);
        const wanted = params.get('url') || here;
        let url = state.player?.url;
        if (!assignedPlayer || here) {
            const node = wanted ? state.structure.urls[wanted] : undefined;
            url = node !== undefined && allowed(node) ? wanted : url || state.structure.start;
        }
        if (!url) {
            notice(state.player?.name || 'PLAYER', 'No page assigned. Choose a page and publish it in Signage.');
            return;
        }
        if (clientMode()) {
            await startClient(url);
            return;
        }
        // the hash belongs to the address that was asked for, not to the page shown in its place
        await show(url, wanted && wanted !== url ? '' : location.hash);
    }

    async function start(attempt = 0) {
        if (attempt === 0) await debugging;
        try {
            await initialPage();
        } catch (error) {
            say('signage: no content' + (attempt ? ' (attempt ' + (attempt + 1) + ')' : ''), String(error), current);
            if (root !== '/' || !(error instanceof ContentPending)) {
                notice('Content unavailable', 'This SERVER did not return a usable content version.');
                return;
            }
            notice('Waiting for content', 'The PLAYER will try again automatically.');
            if (client.on) {
                // the client of the website has begun to load: it starts once per document. A new
                // document then, and the number of tries with it.
                let tries = 0;
                try {
                    tries = Number(sessionStorage.getItem('signage-tries')) || 0;
                    sessionStorage.setItem('signage-tries', String(tries + 1));
                } catch {
                    // no storage: every try waits a second
                }
                setTimeout(() => location.assign(entryAddress(state.url)), Math.min(30000, 1000 * 2 ** tries));
                return;
            }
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

    let checkingVersion = false;
    let checkAgain = false;
    async function checkCurrentVersion() {
        if (!assignedPlayer || !current) return;
        if (checkingVersion) {
            checkAgain = true;
            return;
        }
        checkingVersion = true;
        const request = new AbortController();
        const timeout = setTimeout(() => request.abort(), 8000);
        try {
            const latest = await fetchJson('current.json', request.signal);
            if (Number.isSafeInteger(latest.version) &&
                (latest.version !== current.version || latest.structure !== current.structure ||
                    latest.player !== current.player)) {
                location.replace(entryAddress());
            }
        } catch {
            // The currently loaded version keeps playing if the server is unreachable.
        } finally {
            clearTimeout(timeout);
            checkingVersion = false;
            if (checkAgain) {
                checkAgain = false;
                checkCurrentVersion();
            }
        }
    }

    function listenForContent(attempt = 0) {
        const events = new EventSource('/.well-known/fluxo-content-events');
        events.onmessage = ({ data }) => {
            const message = JSON.parse(data);
            if (message.connect?.subs?.['state:content']) {
                attempt = 0;
                checkCurrentVersion();
                return;
            }
            const push = message.push || message;
            if (push.channel === 'state:content' && push.pub?.data?.type === 'reload') {
                checkCurrentVersion();
            }
        };
        events.onerror = () => {
            events.close();
            setTimeout(() => listenForContent(attempt + 1), Math.min(30000, 1000 * 2 ** attempt));
        };
    }

    function listen(attempt = 0) {
        if ((root !== '/' && !socketUrl) || !('WebSocket' in window)) return;
        const socket = new WebSocket(socketUrl || (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/connection/websocket');
        let id = 0;
        let connected = false;
        let allSubscription = 0;
        const send = command => {
            const messageId = ++id;
            socket.send(JSON.stringify({id: messageId, ...command}));
            return messageId;
        };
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
                    allSubscription = send({subscribe: {channel: channel('all')}});
                    if (key) {
                        send({subscribe: {channel: channel('player.' + key)}});
                        publish = (channel, data) => send({publish: {channel, data}});
                        publish(channel('hello'), {key});
                        sendStatus();
                    }
                }
                if (message.subscribe && message.id === allSubscription) checkCurrentVersion();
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

    function command(data) {
        say('signage: command ' + data.type, data);
        switch (data.type) {
            case 'reload':
                // with the client of the website the address is that of a page, without the key
                if (client.on) location.assign(entryAddress(state.url));
                else location.reload();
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
            + 'background:#1f3a45;text-align:center;');
        box.textContent = '';
        // each line styled itself: the project's CSS may style every div
        const text = 'margin:0;padding:0;background:none;color:#fff;font-family:system-ui,sans-serif;line-height:1.2;';
        const name = document.createElement('div');
        name.style.cssText = text + 'font-size:7vmin;font-weight:700;';
        name.textContent = state.player?.name || 'Unknown PLAYER';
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

    window.signagePlayer = {state, show, client};
    if (contentEvents && 'EventSource' in window) {
        if (assignedPlayer) listenForContent();
    } else if (!pollOnly) {
        setInterval(sendStatus, STATUS_SECONDS * 1000);
        document.addEventListener('signage:page', sendStatus);
        listen();
    }
    document.documentElement.classList.add('signage-loading');
    if (root.includes('/live.') && window.parent !== window) {
        document.addEventListener('signage:page', () => window.parent.postMessage('fluxo:page-ready', '*'));
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => start(), {once: true});
    else start();
})();
