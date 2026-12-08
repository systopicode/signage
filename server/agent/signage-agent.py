#!/usr/bin/env python3
"""
signage-agent — the part of a Fluxo Signage server that talks to the hub
(systopic/signage, plan §5, hub protocol v1: src/Hub/Endpoint.php).

Every few seconds it reports to the hub and gets back what it is to do:

  deliver vN   fetch version N: the manifest, then every file it does not
               hold yet (by sha256, resumable), check each file, build
               versions/N from hard links into the store, check the
               structure. Only a complete, checked version is "held".
  activate vN  switch `current` to versions/N in one step (a symlink
               replaced by rename) and tell the players to reload
               (Centrifugo, channel signage:all).

Without the hub nothing changes: the web server keeps serving `current`.

Layout below `data` (default /var/lib/signage):

  store/<sha256>        every file once
  versions/<n>/         complete, checked versions
  versions/.incoming-n  a version being built
  current -> versions/n what the players get

Config: /etc/signage/agent.json (or --config):

  {"hub": "https://cms/…/signage/hub/v1/", "key": "<server key>",
   "data": "/var/lib/signage", "insecure": false,
   "centrifugo": {"api": "http://127.0.0.1:8001/api", "key": "…"}}

  python3 signage-agent.py [--config FILE] [--once]
"""

import argparse
import hashlib
import json
import os
import shutil
import ssl
import sys
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timezone

AGENT = '0.1.0'
PROTOCOL = 1
CHUNK = 1024 * 1024
# report during a transfer at most this often (seconds)
REPORT_EVERY = 10


def log(*parts):
    print(datetime.now().strftime('%Y-%m-%d %H:%M:%S'), *parts, flush=True)


class HubError(Exception):
    pass


