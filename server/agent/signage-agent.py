#!/usr/bin/env python3
"""
signage-agent — the part of a Fluxo Signage server that talks to the hub
(systopic/signage, plan §5, hub protocol v1: src/Hub/Endpoint.php).

Every few seconds it reports to the hub and gets back what it is to do:

  deliver vN   fetch version N: the manifest, then every file it does not
               hold yet (by sha256, resumable), check each file, put it
               where the manifest says (site/v<k>/<path>), check the
               structure. Only a complete, checked version is "held"
               (manifests/vN.json).
  activate vN  write site/current.json (one rename) with the addresses of
               the structure and the player of N, copy its loaders to
               site/index.html and site/player/index.html, tell the
               players to reload (Centrifugo, channel signage:all).

  commands     reboot, restart (caddy, Centrifugo) through sudo; reload,
               identify, screenOff, screenOn passed on to the players.
               Each once; confirmed with the next report (`done`), kept
               in commands.json until the hub has it — across a reboot.

Each report also says how its players are: online (Centrifugo presence on
signage:player.<key>), what they last said (signage:status.<key>), and the
keys that said hello but are not in the version (signage:hello).

The hub does not wait for the next round: on Deliver, Activate and a
command it publishes a poke on signage:agent of the server's Centrifugo
(LIVE: over the VPN; DEV: the one Centrifugo of the CMS). The agent listens
there (unidirectional SSE, a token it signs itself) and reports at once;
the round every `poll` seconds stays as the fallback. After it carried out
something it reports at once too, so the CMS shows it within a second.

On the same connection it hears its players: one that connects or is gone
(join and leave on signage:player.<key>), what one says (signage:status.<key>)
and a key that says hello. Each of these is reported at once as well, so a
change of a player does not wait for the round. Join and leave need
`join_leave` and `force_push_join_leave` in the namespace `signage` of
Centrifugo; without them a player that comes or goes shows with the next
round, as before. A connection that ends without a close (a pulled cable,
a frozen browser) is a leave once Centrifugo misses the answer to its ping
(25 s).

Without the hub nothing changes: the web server keeps serving `site`.

Layout below `data` (default /var/lib/signage), plan §12.3:

  site/                  what the web server serves at the root of the host
    v<k>/<path>          the files, in the folder of the version that
                         brought them (manifest: `v`); a file that did not
                         change stays where it is, a folder never changes
    current.json         {"version", "structure", "player"}: what plays
    index.html, player/index.html   the loaders of the active version
  manifests/v<n>.json    the versions it holds (complete and checked)
  incoming/<sha256>      files being fetched (.part: resumable)
  commands.json          commands carried out, until the hub has them

No store, no links: a file lies once, in its folder. Versions of format 1
(every file in the folder of its version, before 2026-12-10) are not
taken: build again on the hub. Earlier layouts are left on disk.

Config: /etc/signage/agent.json (or --config):

  {"hub": "https://cms/…/signage/hub/v1/", "key": "<server key>",
   "data": "/var/lib/signage", "insecure": false,
   "centrifugo": {"api": "http://127.0.0.1:8001/api", "key": "…",
                  "client": "http://127.0.0.1:8000", "secret": "…",
                  "prefix": ""}}

  client, secret: where the agent listens for the poke of the hub, and the
  token secret of that Centrifugo (client.token.hmac_secret_key); without
  them it only polls. prefix: before every channel name after `signage:`,
  where one Centrifugo serves several servers (DEV: `<project>.<server>.`);
  written to current.json as `channels` for the players.

  python3 signage-agent.py [--config FILE] [--once]
"""

import argparse
import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

AGENT = '0.7.11'
PROTOCOL = 1
# the manifest format it takes (src/Export/Manifest.php)
FORMAT = 2
# what a version holds besides the site's files; the agent needs each
GENERATED = ('structure.json', 'index.html', 'player/index.html', 'player/player.js')
# names at the root of the site that are not the address of a page (page loaders, phase 8)
NOT_A_PAGE = re.compile(r'v\d+|player|connection|_debug|\.well-known|status(?:\.html)?|current\.json|index\.html',
                        re.IGNORECASE)
CHUNK = 1024 * 1024
# report during a transfer at most this often (seconds)
REPORT_EVERY = 10
# the agent on Centrifugo: its own subscriptions do not count as a player
AGENT_USER = 'signage-agent'
DEVICE_REPORT = '/run/fluxo-status/status.json'


def log(*parts):
    print(datetime.now().strftime('%Y-%m-%d %H:%M:%S'), *parts, flush=True)


def number_of(name):
    """The number in `v12` or `v12.json`; None for other names."""
    match = re.fullmatch(r'v(\d+)(?:\.json)?', name)
    return int(match.group(1)) if match else None


class HubError(Exception):
    pass


