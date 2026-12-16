"""Export only denied connection metadata. The CMS service cannot read the journal."""
import grp
import hashlib
import ipaddress
import json
import logging
import os
import re
import stat
import subprocess
import time
from pathlib import Path

from . import host
from .media import atomic_write

BATCH = Path('/run/fluxo-status/denials.json')
ACK = Path('/var/lib/fluxo-cms/denials.ack')
DAY = 86400 * 1000000


def denial(record):
    message = record.get('MESSAGE')
    if not isinstance(message, str):
        return None
    if record.get('_TRANSPORT') == 'kernel' and message.startswith('fluxo-wan-denied '):
        kind, match = 'wan', re.search(r'\bSRC=(\S+)', message)
    elif record.get('_SYSTEMD_UNIT') == 'fluxo-player-settings.service':
        kind, match = 'config', re.search(r'fluxo-config-denied peer=(\S+) status=(?:401|403|429|30[23])\b', message)
    elif record.get('_SYSTEMD_UNIT') == 'ssh.service' and record.get('_COMM') in ('sshd', 'sshd-session'):
        kind, match = 'ssh', re.search(r'^Failed (?:password|publickey|keyboard-interactive[^ ]*) for .* from (\S+) port ', message)
    else:
        return None
    if match and '%' not in match[1]:
        try:
            return [int(record['__REALTIME_TIMESTAMP']), kind, str(ipaddress.ip_address(match[1]))]
        except (ValueError, KeyError, TypeError):
            pass
    return None


def acknowledged():
    try:
        # Never follow a link supplied by the unprivileged delivery service.
        fd = os.open(ACK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as f:
            if stat.S_ISREG(os.fstat(fd).st_mode):
                value = json.loads(f.read(256))
                if (isinstance(value, dict) and type(value.get('next')) is int
                        and isinstance(value.get('id'), str) and re.fullmatch('[a-f0-9]{64}', value['id'])):
                    return value
    except (OSError, ValueError):
        pass
    return {}


def paired_since():
    for path in (host.CMS_CONFIG, host.CMS_PAIRED_CONFIG):
        try:
            return path.stat().st_mtime_ns // 1000
        except FileNotFoundError:
            continue
    return None


def collect():
    """Called by the existing root status timer. Keep a pending batch until receipt."""
    try:
        now = time.time_ns() // 1000
        paired = paired_since()
        if paired is None:
            return
        ack = acknowledged()
        since = max(paired, now - 14 * DAY, min(now, ack.get('next', 0)))
        if BATCH.exists():
            last = json.loads(BATCH.read_text())
            if last.get('paired') == paired:
                if last['rows'] and ack.get('id') != last['id']:
                    return
                since = max(since, min(now, last['next']))
        result = subprocess.run([
            'journalctl', '--quiet', '--no-pager', '--output=json', '--lines=+48',
            '--output-fields=MESSAGE,_TRANSPORT,_SYSTEMD_UNIT,_COMM',
            '--since=@%d.%06d' % divmod(since, 1000000),
            '--grep=^fluxo-wan-denied |fluxo-config-denied peer=|^Failed (password|publickey|keyboard-interactive)',
            '_TRANSPORT=kernel', '+', '_SYSTEMD_UNIT=fluxo-player-settings.service', '+', '_SYSTEMD_UNIT=ssh.service',
        ], capture_output=True, timeout=3, check=False)
        if result.returncode not in (0, 1) or result.stderr:
            return
        records = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
        rows = [row for item in records if (row := denial(item))]
        end = int(records[-1]['__REALTIME_TIMESTAMP']) + 1 if records else now
        token = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
        atomic_write(BATCH, json.dumps(dict(id=token, rows=rows, next=end, paired=paired)), 0o600)
        os.chown(BATCH, -1, grp.getgrnam('fluxo-cms').gr_gid)
        os.chmod(BATCH, 0o640)
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired):
        logging.warning('Cannot refresh denied access summary')


def pending():
    try:
        data = json.loads(BATCH.read_text())
        if data['rows'] and data['paired'] == paired_since() and data['id'] != acknowledged().get('id'):
            return data
    except (OSError, KeyError, ValueError, TypeError):
        pass
    return None


def confirm(batch, receipt):
    if batch and batch['id'] == receipt:
        try:
            atomic_write(ACK, json.dumps(dict(id=receipt, next=batch['next'])))
        except OSError:
            logging.warning('Cannot record access log receipt')
