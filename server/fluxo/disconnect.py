"""One fixed local operation. Only the unprivileged child contacts the CMS."""
import json
import os
import re
import subprocess
import sys
import urllib.request
from urllib.error import HTTPError

from . import cms, host, maintenance
from .media import atomic_write, sync_dir


def revoke(remove=None):
    path = cms.registered_config()
    config = json.loads(path.read_text())
    checked = cms.settings(json.dumps({k: config[k] for k in ("hub", "key")}))
    hub = checked["hub"]
    headers = {"X-Signage-Key": checked["key"], "Content-Type": "application/json"}
    opener = urllib.request.build_opener(cms.NoRedirect(), urllib.request.ProxyHandler({}))
    binding = host.CMS_PAIRED_CONFIG.with_name("binding.json")
    token = cms.connection_status()["connection"]
    # Persist the original version namespace before invalidating the credential.
    # A lost response can be retried only for this exact connection.
    try:
        with opener.open(urllib.request.Request(hub + "status", headers=headers), timeout=6) as response:
            server = cms.server_info(json.loads(response.read(65536)))
    except HTTPError as error:
        error.close()
        if error.code != 403 or not binding.exists() or json.loads(binding.read_text()).get("pending") != token:
            raise
    else:
        cms.check_binding(hub, server["id"])
        atomic_write(binding, json.dumps(dict(id=server["id"], hub=hub, pending=token)))
        body = {"disconnect": True}
        if remove:
            body["remove"] = remove
        request = urllib.request.Request(hub + "disconnect", headers=headers, data=json.dumps(body, separators=(",", ":")).encode())
        with opener.open(request, timeout=8) as response:
            if json.loads(response.read(512)) != {"disconnected": True}:
                raise ValueError("Unexpected CMS response")
    maintenance.grant_path().unlink(missing_ok=True)
    maintenance.control_path().unlink(missing_ok=True)
    if path == host.CMS_PAIRED_CONFIG:
        path.unlink()
    sync_dir(binding.parent)


def disconnect(request):
    with cms.pairing_lock():
        status = cms.connection_status()
        extra = []
        if isinstance(request, dict) and "remove" in request:
            request = request.copy()
            order = request.pop("remove")
            if not isinstance(order, str) or not re.fullmatch("[a-f0-9]{32}", order):
                raise cms.PairingError("Invalid removal request.")
            extra = [order]
        if not status["connected"] or request != {"operation": "disconnect", "connection": status["connection"]}:
            raise cms.PairingError("Connection changed. Reload SERVER Config.")
        if host.CMS_CONFIG.exists() and host.CMS_PAIRED_CONFIG.exists():
            raise cms.PairingError("Two CMS configurations found. Contact service.")
        watcher = host.CMS_PAIR_UNITS[2]
        try:
            host.run("systemctl", "stop", watcher, host.CMS_UNIT, capture=True, timeout=10)
            # Never parse network responses or remove user-controlled paths as root.
            subprocess.run([sys.executable, "-BEs", "-m", "fluxo.disconnect", "--revoke", *extra],
                           user="fluxo-cms", group="fluxo-cms", extra_groups=[],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=True, timeout=20)
            if host.CMS_CONFIG.exists():
                host.CMS_CONFIG.unlink()
                sync_dir(host.CMS_CONFIG.parent)
        finally:
            host.run("systemctl", "start", watcher, capture=True, timeout=5)
            if cms.registered_config():
                host.run("systemctl", "start", "--no-block", host.CMS_UNIT, capture=True, timeout=5)
        return {"connected": False}


if __name__ == "__main__":
    if sys.argv[1:2] == ["--revoke"] and len(sys.argv) in (2, 3):
        if os.geteuid() == 0:
            sys.exit(1)
        revoke(*sys.argv[2:])
    else:
        try:
            reply = disconnect(json.loads(sys.stdin.buffer.readline(256)))
        except cms.PairingError as error:
            reply = {"error": str(error)}
        except (ValueError, RecursionError, OSError, subprocess.SubprocessError):
            reply = {"error": "Disconnect not confirmed. Check CMS availability and retry."}
        print(json.dumps(reply))
