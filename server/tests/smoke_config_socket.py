"""Linux only. Exercise the Config service with a disposable project and no real device state."""
import base64
import json
import os
from pathlib import Path
import pwd
import secrets
import subprocess
import tempfile
import threading
import time
from unittest.mock import patch

from fluxo import approval, config_orders, network_policy
from fluxo.server_config import ServerConfig


with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    config_orders.SOCKET = root / "orders.sock"
    approval.PUBLIC = root / "approval.pub"
    private = root / "key"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", private], check=True)
    public = subprocess.check_output(["openssl", "pkey", "-in", private, "-pubout", "-outform", "DER"])
    approval.PUBLIC.write_text(public[-32:].hex())
    config = ServerConfig("fixture", network_policy.NetworkPolicy(root, "127.0.0.1", False),
                          display_name="Test", name_file=root / "device-name")
    with patch.object(config_orders.pwd, "getpwnam", return_value=pwd.getpwuid(os.getuid())):
        threading.Thread(target=config_orders.serve, args=(config, "1001"), daemon=True).start()
        for attempt in range(100):
            if config_orders.SOCKET.exists():
                break
            time.sleep(.01)
    assert config_orders.exchange()["name"] == "Test"
    now = int(time.time())
    row = dict(id=secrets.token_hex(16), purpose="signage.maintenance", action="signage.manage",
               parameters=dict(role="SERVER", operation="Save SERVER name", name="New name"),
               actor=5, issued=now, expires=now+40, device="1001")
    body = json.dumps(row).encode()
    message = root / "order"
    message.write_bytes(b"fluxo-approval-v1\n" + body)
    signature = subprocess.check_output(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", private, "-in", message])
    envelope = dict(payload=base64.b64encode(body).decode(), approval=signature.hex())
    assert config_orders.exchange(dict(envelope, approval="0"*128)) is None
    assert config.saved_name() == "Test"
    assert config_orders.exchange(envelope) is True
    assert config_orders.exchange(envelope) is None
    assert config_orders.exchange()["name"] == "New name"
    print("PASS Linux Config socket, signed write, invalid signature and duplicate blocked")