class Agent:
    def __init__(self, config):
        self.hub = config['hub'].rstrip('/') + '/'
        self.key = config['key']
        self.data = config.get('data', '/var/lib/signage')
        self.centrifugo = config.get('centrifugo') or {}
        self.context = ssl.create_default_context()
        if config.get('insecure'):
            # a DEV hub with its own certificate
            self.context.check_hostname = False
            self.context.verify_mode = ssl.CERT_NONE
        self.store = os.path.join(self.data, 'store')
        self.versions = os.path.join(self.data, 'versions')
        self.current = os.path.join(self.data, 'current')
        os.makedirs(self.store, exist_ok=True)
        os.makedirs(self.versions, exist_ok=True)
        self.error = None
        self.transfer = None
        self.last_report = 0.0
        self.poll = 10

    # ---- the hub ----------------------------------------------------

    def request(self, call, body=None, headers=None, timeout=60):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.hub + call, data=data, method='GET' if body is None else 'POST')
        request.add_header('X-Signage-Key', self.key)
        request.add_header('User-Agent', 'signage-agent/' + AGENT)
        if body is not None:
            request.add_header('Content-Type', 'application/json')
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            return urllib.request.urlopen(request, timeout=timeout, context=self.context)
        except urllib.error.HTTPError as e:
            raise HubError(f'{call}: {e.code} {e.read()[:200].decode(errors="replace")}') from None
        except (urllib.error.URLError, OSError) as e:
            raise HubError(f'{call}: {e}') from None

    def report(self):
        """Tells the hub how things stand; returns what it is to do."""
        usage = shutil.disk_usage(self.data)
        body = {
            'protocol': PROTOCOL,
            'agent': AGENT,
            'active': self.active(),
            'versions': self.held(),
            'transfer': self.transfer,
            'error': self.error,
            'disk': {'free': usage.free, 'total': usage.total},
            'time': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        }
        # short: without the hub the round ends quickly, the players play on
        with self.request('status', body, timeout=20) as response:
            answer = json.load(response)
        self.last_report = time.monotonic()
        self.poll = max(2, int(answer.get('poll') or 10))
        return answer

    # ---- what it holds ----------------------------------------------

    def held(self):
        out = []
        for name in os.listdir(self.versions):
            if name.isdigit() and os.path.isdir(os.path.join(self.versions, name)):
                out.append(int(name))
        return sorted(out)

    def active(self):
        try:
            target = os.readlink(self.current)
        except OSError:
            return None
        name = os.path.basename(target.rstrip('/'))
        return int(name) if name.isdigit() else None

    # ---- deliver ----------------------------------------------------

    def stage(self, deliver):
        number = int(deliver['version'])
        with self.request(f'manifest/{number}') as response:
            manifest = json.load(response)
        files = manifest.get('files') or {}
        missing = {}
        for path, file in files.items():
            safe_path(path)
            sha = file['sha256']
            if not os.path.isfile(os.path.join(self.store, sha)):
                missing[sha] = int(file['size'])
        self.transfer = {
            'version': number,
            'files': len(missing),
            'filesDone': 0,
            'bytes': sum(missing.values()),
            'bytesDone': 0,
        }
        log(f'v{number}: {len(missing)} of {len(files)} files to fetch, {self.transfer["bytes"]} bytes')
        for sha, size in missing.items():
            self.fetch(sha, size)
            self.transfer['filesDone'] += 1
            self.maybe_report()

        incoming = os.path.join(self.versions, f'.incoming-{number}')
        if os.path.exists(incoming):
            shutil.rmtree(incoming)
        for path, file in files.items():
            target = os.path.join(incoming, *path.split('/'))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            source = os.path.join(self.store, file['sha256'])
            try:
                os.link(source, target)
            except OSError:
                shutil.copyfile(source, target)
        with open(os.path.join(incoming, 'manifest.json'), 'w', encoding='utf-8') as out:
            json.dump(manifest, out)
        check_version(incoming)
        final = os.path.join(self.versions, str(number))
        if os.path.exists(final):
            shutil.rmtree(final)
        os.rename(incoming, final)
        self.transfer = None
        log(f'v{number}: held')

    def fetch(self, sha, size):
        """One file into the store, resumed from a .part, checked against its sha256."""
        target = os.path.join(self.store, sha)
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
            self.transfer['bytesDone'] += have
        if have < size:
            headers = {'Range': f'bytes={have}-'} if have else {}
            with self.request(f'file/{sha}', headers=headers, timeout=120) as response:
                if have and response.status != 206:
                    # the hub sent the whole file: start over
                    have = 0
                    digest = hashlib.sha256()
                with open(part, 'ab' if have else 'wb') as out:
                    for block in iter(lambda: response.read(CHUNK), b''):
                        out.write(block)
                        digest.update(block)
                        self.transfer['bytesDone'] += len(block)
                        self.maybe_report()
        if digest.hexdigest() != sha:
            os.remove(part)
            raise HubError(f'file {sha[:12]}…: checksum differs, fetched again next round')
        os.replace(part, target)

    def maybe_report(self):
        if time.monotonic() - self.last_report >= REPORT_EVERY:
            try:
                self.report()
            except HubError as e:
                log('report during transfer:', e)

    # ---- activate ---------------------------------------------------

    def activate(self, number):
        target = os.path.join('versions', str(number))
        if not os.path.isdir(os.path.join(self.data, target)):
            raise HubError(f'activate v{number}: not held')
        temporary = self.current + '.new'
        if os.path.lexists(temporary):
            os.remove(temporary)
        os.symlink(target, temporary)
        os.replace(temporary, self.current)
        log(f'v{number}: active')
        self.publish({'type': 'reload', 'version': number})

    def publish(self, data, channel='signage:all'):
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

    # ---- keep what is needed ----------------------------------------

    def tidy(self, answer):
        """Keeps the active version, the wanted ones and one to roll back to; the store keeps their files."""
        held = self.held()
        active = self.active()
        keep = {active}
        if answer.get('deliver'):
            keep.add(int(answer['deliver']['version']))
        if answer.get('activate'):
            keep.add(int(answer['activate']))
        if active is not None:
            older = [n for n in held if n < active]
            if older:
                keep.add(max(older))
        removed = False
        for number in held:
            if number not in keep:
                shutil.rmtree(os.path.join(self.versions, str(number)))
                log(f'v{number}: removed')
                removed = True
        for name in os.listdir(self.versions):
            if name.startswith('.incoming-') and self.transfer is None:
                shutil.rmtree(os.path.join(self.versions, name))
        if removed:
            self.collect_garbage()

    def collect_garbage(self):
        used = set()
        for number in self.held():
            with open(os.path.join(self.versions, str(number), 'manifest.json'), encoding='utf-8') as source:
                used.update(file['sha256'] for file in (json.load(source).get('files') or {}).values())
        for name in os.listdir(self.store):
            if len(name) == 64 and name not in used:
                os.remove(os.path.join(self.store, name))

    # ---- the loop ---------------------------------------------------

    def round(self):
        answer = self.report()
        deliver = answer.get('deliver')
        if deliver and int(deliver['version']) not in self.held():
            self.stage(deliver)
            answer = self.report()
        wanted = answer.get('activate')
        if wanted and int(wanted) != self.active():
            self.activate(int(wanted))
        self.tidy(answer)
        self.error = None

    def run(self, once=False):
        log(f'signage-agent {AGENT}, hub {self.hub}, data {self.data}')
        while True:
            try:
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
            time.sleep(self.poll)


def safe_path(path):
    parts = path.split('/')
    if path.startswith('/') or '..' in parts or '' in parts or '\\' in path:
        raise HubError(f'manifest: bad path {path!r}')


def check_version(folder):
    """A version plays only when its structure holds: every page has its layer, every player its page."""
    with open(os.path.join(folder, 'structure.json'), encoding='utf-8') as source:
        structure = json.load(source)
    for node, page in (structure.get('pages') or {}).items():
        if not os.path.isfile(os.path.join(folder, *page['layer'].split('/'))):
            raise HubError(f'version check: page {node} has no layer')
    urls = structure.get('urls') or {}
    for key, player in (structure.get('players') or {}).items():
        if player.get('url') not in urls:
            raise HubError(f'version check: player {player.get("name", key)} has no page')
    for name in ('index.html', 'player/index.html', 'player/player.js'):
        if not os.path.isfile(os.path.join(folder, *name.split('/'))):
            raise HubError(f'version check: {name} missing')


def main():
    parser = argparse.ArgumentParser(description='Fluxo Signage agent')
    parser.add_argument('--config', default='/etc/signage/agent.json')
    parser.add_argument('--once', action='store_true', help='one round, then exit (exit code 1 on error)')
    args = parser.parse_args()
    with open(args.config, encoding='utf-8') as source:
        config = json.load(source)
    return Agent(config).run(once=args.once)


if __name__ == '__main__':
    sys.exit(main())