class IncompleteVersion(HubError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Agent:
    def __init__(self, config):
        self.hub = config['hub'].rstrip('/') + '/'
        self.key = config['key']
        self.content_only = bool(config.get('content_only'))
        self.require_approval = self.content_only or bool(config.get('require_approval')) or Path('/etc/fluxo-approval.pub').exists()
        if self.require_approval and (urllib.parse.urlsplit(self.hub).scheme != 'https' or config.get('insecure')):
            raise ValueError('Production content delivery requires verified HTTPS.')
        if self.require_approval:
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from fluxo import maintenance, security_log
            self.security_log = security_log
            self.maintenance = maintenance
        self.data = config.get('data', '/var/lib/signage')
        self.centrifugo = config.get('centrifugo') or {}
        self.content_events_key = config.get('content_events_key', '') if self.content_only else ''
        self.content_notification_due = False
        self.prefix = str(self.centrifugo.get('prefix') or '')
        # set by a poke of the hub or by a player: the next round starts at once
        self.wake = threading.Event()
        # the channels of the connection it listens on (listen())
        self.listening = []
        self.context = ssl.create_default_context()
        if config.get('ca_file'):
            self.context.load_verify_locations(cafile=config['ca_file'])
        if config.get('insecure'):
            # a DEV hub with its own certificate
            self.context.check_hostname = False
            self.context.verify_mode = ssl.CERT_NONE
        self.opener = (urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=self.context))
                       if self.content_only else None)
        self.site = os.path.join(self.data, 'site')
        self.manifests = os.path.join(self.data, 'manifests')
        self.incoming = os.path.join(self.data, 'incoming')
        for folder in (self.site, self.manifests, self.incoming):
            os.makedirs(folder, exist_ok=True)
        # a folder no manifest needs, left by a run that stopped: cleared once
        self.collected = False
        self.error = None
        self.transfer = None
        self.last_report = 0.0
        self.poll = 10
        # commands carried out: kept in a file, so a reboot does not lose the confirmation
        self.commands_file = os.path.join(self.data, 'commands.json')
        self.commands = self.load_commands()

    def load_commands(self):
        try:
            with open(self.commands_file, encoding='utf-8') as source:
                state = json.load(source)
        except (OSError, ValueError):
            state = {}
        return {'done': list(state.get('done') or []), 'executed': list(state.get('executed') or [])}

    def save_commands(self):
        self.commands['executed'] = self.commands['executed'][-200:]
        write_json(self.commands_file, self.commands)

    # ---- the hub ----------------------------------------------------

    def request(self, call, body=None, headers=None, timeout=60):
        data = body if isinstance(body, bytes) else (None if body is None else json.dumps(body).encode())
        request = urllib.request.Request(self.hub + call, data=data, method='GET' if body is None else 'POST')
        request.add_unredirected_header('X-Signage-Key', self.key)
        request.add_header('User-Agent', 'signage-agent/' + AGENT)
        if body is not None:
            request.add_header('Content-Type', 'application/octet-stream' if isinstance(body, bytes) else 'application/json')
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            if self.opener is not None:
                return self.opener.open(request, timeout=timeout)
            return urllib.request.urlopen(request, timeout=timeout, context=self.context)
        except urllib.error.HTTPError as e:
            raise HubError(f'{call}: {e.code} {e.read()[:200].decode(errors="replace")}') from None
        except (urllib.error.URLError, OSError) as e:
            raise HubError(f'{call}: {e}') from None

    def report_extra(self):
        """More for the report - for a subclass (server/dev/dev-server-daemon.py: `stopped`)."""
        return {}

    def report(self):
        """Tells the hub how things stand; returns what it is to do."""
        usage = shutil.disk_usage(self.data)
        players, unknown = ({}, []) if self.content_only else self.players()
        done = list(self.commands['done'])
        body = {
            'protocol': PROTOCOL,
            'agent': AGENT,
            'contentOnly': self.content_only,
            'active': self.active(),
            'versions': self.held(),
            'transfer': self.transfer,
            'error': self.error,
            'disk': {'free': usage.free, 'total': usage.total, 'used': usage.used},
            'players': players,
            'unknown': unknown,
            'done': done,
            'time': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            **self.report_extra(),
        }
        if self.content_only:
            from fluxo import __version__, approval, usb_controls
            body['usbInputs'] = usb_controls.request()
            body['softwareVersion'] = __version__
            body['projectFingerprint'] = approval.project_fingerprint()
            batch = self.security_log.pending()
            if batch:
                body['denials'] = {key: batch[key] for key in ('id', 'rows')}
            local = self.local_status()
            if local and isinstance(local.get('vpn_address'), str):
                body['vpnAddress'] = local['vpn_address']
                if local.get('wireguard') in ('connected', 'disconnected', 'inactive'):
                    body['wireguard'] = local['wireguard']
            if local and local.get('integrity') in ('unchanged', 'changed', 'unverified'):
                body['integrity'] = local['integrity']
            if local and isinstance(local.get('overview'), dict):
                body['overview'] = local['overview']
            if local and type(local.get('temperatureC')) is int:
                body['temperatureC'] = local['temperatureC']
            body['screenshotRoutes'] = None
            body['managedPlayers'] = {}
            control = self.maintenance.control()
            if control and local and local.get('lan_mode') == 'isoliert' and body['projectFingerprint'] != 'missing':
                body['remoteControl'] = {'id': control['id'], 'key': control['key'], 'canRevoke': True}
                settings = self.maintenance.config_orders.exchange()
                if isinstance(settings, dict):
                    body['remoteControl']['settings'] = settings
            window = self.maintenance.grant()
            if window:
                body['maintenanceGrant'] = window
            if local is not None and local['lan_mode'] == 'isoliert':
                # Both reports use the same verified version and key lookup.
                active_keys = {hashlib.sha256(key.encode()).hexdigest(): key for key in self.player_keys()}
                from fluxo import enrollment
                if local.get("factory_assigned") is True:
                    body["factoryAssigned"] = True
                else:
                    body["pairRequests"] = enrollment.pending()
                    body["pairReady"] = enrollment.ready()
                body['playerHints'] = self.player_hints(local)
                body['screenshotRoutes'] = self.screenshot_routes(local, active_keys)
                body['managedPlayers'], body['players'] = self.managed_players(local, active_keys)
        # short: without the hub the round ends quickly, the players play on
        with self.request('status', body, timeout=20) as response:
            answer = json.load(response)
        if self.content_only:
            self.security_log.confirm(batch, answer.get('denialsAck'))
            start = answer.get("startPlayer")
            if isinstance(start,dict) and isinstance(start.get("device"),str) and start.get("id") and (body.get("pairReady") or {}).get(start["device"]) == start["id"]:
                from fluxo import enrollment
                try:
                    enrollment.call(dict(screen="start",device=start["device"],id=start["id"]))
                except (OSError, ValueError):
                    log("PLAYER pairing display unavailable")
            order = answer.get("confirmPlayer")
            if isinstance(order, dict) and isinstance(order.get("device"), str) and order.get("id") and (body.get("pairRequests") or {}).get(order.get("device")) == order["id"]:
                from fluxo import enrollment
                try:
                    enrollment.call({k: order[k] for k in ("device", "id", "proof")})
                except (KeyError, OSError, ValueError):
                    log("PLAYER confirmation unavailable")
        if done:
            # the hub has them now
            self.commands['done'] = [d for d in self.commands['done'] if d not in done]
            self.save_commands()
        self.last_report = time.monotonic()
        self.poll = max(2, int(answer.get('poll') or 10))
        return answer

    # ---- the players (Centrifugo) -----------------------------------

    def centrifugo_api(self, method, params):
        api = self.centrifugo.get('api')
        if not api:
            return None
        request = urllib.request.Request(api.rstrip('/') + '/' + method, data=json.dumps(params).encode(), method='POST')
        request.add_header('Content-Type', 'application/json')
        request.add_header('X-API-Key', self.centrifugo.get('key', ''))
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return json.load(response).get('result')
        except (urllib.error.URLError, OSError, ValueError) as e:
            log(f'centrifugo {method}:', e)
            return None

    def player_keys(self):
        """The keys of the PLAYERS of the active version (structure.json); none before the first."""
        try:
            structure = self.current().get('structure') or ''
            safe_address(structure)
            with open(at(self.site, structure), encoding='utf-8') as source:
                return set((json.load(source).get('players') or {}).keys())
        except (OSError, ValueError, HubError):
            return set()

    @staticmethod
    def local_status():
        try:
            with open(DEVICE_REPORT, 'rb') as source:
                report = json.loads(source.read(384 * 1024 + 1))
            if (not isinstance(report, dict) or report.get('lan_mode') not in ('isoliert', 'kundennetz')
                    or not 0 <= time.time() - report['updated_at'] <= 95):
                return None
            if (not isinstance(report.get('device_id'), str) or not re.fullmatch(r'[0-9]{4}', report['device_id'])
                    or not isinstance(report.get('player_admin'), list)):
                return None
            return report
        except (OSError, ValueError, KeyError, TypeError):
            return None

    @staticmethod
    def player_hints(report):
        """DHCP names are untrusted hints, never identities or control routes."""
        devices = report.get('lan_devices')
        if report.get('lan_mode') != 'isoliert' or not isinstance(devices, list):
            return []
        known = {p.get('address') for p in report['player_admin'] if isinstance(p, dict)
                 and isinstance(p.get('address'), str)}
        hints = set()
        for device in devices[:256]:
            if not isinstance(device, dict) or device.get('dhcp') is not True:
                continue
            address, label = device.get('address'), device.get('label')
            if not isinstance(address, str) or address in known or not isinstance(label, str):
                continue
            if re.fullmatch(r'fluxo-[0-9]{4}', label) and label[6:] != report['device_id']:
                hints.add(label)
        return sorted(hints)[:32]

    @staticmethod
    def managed_players(report, active_keys):
        managed, playback, ambiguous = {}, {}, set()
        timestamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        for player in report['player_admin'][:32]:
            if not isinstance(player, dict):
                continue
            key, number, name = (player.get(field) for field in ('managed_key', 'id', 'label'))
            automatic = isinstance(key, str) and re.fullmatch(r'fx-[0-9a-f]{28}', key)
            if not automatic:
                digest = player.get('screenshot_key_hash')
                key = active_keys.get(digest) if isinstance(digest, str) else None
            if key is None:
                continue
            if key in playback:
                ambiguous.add(key)
                continue
            if automatic:
                managed[key] = {'id': number, 'name': name}
            playback[key] = {'online': True, 'url': player.get('cms_page'),
                             'version': player.get('cms_version'), 'time': timestamp}
            for field in ('display', 'rotation', 'page_scrolling', 'playback_controls', 'label', 'playback_area', 'display_modes',
                          'preferred_display_mode', 'display_rotation', 'hardware', 'pointer_visible', 'usbInputs', 'projectFingerprint', 'temperatureC', 'disk', 'integrity', 'overview',
                          'softwareVersion', 'softwarePackage'):
                if field in player:
                    playback[key][field] = player[field]
        return ({key: value for key, value in managed.items() if key not in ambiguous},
                {key: value for key, value in playback.items() if key not in ambiguous})

    @staticmethod
    def screenshot_routes(report, active_keys):
        """Publish maintenance paths of uniquely verified Android PLAYERS in the active CMS version."""
        routes, ambiguous = {}, set()
        for player in report['player_admin'][:32]:
            if not isinstance(player, dict):
                continue
            digest = player.get('screenshot_key_hash')
            number = player.get('id')
            if not isinstance(digest, str) or digest not in active_keys:
                continue
            if (digest in routes or not isinstance(number, str) or
                    not re.fullmatch(r'[0-9]{4}', number) or player.get('settings_id') != number):
                ambiguous.add(digest)
            else:
                routes[digest] = number
        return {'server': report['device_id'], 'players': {key: value for key, value in routes.items() if key not in ambiguous}}

    def players(self):
        """
        The players of the active version as Centrifugo sees them: online
        (subscribed to signage:player.<key>) and what each last said
        (signage:status.<key>, history of 1). Plus the keys that said hello
        but are not in the version: players still to be set up in the CMS.
        """
        out = {}
        keys = self.player_keys()
        for key in sorted(keys):
            presence = self.centrifugo_api('presence', {'channel': self.channel(f'player.{key}')})
            if presence is None:
                continue
            # the agent listens on this channel too (listen()): it is no player
            clients = (presence.get('presence') or {}).values()
            info = {'online': any(str(client.get('user') or '') != AGENT_USER for client in clients)}
            history = self.centrifugo_api('history', {'channel': self.channel(f'status.{key}'), 'limit': 1, 'reverse': True})
            publications = (history or {}).get('publications') or []
            if publications:
                data = publications[0].get('data') or {}
                info.update({name: data.get(name) for name in ('url', 'error', 'time', 'screen')})
            out[key] = info
        hello = self.centrifugo_api('history', {'channel': self.channel('hello'), 'limit': 50, 'reverse': True}) or {}
        unknown = []
        for publication in hello.get('publications') or []:
            key = str((publication.get('data') or {}).get('key') or '')
            if key and key not in keys and key not in unknown:
                unknown.append(key)
        return out, unknown

    # ---- commands ---------------------------------------------------

    def carry_out(self, commands):
        for command in commands or []:
            if not isinstance(command, dict):
                continue
            number = command.get('id')
            if type(number) is not int or number <= 0 or number in self.commands['executed']:
                continue
            name = str(command.get('command') or '')
            player = command.get('player')
            created = command.get('created')
            # Keep in step with the CMS command lifetime. Validate again at the point of use.
            now = time.time()
            if self.content_only:
                problem = 'Available through the maintenance tools only.'
            elif type(created) is not int or not now - 300 < created <= now + 30:
                problem = 'Command expired or has an invalid timestamp.'
            elif player is not None and (not isinstance(player, str) or re.fullmatch(r'[A-Za-z0-9_-]{1,64}', player) is None):
                problem = 'Invalid PLAYER target.'
            else:
                problem = None
            self.commands['executed'].append(number)
            result = {'id': number, 'ok': False, 'message': problem or 'Execution interrupted. Outcome unknown.'}
            self.commands['done'].append(result)
            # A crash after a side effect must not let a retry execute it a second time.
            self.save_commands()
            if problem is not None:
                log(f'command {number} rejected: {problem}')
                continue
            ok, message = self.execute(name, player, command)
            result.update(ok=ok, message=message)
            self.save_commands()
            log(f'command {number}: {"ok" if ok else "failed"} {message}')
            if ok and name == 'reboot':
                # tell the hub before the lights go out; the file keeps it if this fails
                try:
                    self.report()
                except HubError as e:
                    log('report before reboot:', e)
                self.system('reboot')

    def execute(self, name, player, command=None):
        # command: all the hub sent (id, created …) - for a subclass, server/dev/dev-server-daemon.py
        if self.content_only:
            return (False, 'Available through the maintenance tools only.')
        if name in ('reload', 'identify', 'screenOff', 'screenOn'):
            channel = self.channel(f'player.{player}' if player else 'all')
            result = self.centrifugo_api('publish', {'channel': channel, 'data': {'type': name}})
            return (result is not None, 'sent to ' + ('the PLAYER' if player else 'all PLAYERS'))
        if name == 'reboot':
            return self.allowed('reboot')
        if name == 'restart':
            return self.system('restart', 'caddy', 'signage-centrifugo')
        return (False, f'unknown command {name}')

    @staticmethod
    def allowed(action):
        """May the agent run systemctl through sudo (install.sh: /etc/sudoers.d/signage-agent)?"""
        try:
            result = subprocess.run(['sudo', '-n', '-l', '/usr/bin/systemctl', action], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as e:
            return (False, f'not allowed: {e}')
        return (result.returncode == 0, 'rebooting' if result.returncode == 0 else 'not allowed: ' + (result.stderr.strip() or 'sudo -l failed'))

    @staticmethod
    def system(*arguments):
        try:
            result = subprocess.run(['sudo', '-n', '/usr/bin/systemctl', *arguments], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            return (False, str(e))
        return (result.returncode == 0, 'done' if result.returncode == 0 else (result.stderr.strip() or f'exit {result.returncode}'))

    # ---- what it holds ----------------------------------------------

    def held(self):
        return sorted(n for n in (number_of(name) for name in os.listdir(self.manifests)) if n is not None)

    def manifest(self, number):
        """manifests/v<n>.json of a version it holds; None for others."""
        try:
            with open(os.path.join(self.manifests, f'v{number}.json'), encoding='utf-8') as source:
                return json.load(source)
        except (OSError, ValueError):
            return None

    def current(self):
        """site/current.json: what plays; {} before the first version."""
        try:
            with open(os.path.join(self.site, 'current.json'), encoding='utf-8') as source:
                current = json.load(source)
        except (OSError, ValueError):
            return {}
        return current if isinstance(current, dict) else {}

    def active(self):
        version = self.current().get('version')
        return int(version) if isinstance(version, int) or str(version or '').isdigit() else None

    # ---- deliver ----------------------------------------------------

    def stage(self, deliver):
        self.prune_incoming(older_than=time.time() - 7 * 86400)
        number = int(deliver['version'])
        with self.request(f'manifest/{number}') as response:
            manifest = json.load(response)
        if not isinstance(manifest, dict) or manifest.get('format') != FORMAT or manifest.get('version') != number:
            raise HubError(f'manifest v{number}: unexpected version or format')
        expected = deliver.get('contentHash')
        if expected and manifest.get('contentHash') != expected:
            raise HubError(f'manifest v{number}: differs from the CMS delivery instruction')
        files = manifest.get('files')
        if not isinstance(files, dict) or not all(name in files for name in GENERATED):
            raise HubError(f'manifest v{number}: missing file list or PLAYER files')
        if (self.content_only or expected) and manifest.get('contentHash') != content_hash(files):
            raise HubError(f'manifest v{number}: file list checksum differs')
        # A newer manifest can reuse a held file, but cannot change its contents.
        held_files = {}
        for held in self.held():
            old_files = (self.manifest(held) or {}).get('files') or {}
            held_files.update((address_of(old_files, path), record['sha256']) for path, record in old_files.items())
        wanted = {}
        sizes = {}
        for path, file in files.items():
            if not isinstance(file, dict):
                raise HubError(f'manifest v{number}: invalid record for {path}')
            folder, size, sha = (file.get(name) for name in ('v', 'size', 'sha256'))
            if (type(folder) is not int or not 1 <= folder <= number or type(size) is not int
                    or size < 0 or not isinstance(sha, str) or not re.fullmatch(r'[a-f0-9]{64}', sha)
                    or sizes.get(sha, size) != size):
                raise HubError(f'manifest v{number}: invalid record for {path}')
            address = address_of(files, path)
            if held_files.get(address, sha) != sha:
                raise HubError(f'manifest v{number}: changed an immutable held file at {address}')
            target = at(self.site, address)
            sizes[sha] = size
            if os.path.isfile(target) and os.path.getsize(target) == size:
                with open(target, 'rb') as current:
                    if hashlib.file_digest(current, 'sha256').hexdigest() == sha:
                        continue
            wanted.setdefault(sha, []).append(target)
        if self.content_only and wanted:
            required = sum(sizes[sha] * len(targets) for sha, targets in wanted.items())
            if shutil.disk_usage(self.data).free - required < 128 * CHUNK:
                raise HubError(f'v{number}: not enough disk space to stage content and keep the system reserve')
        self.transfer = {
            'version': number,
            'files': len(wanted),
            'filesDone': 0,
            'bytes': sum(sizes[sha] for sha in wanted),
            'bytesDone': 0,
        }
        self.collected = False
        log(f'v{number}: {len(wanted)} of {len(files)} files to fetch, {self.transfer["bytes"]} bytes')
        for sha, targets in wanted.items():
            fetched = self.fetch(sha, sizes[sha])
            for index, target in enumerate(targets):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                temporary = target + '.new'
                if index == len(targets) - 1:
                    replace(fetched, temporary)
                else:
                    shutil.copyfile(fetched, temporary)
                replace(temporary, target)
            self.transfer['filesDone'] += 1
            self.maybe_report()
        check_version(self.site, manifest)
        write_json(os.path.join(self.manifests, f'v{number}.json'), manifest)
        self.transfer = None
        log(f'v{number}: held')

    def fetch(self, sha, size):
        """One file into incoming/, resumed from a .part, checked against its sha256."""
        target = os.path.join(self.incoming, sha)
        part = target + '.part'
        have = os.path.getsize(part) if os.path.isfile(part) else 0
        if have > size:
            os.remove(part)
            have = 0
        digest = hashlib.sha256()
        if have:
            with open(part, 'rb') as done:
                for block in iter(lambda: done.read(CHUNK), b''):
                    digest.update(block)
        remaining = size - have
        if have < size:
            headers = {'Range': f'bytes={have}-'} if have else {}
            with self.request(f'file/{sha}', headers=headers, timeout=120) as response:
                if have and response.status != 206:
                    # the hub sent the whole file: start over
                    have = 0
                    remaining = size
                    digest = hashlib.sha256()
                self.transfer['bytesDone'] += have
                with open(part, 'ab' if have else 'wb') as out:
                    while remaining:
                        block = response.read(min(CHUNK, remaining))
                        if not block:
                            break
                        out.write(block)
                        digest.update(block)
                        remaining -= len(block)
                        self.transfer['bytesDone'] += len(block)
                        self.maybe_report()
                if remaining == 0 and response.read(1):
                    os.remove(part)
                    raise HubError(f'file {sha[:12]}…: download exceeds its manifest size')
        else:
            self.transfer['bytesDone'] += have
        if not os.path.isfile(part) and size == 0:
            open(part, 'xb').close()
        if os.path.getsize(part) != size or digest.hexdigest() != sha:
            os.remove(part)
            raise HubError(f'file {sha[:12]}…: checksum differs, fetched again next round')
        replace(part, target)
        return target

    def maybe_report(self):
        if time.monotonic() - self.last_report >= REPORT_EVERY:
            try:
                self.report()
            except HubError as e:
                log('report during transfer:', e)

    # ---- activate ---------------------------------------------------

    def activate(self, number):
        manifest = self.manifest(number)
        if manifest is None:
            raise HubError(f'activate v{number}: not held')
        check_version(self.site, manifest, verify_hashes=True)
        files = manifest.get('files') or {}
        # the loaders first: they read current.json, the same in every version so far
        loaders = []
        for name in ('index.html', 'player/index.html'):
            target = os.path.join(self.site, *name.split('/'))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(at(self.site, address_of(files, name)), target + '.new')
            replace(target + '.new', target)
            loaders.append(target)
        loaders.extend(self.page_loaders(files))
        if self.content_only:
            # A durable pointer must only refer to durable assets and loader paths.
            sync_published(self.site, [at(self.site, address_of(files, name)) for name in files] + loaders)
        current = {
            'version': number,
            'structure': address_of(files, 'structure.json'),
            'player': address_of(files, 'player/player.js'),
        }
        if self.content_only:
            current['pollOnly'] = True
            if self.content_events_key:
                current['contentEvents'] = True
        if self.prefix:
            current['channels'] = self.prefix
        write_json(os.path.join(self.site, 'current.json'), current)
        log(f'v{number}: active')
        if self.content_events_key:
            self.content_notification_due = True
            self.notify_content()
        else:
            self.publish({'type': 'reload', 'version': number})

    def page_loaders(self, files):
        """
        A version with the client of the website (structure.json `client`,
        plan signage-phase8.md) shows its pages at their own addresses: a
        copy of the loader lies at each (`site/insel_02/jakob/index.html`),
        so a full load of any of them starts the player - on every web
        server, without a rule. `addresses.json` (next to site/) holds what
        was put there; what the new version no longer has goes away.
        """
        listed = os.path.join(self.data, 'addresses.json')
        site = os.path.realpath(self.site)

        def page_folder(parts):
            if not parts or NOT_A_PAGE.fullmatch(parts[0]) or any(
                    part in ('', '.', '..') or any(char in '/\\:\x00' or ord(char) < 32 for char in part)
                    for part in parts):
                return None
            folder = os.path.join(site, *parts)
            return folder if os.path.realpath(folder) == folder else None

        try:
            with open(listed, encoding='utf-8') as source:
                saved = json.load(source)
        except (OSError, ValueError):
            saved = []
        before = set()
        if isinstance(saved, list):
            for path in saved:
                if isinstance(path, str) and (folder := page_folder(path.split('/'))):
                    before.add(folder)
        wanted = set()
        try:
            with open(at(self.site, address_of(files, 'structure.json')), encoding='utf-8') as source:
                structure = json.load(source)
        except (OSError, ValueError):
            structure = {}
        if structure.get('client'):
            for url in structure.get('urls') or {}:
                if not url.startswith('/') or url.startswith('//'):
                    continue
                path = url.split('?', 1)[0].split('#', 1)[0].strip('/')
                if path and (folder := page_folder([urllib.parse.unquote(part) for part in path.split('/')])):
                    wanted.add(folder)
        loader = os.path.join(self.site, 'index.html')
        for folder in sorted(wanted):
            target = os.path.join(folder, 'index.html')
            os.makedirs(folder, exist_ok=True)
            with contextlib.suppress(FileNotFoundError):
                os.unlink(target + '.new')
            shutil.copyfile(loader, target + '.new')
            replace(target + '.new', target)
        for folder in sorted(before - wanted, key=len, reverse=True):
            try:
                os.remove(os.path.join(folder, 'index.html'))
            except OSError:
                pass
            # the folders it leaves empty, up to the site
            while folder != site:
                try:
                    os.rmdir(folder)
                except OSError:
                    break
                folder = os.path.dirname(folder)
        write_json(listed, sorted(os.path.relpath(folder, site) for folder in wanted))
        if wanted or before:
            log(f'page loaders: {len(wanted)}' + (f', {len(before - wanted)} removed' if before - wanted else ''))
        return [os.path.join(folder, 'index.html') for folder in wanted]

    def channel(self, name):
        """signage:<prefix><name>: the prefix where one Centrifugo serves several SERVERS."""
        return f'signage:{self.prefix}{name}'

    def publish(self, data, channel=None):
        channel = channel or self.channel('all')
        api = self.centrifugo.get('api')
        if not api:
            return
        request = urllib.request.Request(api.rstrip('/') + '/publish', data=json.dumps({'channel': channel, 'data': data}).encode(), method='POST')
        request.add_header('Content-Type', 'application/json')
        request.add_header('X-API-Key', self.centrifugo.get('key', ''))
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                response.read()
        except (urllib.error.URLError, OSError) as e:
            log('publish:', e)

    def notify_content(self):
        if not self.content_notification_due:
            return
        request = urllib.request.Request(
            'http://127.0.0.1:8101/api/publish',
            data=b'{"channel":"state:content","data":{"type":"reload"}}',
            headers={'Content-Type': 'application/json', 'X-API-Key': self.content_events_key},
            method='POST',
        )
        opener = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=2) as response:
                if 'result' not in json.load(response):
                    raise ValueError('local relay did not accept the notification')
            self.content_notification_due = False
        except (OSError, ValueError) as error:
            log('content notification:', error)

    # ---- keep what is needed ----------------------------------------

    def prune_incoming(self, *, older_than=None):
        with os.scandir(self.incoming) as entries:
            for entry in entries:
                if (re.fullmatch(r"[a-f0-9]{64}(?:\.part)?", entry.name)
                        and entry.is_file(follow_symlinks=False)
                        and (older_than is None or entry.stat(follow_symlinks=False).st_mtime < older_than)):
                    os.unlink(entry.path)

    def tidy(self, answer):
        """Keep the active and pending versions and the files they reference."""
        held = self.held()
        active = self.active()
        keep = {active}
        deliver = answer.get('deliver')
        if deliver:
            target = int(deliver['version'])
            if target not in held:
                # The download can resume on the next round.
                return False
            keep.add(target)
        if answer.get('activate'):
            keep.add(int(answer['activate']))
        if not self.content_only and active is not None:
            known = answer.get('versions')
            known = None if not isinstance(known, list) else {int(n) for n in known}
            older = [n for n in held if n < active and (known is None or n in known)]
            if older:
                keep.add(max(older))
        obsolete = sorted(set(held) - keep)
        if obsolete or not self.collected:
            if self.content_only and active is not None:
                manifest = self.manifest(active)
                if manifest is None:
                    raise IncompleteVersion(f'cleanup: active manifest v{active} is missing')
                check_version(self.site, manifest)
            used = set()
            for number in set(held) & keep:
                files = (self.manifest(number) or {}).get('files') or {}
                used.update(address_of(files, path)[1:] for path in files)
            self.collected = False
            for number in obsolete:
                os.remove(os.path.join(self.manifests, f'v{number}.json'))
                log(f'v{number}: removed')
            self.collect_garbage(used)
            self.collected = True
        self.prune_incoming()
        return bool(obsolete)

    def collect_garbage(self, used):
        """Every file below site/v<k>/ that no manifest it holds names goes, then empty folders."""
        count = 0
        for name in os.listdir(self.site):
            folder = os.path.join(self.site, name)
            if not re.fullmatch(r'v[1-9][0-9]*', name) or os.path.islink(folder) or not os.path.isdir(folder):
                continue
            for here, _, names in os.walk(folder, topdown=False):
                for file in names:
                    path = os.path.join(here, file)
                    if os.path.relpath(path, self.site).replace(os.sep, '/') not in used:
                        os.remove(path)
                        count += 1
                if not os.listdir(here):
                    os.rmdir(here)
        if count:
            log(f'{count} files no version needs removed')

    # ---- the loop ---------------------------------------------------

    def approved_publication(self, answer):
        envelope = answer.get("publicationApproval")
        if not envelope:
            return False
        from fluxo import approval
        state = Path(self.data)/"publication-receipt.json"
        if state.exists():
            receipt = json.loads(state.read_bytes())
            if receipt.get("envelope") == envelope:
                return False
        else:
            receipt = {}
        try:
            row = approval.signed(envelope)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            raise HubError("Invalid publication approval") from error
        now = time.time()
        number = row.get("version")
        issued = row.get("issued")
        expires = row.get("expires")
        digest = row.get("contentHash")
        if (row.get("purpose") != "signage.publication" or row.get("action") not in ("publish","deliver")
                or type(row.get("actor")) is not int or row["actor"]<1
                or row.get("target") != hashlib.sha256(self.key.encode()).hexdigest()
                or type(number) is not int or number < 1 or type(issued) is not int or type(expires) is not int
                or not issued <= now+5 or not now < expires <= issued+120 or issued <= receipt.get("issued",0)
                or not isinstance(digest,str) or not re.fullmatch("[a-f0-9]{64}",digest)):
            raise HubError("Publication approval expired or for another SERVER")
        if number not in self.held():
            self.stage({"version":number,"contentHash":digest})
        held = self.manifest(number) or {}
        if held.get("version")!=number or content_hash(held.get("files") or {})!=digest:
            raise HubError("Approved file list differs from held version")
        if row["action"]=="publish" and number!=self.active():
            self.activate(number)
        write_json(str(state),{"issued":issued,"envelope":envelope})
        self.tidy({"deliver":{"version":number}})
        return True

    def round(self):
        answer = self.report()
        if self.content_only:
            maintenance = self.maintenance
            maintenance.clean(self.data)
            command = maintenance.verified(answer.get('maintenance'), (answer.get('server') or {}).get('id'), maintenance.grant())
            if command is not None:
                outcome = maintenance.result(self.data, command)
                try:
                    with self.request(f"maintenance/{outcome['id']}", base64.b64decode(outcome['image']),
                                      {'X-Fluxo-Result': 'applied' if outcome['ok'] else 'failed'}, timeout=12):
                        maintenance.clear_result(self.data)
                except HubError as error:
                    log('maintenance result:', error)
                if outcome['ok'] and command['parameters'].get('role') == 'SERVER':
                    self.report()
        # commands first: a fetch can take long
        done = len(self.commands['done'])
        self.carry_out(answer.get('commands'))
        changed = len(self.commands['done']) != done
        if self.require_approval or answer.get('publicationApproval'):
            if self.approved_publication(answer):
                self.report()
            self.error = None
            return
        deliver = answer.get('deliver')
        if deliver and int(deliver['version']) not in self.held():
            self.stage(deliver)
            answer = self.report()
        wanted = answer.get('activate')
        if wanted and int(wanted) != self.active():
            try:
                self.activate(int(wanted))
            except IncompleteVersion:
                # The hub also serves assets of the version requested for activation.
                self.stage({'version': int(wanted)})
                self.activate(int(wanted))
            changed = True
        removed = self.tidy(answer)
        self.error = None
        if changed or removed:
            # the CMS shows it now, not a round later
            self.report()

    # ---- the poke of the hub ----------------------------------------

    def channels(self):
        """
        What it listens on: the poke of the hub, the keys that say hello, and
        per player of the active version its channel (join, leave) and what
        it says.
        """
        names = ['agent', 'hello']
        for key in sorted(self.player_keys()):
            names += [f'player.{key}', f'status.{key}']
        return [self.channel(name) for name in names]

    def token(self, channels, seconds=43200):
        """A connection token (HS256) for the Centrifugo it listens on, subscribed to `channels`."""
        def part(data):
            return base64.urlsafe_b64encode(json.dumps(data, separators=(',', ':')).encode()).rstrip(b'=').decode()
        head = part({'alg': 'HS256', 'typ': 'JWT'}) + '.' + part({
            'sub': AGENT_USER,
            'exp': int(time.time()) + seconds,
            'channels': channels,
        })
        signature = hmac.new(str(self.centrifugo['secret']).encode(), head.encode(), hashlib.sha256).digest()
        return head + '.' + base64.urlsafe_b64encode(signature).rstrip(b'=').decode()

    def heard(self, message):
        """
        Does this message of Centrifugo call for a report? The poke of the
        hub, a hello, what a player says, and a player that came or is gone.
        Not what the agent itself sends its players (reload, identify …) and
        not its own join.
        """
        push = message.get('push') or message
        name = str(push.get('channel') or '')
        if not name.startswith(self.channel('')):
            return False
        name = name[len(self.channel('')):]
        if name.startswith('player.'):
            change = push.get('join') or push.get('leave')
            return bool(change) and str((change.get('info') or {}).get('user') or '') != AGENT_USER
        return bool(push.get('pub'))

    def listen(self):
        """
        Holds a unidirectional SSE connection to Centrifugo; what it hears
        there (heard()) wakes the loop. Reconnects with a growing pause; a
        token runs 12 h, then Centrifugo closes and a new one is signed.
        Another version may have other players: then it connects again, for
        their channels.
        """
        base = str(self.centrifugo.get('client') or '').rstrip('/')
        wait = 2
        while True:
            again = False
            try:
                self.listening = self.channels()
                url = base + '/connection/uni_sse?cf_connect=' + urllib.parse.quote(json.dumps({'token': self.token(self.listening), 'name': 'signage-agent'}))
                # pings come every 25 s: a minute without a line is a dead connection
                with urllib.request.urlopen(url, timeout=60) as stream:
                    for raw in stream:
                        # every line, a ping too: at the latest 25 s after another version plays
                        if self.channels() != self.listening:
                            again = True
                            break
                        line = raw.decode('utf-8', 'replace').strip()
                        if not line.startswith('data:'):
                            continue
                        try:
                            message = json.loads(line[5:].strip() or '{}')
                        except ValueError:
                            continue
                        if 'connect' in message:
                            log(f'push: listening on {self.channel("agent")} and {len(self.listening) - 1} more')
                            wait = 2
                            # what happened while it was not listening
                            self.wake.set()
                        elif self.heard(message):
                            self.wake.set()
            except (urllib.error.URLError, OSError, ValueError) as e:
                log(f'push: {e}; again in {wait} s (polling meanwhile)')
            if again:
                wait = 2
                continue
            time.sleep(wait)
            wait = min(60, wait * 2)

    def keep_channels(self):
        """current.json names the prefix of the channels for the PLAYERS: brought up to date on start."""
        current = self.current()
        if current and self.content_events_key and current.get('contentEvents') is not True:
            current['contentEvents'] = True
            write_json(os.path.join(self.site, 'current.json'), current)
        if current and current.get('channels', '') != self.prefix:
            current.pop('channels', None)
            if self.prefix:
                current['channels'] = self.prefix
            write_json(os.path.join(self.site, 'current.json'), current)
            self.publish({'type': 'reload'})

    def run(self, once=False):
        log(f'signage-agent {AGENT}, hub {self.hub}, data {self.data}')
        self.keep_channels()
        self.content_notification_due = bool(self.content_events_key and self.active())
        if not once and self.centrifugo.get('client') and self.centrifugo.get('secret'):
            threading.Thread(target=self.listen, name='push', daemon=True).start()
        while True:
            try:
                self.notify_content()
                self.round()
            except HubError as e:
                self.error = str(e)
                log('hub:', e)
            except Exception as e:  # keep running: the players play on
                self.error = f'{type(e).__name__}: {e}'
                log('error:', self.error)
                traceback.print_exc()
            if once:
                return 0 if self.error is None else 1
            # the next round: after `poll` seconds, or at once on a poke
            self.wake.wait(self.poll)
            self.wake.clear()


def remove_folder(folder):
    """A link or junction only as itself, a real folder with its content."""
    if os.path.islink(folder) or (hasattr(os.path, 'isjunction') and os.path.isjunction(folder)):
        os.rmdir(folder) if os.path.isdir(folder) else os.remove(folder)
    else:
        shutil.rmtree(folder)


def replace(source, target):
    """os.replace; on Windows (DEV) the web SERVER may hold the target a moment."""
    for attempt in range(20):
        try:
            return os.replace(source, target)
        except PermissionError:
            if os.name != 'nt' or attempt == 19:
                raise
            time.sleep(0.1)


def sync_folder(folder):
    if os.name != 'nt':
        descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def sync_published(site, files):
    root = os.path.realpath(site)
    folders = {root}
    for path in files:
        path = os.path.realpath(path)
        folder = os.path.dirname(path)
        if os.path.commonpath((root, folder)) != root:
            raise IncompleteVersion("Active content must stay inside the local site directory.")
        with open(path, 'rb') as asset:
            os.fsync(asset.fileno())
        while folder not in folders:
            folders.add(folder)
            folder = os.path.dirname(folder)
    for folder in sorted(folders, key=len, reverse=True):
        sync_folder(folder)


def write_json(target, data):
    with open(target + '.new', 'w', encoding='utf-8') as out:
        json.dump(data, out)
        out.flush()
        os.fsync(out.fileno())
    replace(target + '.new', target)
    sync_folder(os.path.dirname(os.path.abspath(target)))


def safe_path(path):
    parts = path.split('/')
    if path.startswith('/') or any(part in ('', '.', '..') for part in parts) or '\\' in path:
        raise HubError(f'manifest: bad path {path!r}')


def content_hash(files):
    """Match the CMS Manifest::contentHash encoding, sorting only file paths."""
    ordered = dict(sorted(files.items()))
    encoded = json.dumps(ordered, ensure_ascii=False, separators=(',', ':'))
    escaped = re.sub(r'[^\x00-\x7f]', lambda match: json.dumps(match[0])[1:-1], encoded)
    return hashlib.sha256(escaped.encode('ascii')).hexdigest()


def safe_address(address):
    """/v<k>/<path>: a file in a version folder, nothing else."""
    head, _, rest = address.partition('/v')
    folder, _, path = rest.partition('/')
    if head or not folder.isdigit():
        raise HubError(f'manifest: bad address {address!r}')
    safe_path(path)


def address_of(files, path):
    """Where a version plays a file: /v<k>/<path>."""
    safe_path(path)
    v = files[path].get('v')
    if not isinstance(v, int) or v < 1:
        raise HubError(f'manifest: {path} has no folder')
    return f'/v{v}/{path}'


def at(site, address):
    return os.path.join(site, *address.lstrip('/').split('/'))


def check_version(site, manifest, *, verify_hashes=False):
    """Require every declared asset and page layer before changing playback."""
    files = manifest.get('files') or {}
    for name in GENERATED:
        if name not in files:
            raise HubError(f'version check: {name} missing')
    addresses = set()
    for name in files:
        address = address_of(files, name)
        target = at(site, address)
        if not os.path.isfile(target) or os.path.getsize(target) != files[name]['size']:
            raise IncompleteVersion(f'version check: {name} missing or incomplete')
        if verify_hashes:
            with open(target, 'rb') as asset:
                if hashlib.file_digest(asset, 'sha256').hexdigest() != files[name]['sha256']:
                    raise IncompleteVersion(f'version check: {name} checksum differs')
        addresses.add(address)
    with open(at(site, address_of(files, 'structure.json')), encoding='utf-8') as source:
        structure = json.load(source)
    for node, page in (structure.get('pages') or {}).items():
        layer = str(page.get('layer') or '')
        safe_address(layer)
        if layer not in addresses:
            raise HubError(f'version check: page {node} has no layer')
    urls = structure.get('urls') or {}
    for key, player in (structure.get('players') or {}).items():
        address = player.get('url')
        if address is not None and (not isinstance(address, str) or address not in urls):
            raise HubError(f'version check: PLAYER {player.get("name", key)} has no page')


def main():
    parser = argparse.ArgumentParser(description='fluxo Signage agent')
    parser.add_argument('--config', default='/etc/signage/agent.json')
    parser.add_argument('--fallback-config', help='config created through SERVER Config')
    parser.add_argument('--once', action='store_true', help='one round, then exit (exit code 1 on error)')
    args = parser.parse_args()
    try:
        source = open(args.config, encoding='utf-8')
    except FileNotFoundError:
        if args.fallback_config is None:
            raise
        source = open(args.fallback_config, encoding='utf-8')
    with source:
        config = json.load(source)
    if credentials := os.environ.get('CREDENTIALS_DIRECTORY'):
        filename = os.path.join(credentials, 'content-events-key')
        if os.path.isfile(filename):
            with open(filename, encoding='utf-8') as key:
                config['content_events_key'] = key.read().strip()
    return Agent(config).run(once=args.once)


if __name__ == '__main__':
    sys.exit(main())
