import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from fluxo import security_log as log


class Denials(unittest.TestCase):
    def test_only_metadata_from_trusted_services(self):
        for fields, text, kind in [
            (dict(_TRANSPORT='kernel'), 'fluxo-wan-denied IN=en SRC=192.0.2.1 DST=192.0.2.2', 'wan'),
            (dict(_SYSTEMD_UNIT='fluxo-player-settings.service'), 'WARNING:fluxo-config-denied peer=192.0.2.1 status=401', 'config'),
            (dict(_SYSTEMD_UNIT='ssh.service', _COMM='sshd-session'), 'Failed password for private from 192.0.2.1 port 42 ssh2', 'ssh'),
        ]:
            item = {'MESSAGE': text, '__REALTIME_TIMESTAMP': '200'}
            self.assertIsNone(log.denial(item))
            self.assertEqual(log.denial(item | fields), [200, kind, '192.0.2.1'])
            self.assertIsNone(log.denial((item | fields) | {'MESSAGE': text.replace('192.0.2.1','bad')}))

    def test_retries_reboot_and_pairing_boundary(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            config = folder / 'agent.json'
            config.touch()
            stamp = config.stat().st_mtime_ns // 1000 + 1
            result = SimpleNamespace(returncode=0, stderr=b'', stdout=json.dumps({
                '_TRANSPORT': 'kernel', 'MESSAGE':'fluxo-wan-denied SRC=::1', '__REALTIME_TIMESTAMP':str(stamp)
            }).encode())
            with (patch.object(log, 'ACK', folder/'ack'), patch.object(log,'BATCH',folder/'batch'),
                  patch.object(log.host,'CMS_CONFIG',config), patch.object(log.host,'CMS_PAIRED_CONFIG',folder/'none'),
                  patch.object(log.grp,'getgrnam',return_value=SimpleNamespace(gr_gid=os.getgid())),
                  patch.object(log.os,'chown'), patch.object(log.subprocess,'run',return_value=result) as run):
                log.collect()
                batch = log.pending()
                self.assertEqual(batch['rows'], [[stamp,'wan','::1']])
                log.confirm(batch, 'wrong')
                log.collect()
                self.assertEqual(run.call_count,1)
                self.assertEqual(batch,log.pending())
                log.confirm(batch, batch['id'])
                self.assertIsNone(log.pending())
                log.BATCH.unlink()
                result.stdout = b''
                log.collect()
                self.assertIn('--since=@%d.%06d' % divmod(stamp+1, 1000000),run.call_args.args[0])
                log.BATCH.write_text(json.dumps(batch | {'id':'b'*64}))
                config.unlink()
                self.assertIsNone(log.pending())


class StartupIntegrity(unittest.TestCase):
    def test_change_reboot_and_upgrade(self):
        from fluxo import release
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            for name in ('fluxo','systemd','agent'):
                (folder/name).mkdir()
            app = folder / 'fluxo' / 'cli.py'
            page = folder/'status.html'
            app.write_text('a')
            page.write_text('b')
            with (patch.object(release,'__file__',str(folder/'fluxo'/'release.py')),
                  patch.object(release.host,'DEVICE_STATUS',folder/'run'/'status.json')):
                self.assertEqual(release.boot_integrity(), 'unverified')
                release.record_install(folder)
                self.assertEqual(release.boot_integrity(), 'unchanged')
                app.write_text('c')
                self.assertEqual(release.boot_integrity(), 'unchanged')  # cached until restart
                (folder/'run'/'integrity').unlink()
                self.assertEqual(release.boot_integrity(), 'changed')
                release.record_install(folder)
                self.assertEqual(release.boot_integrity(), 'unchanged')
                page.unlink()
                (folder/'run'/'integrity').unlink()
                self.assertEqual(release.boot_integrity(), 'changed')
