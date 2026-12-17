#!/usr/bin/env python3
"""
dev-server-daemon — plays a fluxo Signage SERVER on the DEV machine of the
CMS, without a device (plan §10, phase 6). One process (no service): the
same agent as on the NanoPi and its own small web server in place of
Caddy, which serves the active version at the root of its host and passes
/connection/ on to Centrifugo - the player sees what it sees on a device.

Started in a console, or by *Start* in the CMS (Devices → the server; a
console window of its own, the output also in <data>/daemon.log,
src/Gui/DevServer.php start()).
The CMS sees whether it runs on the relay: its agent listens on
signage:<prefix>agent, the channel is open as long as it runs.

*Restart* and *Stop* in the CMS are commands to it: `restart` starts it
anew with the same arguments (and the current code), `stop` ends it; the
last report says `stopped`, so the CMS shows it at once. A command given
before the daemon started is refused, not carried out - else a click while
it was down would end the next start at once. Ctrl+C stops it too.

Centrifugo is the one of the CMS (systopic/relay, Laragon): on LIVE the
CMS and the server each have their own, joined over the VPN; on DEV the
one plays both. So that several DEV servers do not hear each other, every
channel has the server's prefix (`signage:<prefix>all`, --channels). The
hub pokes the agent there (signage:<prefix>agent) on Deliver, Activate and
commands. The config needs (once, relay/bin/windows/install.ps1 writes the
rest): namespace `signage` (presence, history, publish), anonymous connect
(the players have no token), `uni_sse` on, http://127.0.0.1:8402 among the
allowed origins — the script says what is missing.

  python server/dev/dev-server-daemon.py --hub <hub url> --key <server key>
         --data <folder> --channels <prefix>
         [--centrifugo-config C:/laragon/etc/centrifugo/config.json]
         [--port 8402] [--bind 127.0.0.1] [--ca-file <PEM>] [--once] [--log <file>]

  --data      the server's own files: site/ (what it serves), manifests/
              (e.g. <project>/var/signage/dev/dekarium-01: not served by
              the CMS host, not synced)
  --channels  before every channel name: `<project>.<server>.`
  --port      the web SERVER of the PLAYERS
  --bind      127.0.0.1: players on this machine; 0.0.0.0: also devices in the LAN
  --ca-file   trust this CMS CA in addition to the system trust store
  --log       also write output to rotating files (Start: <data>/daemon.log)

The CMS shows the line for a server under Devices → the server → Setup.
The players: a browser (best one not signed in to the CMS),

  http://127.0.0.1:8402/player/?key=<PLAYER key>

A version addresses its files from the root of its host (`/v12/css/…`):
it cannot be served below a path of the CMS host (the preview of the CMS
readdresses them). Ctrl+C stops it.

The debug tool of the CMS (packages/tools/debug), DEV only: the CMS puts
it into its pages with PHP, the player gets only data from there. So this
web server hands it out under /_debug/ (sysdebug.js: the client scripts in
the order of frontend.php, its styles, a config for this host), and the
player loads it with `&debug=1` in its URL. A device has no /_debug/.

  --debug-tool  the folder of the tool (js/, css/, frontend.php); found by
                itself next to packages/signage or above the project
"""

import argparse
import functools
import http.server
import importlib.util
import json
import logging.handlers
import mimetypes
import os
import re
import select
import socket
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONED = re.compile(r'/v\d+/')
CENTRIFUGO_CONFIG = 'C:/laragon/etc/centrifugo/config.json'
PLAYERS = 'http://127.0.0.1:8402'

for extension, kind in {'.webp': 'image/webp', '.mp4': 'video/mp4', '.svg': 'image/svg+xml', '.json': 'application/json',
                        '.js': 'text/javascript', '.woff2': 'font/woff2', '.ttf': 'font/ttf'}.items():
    mimetypes.add_type(kind, extension)


