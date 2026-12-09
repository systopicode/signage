#!/usr/bin/env python3
"""
signage-dev — a Fluxo Signage server on the DEV machine of the CMS, without
a device (plan §10, phase 6). The same agent as on the NanoPi, with a
Centrifugo of its own like the one on the server; the web server of the CMS
host serves the active version.

  python server/dev/signage-dev.py --hub <hub url> --key <server key>
         --data <folder> --link <folder below the document root>
         --centrifugo <path to centrifugo(.exe)> [--port 8400] [--insecure]

  --data   the server's own files: store, versions, configs (not served,
           not synced, e.g. <project>/var/signage-dev/dekarium-01)
  --link   where the active version appears, e.g.
           <project>/public/var/signage/dekarium-01 (public/var is not synced)

The CMS shows the line for a server under Devices → the server → Setup.
The players: a browser on the same machine,

  <site>/var/signage/dekarium-01/player/?key=<player key>&ws=ws://127.0.0.1:8400/connection/websocket

`ws` because the player reaches Centrifugo directly here; on the server
Caddy passes /connection/ on, on the same host. Ctrl+C stops both.
"""

import argparse
import importlib.util
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

# what install.sh gives the namespace on the server (keep the two alike)
SIGNAGE_NAMESPACE = {
    'name': 'signage',
    'allow_subscribe_for_anonymous': True, 'allow_subscribe_for_client': True,
    'allow_publish_for_anonymous': True, 'allow_publish_for_client': True,
    'presence': True, 'history_size': 20, 'history_ttl': '600s',
}


def load_agent():
    # no __pycache__ in the package: the sync would carry it along
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('signage_agent', os.path.join(HERE, '..', 'agent', 'signage-agent.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def centrifugo_config(path, port):
    """The config of the server's Centrifugo, on other ports; an existing one keeps its API key."""
    config = None
    if os.path.isfile(path):
        with open(path, encoding='utf-8') as source:
            config = json.load(source)
    if config is None:
        config = {
            'log': {'level': 'info'},
            'health': {'enabled': True},
            'client': {'allowed_origins': ['*'], 'allow_anonymous_connect_without_token': True},
            'http_api': {'key': secrets.token_hex(24)},
            'channel': {'namespaces': [dict(SIGNAGE_NAMESPACE)]},
        }
    config['http_server'] = {'address': '127.0.0.1', 'port': port, 'internal_address': '127.0.0.1', 'internal_port': str(port + 1)}
    namespaces = config.setdefault('channel', {}).setdefault('namespaces', [])
    existing = next((n for n in namespaces if n.get('name') == 'signage'), None)
    if existing is None:
        namespaces.append(dict(SIGNAGE_NAMESPACE))
    else:
        existing.update(SIGNAGE_NAMESPACE)
    with open(path, 'w', encoding='utf-8') as out:
        json.dump(config, out, indent=2)
    return config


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


def main():
    parser = argparse.ArgumentParser(description='Fluxo Signage server on the DEV machine')
    parser.add_argument('--hub', required=True)
    parser.add_argument('--key', required=True)
    parser.add_argument('--data', required=True)
    parser.add_argument('--link', required=True)
    parser.add_argument('--centrifugo', required=True, help='path to the Centrifugo binary')
    parser.add_argument('--port', type=int, default=8400, help='websocket port; the API gets the next one')
    parser.add_argument('--insecure', action='store_true', help='the hub has a certificate of its own')
    parser.add_argument('--once', action='store_true', help='one round of the agent, then stop')
    args = parser.parse_args()

    data = os.path.abspath(args.data)
    os.makedirs(data, exist_ok=True)
    config = centrifugo_config(os.path.join(data, 'centrifugo.json'), args.port)
    api = f'http://127.0.0.1:{args.port + 1}'
    log_file = open(os.path.join(data, 'centrifugo.log'), 'ab')
    centrifugo = None
    if wait_for(api + '/health', 1):
        # left over from a run that was killed: same config, same key
        print(f'centrifugo: already running on {api}, used as it is', flush=True)
    else:
        centrifugo = subprocess.Popen([args.centrifugo, '-c', os.path.join(data, 'centrifugo.json')], stdout=log_file, stderr=subprocess.STDOUT)
    try:
        if not wait_for(api + '/health'):
            print(f'Centrifugo does not answer on {api}, see {data}/centrifugo.log', file=sys.stderr)
            return 1
        agent = load_agent()
        print(f'centrifugo: ws://127.0.0.1:{args.port}/connection/websocket (API {api})', flush=True)
        print(f'players:    <site>/.../{os.path.basename(os.path.abspath(args.link))}/player/?key=<player key>&ws=ws://127.0.0.1:{args.port}/connection/websocket', flush=True)
        return agent.Agent({
            'hub': args.hub,
            'key': args.key,
            'data': data,
            'link': os.path.abspath(args.link),
            'insecure': args.insecure,
            'centrifugo': {'api': api + '/api', 'key': config['http_api']['key']},
        }).run(once=args.once)
    except KeyboardInterrupt:
        return 0
    finally:
        if centrifugo is not None:
            centrifugo.terminate()
            try:
                centrifugo.wait(timeout=10)
            except subprocess.TimeoutExpired:
                centrifugo.kill()
        log_file.close()


if __name__ == '__main__':
    sys.exit(main())