def load_agent():
    # no __pycache__ in the package: the sync would carry it along
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('signage_agent', os.path.join(HERE, '..', 'agent', 'signage-agent.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def hub_config(path):
    """
    The Centrifugo of the CMS: its ports, API key and token secret, and
    what it still lacks for signage (a list of sentences, empty when fine).
    """
    with open(path, encoding='utf-8') as source:
        config = json.load(source)
    server = config.get('http_server') or {}
    client = config.get('client') or {}
    namespace = next((n for n in (config.get('channel') or {}).get('namespaces') or [] if n.get('name') == 'signage'), None)
    missing = []
    if namespace is None:
        missing.append('channel.namespaces: {"name": "signage", "presence": true, "history_size": 20, "history_ttl": "600s",'
                       ' "join_leave": true, "force_push_join_leave": true,'
                       ' "allow_subscribe_for_anonymous": true, "allow_subscribe_for_client": true,'
                       ' "allow_publish_for_anonymous": true, "allow_publish_for_client": true}')
    elif not (namespace.get('join_leave') and namespace.get('force_push_join_leave')):
        # it runs without: a player that comes or goes then shows with the next round of the agent
        print(f'{path}: the namespace signage has no "join_leave": true, "force_push_join_leave": true -'
              ' players that connect or are gone are reported with the next round, not at once', flush=True)
    if not client.get('allow_anonymous_connect_without_token'):
        missing.append('client.allow_anonymous_connect_without_token: true (the players have no token)')
    origins = client.get('allowed_origins') or []
    if '*' not in origins and PLAYERS not in origins:
        missing.append(f'client.allowed_origins: add "{PLAYERS}"')
    if not (config.get('uni_sse') or {}).get('enabled'):
        missing.append('uni_sse.enabled: true (the agent listens for the hub)')
    return {
        'client': int(server.get('port') or 8000),
        'api': int(server.get('internal_port') or 8001),
        'key': (config.get('http_api') or {}).get('key', ''),
        'secret': ((client.get('token') or {}).get('hmac_secret_key') or ''),
    }, missing


def wait_for(url, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return True
        except OSError:
            time.sleep(0.3)
    return False


def find_debug_tool(explicit):
    """The folder of packages/tools/debug, or None: next to packages/signage, or above the project."""
    if explicit:
        return os.path.abspath(explicit) if os.path.isfile(os.path.join(explicit, 'frontend.php')) else None
    starts = [os.path.realpath(HERE), os.getcwd()]   # realpath: vendor/systopic/signage is a junction on DEV
    for start in starts:
        folder = start
        while True:
            for candidate in (os.path.join(folder, 'tools', 'debug'), os.path.join(folder, 'packages', 'tools', 'debug')):
                if os.path.isfile(os.path.join(candidate, 'frontend.php')) and os.path.isdir(os.path.join(candidate, 'js')):
                    return candidate
            parent = os.path.dirname(folder)
            if parent == folder:
                break
            folder = parent
    return None


def debug_bundle(tool, site_url, site_folder):
    """
    /_debug/sysdebug.js: what frontend::render() puts into a page of the
    CMS, for the player - the scripts in their order (SCRIPTS of
    frontend.php, the one list), the styles linked from /_debug/css/, and
    the config the client wants (sysdebug.php getConfig()) for this host.
    No prompts of a request: the player prints its own (p()).
    """
    with open(os.path.join(tool, 'frontend.php'), encoding='utf-8') as source:
        php = source.read()
    lists = {}
    for name in ('SCRIPTS', 'STYLES'):
        match = re.search(r'const\s+' + name + r'\s*=\s*\[(.*?)\];', php, re.S)
        lists[name] = re.findall(r"'([A-Za-z0-9_]+)'", match.group(1)) if match else []
    if not lists['SCRIPTS']:
        raise ValueError('no SCRIPTS in frontend.php')
    root = site_folder.replace('\\', '/').rstrip('/') + '/'
    config = {
        'project': 'signage-player',   # the localStorage key of the prompts' state
        'source': '',
        'http': {'siteUrl': site_url, 'hostUrl': site_url.rstrip('/'), 'root': '/', 'debugRoot': '/_debug/'},
        'fs': {'root': root, 'debugRoot': tool.replace('\\', '/').rstrip('/') + '/'},
        'paths': {'root': root},
        'syscoder': {'path': None},
        'typeLabels': {'string': 'str', 'boolean': 'bool', 'integer': 'int', 'double': 'float', 'number': 'num'},
    }
    styles = json.dumps(['/_debug/css/' + name + '.css' for name in lists['STYLES']])
    parts = []
    for name in lists['SCRIPTS']:
        with open(os.path.join(tool, 'js', name + '.js'), encoding='utf-8') as source:
            parts.append(f'/* {name}.js */\n' + source.read())
        if name == 'debug':
            # the shadow root before the rest binds to it (in the CMS: DOMContentLoaded comes later)
            parts.append(f'sysdebug.loadStyles({styles}, true);')
    parts.append('sysdebug.update({config: Object.assign(' + json.dumps(config) + ', {requesttime: performance.timeOrigin / 1000}), prompts: []});')
    return '\n'.join(parts).encode('utf-8')


class Part:
    """A file from an offset, so many bytes (an answer to a Range request)."""

    def __init__(self, source, length):
        self.source, self.left = source, length

    def read(self, size=-1):
        if self.left <= 0:
            return b''
        data = self.source.read(self.left if size < 0 else min(size, self.left))
        self.left -= len(data)
        return data

    def close(self):
        self.source.close()


class Handler(http.server.SimpleHTTPRequestHandler):
    """Caddy of the device, small: site/ at the root, Range for videos, /connection/ to Centrifugo."""

    protocol_version = 'HTTP/1.1'

    def __init__(self, *args, centrifugo_port=8000, debug_tool=None, **kwargs):
        self.centrifugo_port = centrifugo_port
        self.debug_tool = debug_tool
        super().__init__(*args, **kwargs)

    def log_message(self, format, *args):
        pass   # a page asks for hundreds of files

    def end_headers(self):
        self.send_header('Accept-Ranges', 'bytes')
        # a version folder never changes; current.json and the loaders do (as the Caddyfile)
        self.send_header('Cache-Control', 'public, max-age=31536000, immutable' if VERSIONED.match(self.path) else 'no-cache')
        super().end_headers()

    def do_GET(self):
        if self.path.startswith('/connection/'):
            return self.tunnel()
        if self.path.startswith('/_debug/'):
            return self.debug()
        return super().do_GET()

    def debug(self):
        """The debug tool of the CMS (DEV only): /_debug/sysdebug.js, /_debug/css/<name>.css, /_debug/js/<name>.js."""
        path = self.path.split('?', 1)[0]
        if self.debug_tool is None:
            self.send_error(404, 'debug tool not found (dev-server-daemon.py --debug-tool)')
            return
        if path == '/_debug/sysdebug.js':
            try:
                host = self.headers.get('Host') or f'127.0.0.1:{self.server.server_address[1]}'
                body, kind = debug_bundle(self.debug_tool, f'http://{host}/', self.directory), 'text/javascript; charset=utf-8'
            except (OSError, ValueError) as error:
                self.send_error(500, f'debug tool: {error}')
                return
        else:
            match = re.fullmatch(r'/_debug/(css|js)/([A-Za-z0-9_]+)\.(css|js)', path)
            file = os.path.join(self.debug_tool, match.group(1), match.group(2) + '.' + match.group(3)) if match and match.group(1) == match.group(3) else None
            if file is None or not os.path.isfile(file):
                self.send_error(404)
                return
            with open(file, 'rb') as source:
                body = source.read()
            kind = ('text/css' if match.group(1) == 'css' else 'text/javascript') + '; charset=utf-8'
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def send_head(self):
        path = self.translate_path(self.path)
        wanted = self.headers.get('Range')
        if not wanted or not os.path.isfile(path):
            return super().send_head()
        size = os.path.getsize(path)
        match = re.match(r'bytes=(\d*)-(\d*)$', wanted.strip())
        if not match or (match.group(1) == '' and match.group(2) == ''):
            return super().send_head()
        if match.group(1) == '':
            start, end = max(0, size - int(match.group(2))), size - 1
        else:
            start = int(match.group(1))
            end = min(int(match.group(2)), size - 1) if match.group(2) else size - 1
        if start >= size or start > end:
            self.send_response(416)
            self.send_header('Content-Range', f'bytes */{size}')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return None
        source = open(path, 'rb')
        source.seek(start)
        self.send_response(206)
        self.send_header('Content-Type', self.guess_type(path))
        self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.send_header('Content-Length', str(end - start + 1))
        self.end_headers()
        return Part(source, end - start + 1)

    def tunnel(self):
        """The WebSocket of a player, byte for byte to Centrifugo (as Caddy's reverse_proxy)."""
        try:
            upstream = socket.create_connection(('127.0.0.1', self.centrifugo_port), timeout=5)
        except OSError:
            self.send_error(502, 'Centrifugo does not answer')
            return
        upstream.settimeout(None)
        head = f'{self.command} {self.path} {self.request_version}\r\n'
        head += ''.join(f'{name}: {value}\r\n' for name, value in self.headers.items()) + '\r\n'
        upstream.sendall(head.encode('latin-1'))
        sockets = [self.connection, upstream]
        try:
            while True:
                ready, _, broken = select.select(sockets, [], sockets, 300)
                if broken:
                    break
                for sock in ready:
                    data = sock.recv(65536)
                    if not data:
                        return
                    (upstream if sock is self.connection else self.connection).sendall(data)
        except OSError:
            pass
        finally:
            upstream.close()
            self.close_connection = True


class Tee:
    """Write the same text to the console and a shared rotating log."""

    def __init__(self, stream, log):
        self.stream, self.log = stream, log

    def write(self, data):
        if self.stream is not None:
            try:
                self.stream.write(data)
                self.stream.flush()
            except (OSError, ValueError):
                pass
        if data:
            self.log.handle(logging.LogRecord('signage', logging.INFO, '', 0, data, (), None))
        return len(data)

    def flush(self):
        pass

    def __getattr__(self, name):
        return getattr(self.stream or self.log.stream, name)


def keep_log(path):
    log = logging.handlers.RotatingFileHandler(path, maxBytes=1024 * 1024, backupCount=2,
                                               encoding='utf-8', errors='replace')
    log.terminator = ''
    # stderr also uses this handler. Avoid recursive logging after a disk error.
    logging.raiseExceptions = False
    sys.stdout = Tee(sys.stdout, log)
    sys.stderr = Tee(sys.stderr, log)


class Stop(BaseException):
    """`stop` or `restart` was carried out: out of the agent's loop (it catches Exception, not this)."""

    def __init__(self, restart=False):
        super().__init__('restart' if restart else 'stop')
        self.restart = restart


def dev_agent(module, started):
    """
    The agent of the device; `stop` and `restart` mean this daemon here
    (on a device: `restart` = Caddy and Centrifugo, `stop` unknown).
    """

    class DevAgent(module.Agent):
        ending = None   # 'stop' | 'restart', once carried out

        def execute(self, name, player, command=None):
            if name not in ('stop', 'restart'):
                return super().execute(name, player, command)
            created = (command or {}).get('created')
            if isinstance(created, (int, float)) and created < started:
                return (False, 'given before this daemon started: not carried out')
            self.ending = name
            return (True, 'restarting the DEV server' if name == 'restart' else 'stopping the DEV server')

        def report_extra(self):
            # the CMS shows it stopped at once (Gui\DevServer::status); a restart comes back by itself
            return {'stopped': True} if self.ending == 'stop' else {}

        def carry_out(self, commands):
            super().carry_out(commands)
            if self.ending:
                # tell the hub before the process ends; else the next start confirms it
                try:
                    self.report()
                except module.HubError as e:
                    module.log(f'report before {self.ending}:', e)
                raise Stop(restart=self.ending == 'restart')

    return DevAgent


def restart_self():
    """The same command line again, as a new process with this one's output (console or log); then this one ends."""
    # -u: unbuffered, as Gui/DevServer start() runs it - its output goes to a log
    command = [sys.executable, '-u'] + sys.argv
    options = {'start_new_session': True} if os.name != 'nt' else {}
    subprocess.Popen(command, cwd=os.getcwd(), **options)


def serve(folder, address, port, centrifugo_port, debug_tool=None):
    handler = functools.partial(Handler, directory=folder, centrifugo_port=centrifugo_port, debug_tool=debug_tool)
    server = http.server.ThreadingHTTPServer((address, port), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    parser = argparse.ArgumentParser(description='fluxo Signage SERVER on the DEV machine')
    parser.add_argument('--hub', required=True)
    parser.add_argument('--key', required=True)
    parser.add_argument('--data', required=True)
    parser.add_argument('--channels', required=True, help='prefix of every channel name, <project>.<server>.')
    parser.add_argument('--centrifugo-config', default=CENTRIFUGO_CONFIG, help='the Centrifugo of the CMS (systopic/relay)')
    parser.add_argument('--port', type=int, default=8402, help='the web SERVER of the PLAYERS')
    parser.add_argument('--bind', default='127.0.0.1', help='address of the web SERVER (0.0.0.0: devices in the LAN too)')
    parser.add_argument('--ca-file', default=os.environ.get('SIGNAGE_CMS_CA_FILE'),
                        help='PEM file containing the CMS CA (or set SIGNAGE_CMS_CA_FILE)')
    parser.add_argument('--once', action='store_true', help='one round of the agent, then stop')
    parser.add_argument('--debug-tool', help='packages/tools/debug (default: found by itself)')
    parser.add_argument('--log', help='also write the output to this file (Start in the CMS: <data>/daemon.log)')
    args = parser.parse_args()
    if args.log:
        keep_log(args.log)

    data = os.path.abspath(args.data)
    site = os.path.join(data, 'site')
    os.makedirs(site, exist_ok=True)
    hub, missing = hub_config(args.centrifugo_config)
    if missing:
        print(f'{args.centrifugo_config} lacks for signage (then restart Centrifugo):', file=sys.stderr)
        for line in missing:
            print('  ' + line, file=sys.stderr)
        return 1
    api = f'http://127.0.0.1:{hub["api"]}'
    if not wait_for(api + '/health', 2):
        print(f'Centrifugo does not answer on {api} (Laragon: started with Apache, see systopic/relay bin/README.md)', file=sys.stderr)
        return 1
    started = time.time()
    agent = load_agent()
    web = None
    try:
        if not args.once:
            debug_tool = find_debug_tool(args.debug_tool)
            web = serve(site, args.bind, args.port, hub['client'], debug_tool)
            host = '127.0.0.1' if args.bind in ('127.0.0.1', '0.0.0.0') else args.bind
            print(f'PLAYERS:    http://{host}:{args.port}/player/?key=<PLAYER key>', flush=True)
            if debug_tool:
                print(f'debug:      http://{host}:{args.port}/player/?key=<PLAYER key>&debug=1 (tool: {debug_tool})', flush=True)
            else:
                print('debug:      packages/tools/debug not found (--debug-tool <folder>)', flush=True)
            print(f'centrifugo: ws://{host}:{args.port}/connection/websocket -> 127.0.0.1:{hub["client"]}, channels signage:{args.channels}...', flush=True)
        return dev_agent(agent, started)({
            'hub': args.hub,
            'key': args.key,
            'data': data,
            'ca_file': args.ca_file,
            'centrifugo': {
                'api': api + '/api',
                'key': hub['key'],
                'client': f'http://127.0.0.1:{hub["client"]}',
                'secret': hub['secret'],
                'prefix': args.channels,
            },
        }).run(once=args.once)
    except KeyboardInterrupt:
        return 0
    except Stop as stop:
        if web is not None:
            # the port free before the new one binds it
            web.shutdown()
            web.server_close()
            web = None
        if stop.restart:
            print('restarting from the CMS', flush=True)
            restart_self()
        else:
            print('stopped from the CMS', flush=True)
        return 0
    finally:
        if web is not None:
            web.shutdown()


if __name__ == '__main__':
    sys.exit(main())
