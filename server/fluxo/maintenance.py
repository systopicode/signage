"""Site consent and bounded delivery for the CMS maintenance mailbox."""
import base64
from contextlib import closing
import http.client
import ipaddress
import json
import re
import secrets
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode

from . import approval, config_orders, host, player_admin, usb_controls
from .media import atomic_write

MAX_IMAGE = 768 * 1024
GRANT_SECONDS = 600
ACTIONS = {"signage.remove", "signage.manage", "screenshot", "startDemo", "endDemo", "display", "scrollOn", "scrollOff", "pointerOn", "pointerOff", "reload", "play", "label"}


def read(path, limit=65536):
    try:
        with path.open("rb") as stream:
            data = json.loads(stream.read(limit))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def grant_path():
    return host.CMS_PAIRED_CONFIG.parent / "maintenance.json"


def control_path():
    return host.CMS_PAIRED_CONFIG.with_name("remote-control.json")


def enable_control(server):
    key, number = server.get("controlKey"), server.get("id")
    if (type(number) is not int or not 1 <= number <= 2147483647 or not isinstance(key, str)
            or not re.fullmatch("[0-9a-f]{64}", key) or not any(bytes.fromhex(key))):
        raise ValueError("Update the CMS to enable remote control.")
    atomic_write(control_path(), json.dumps(dict(id=secrets.token_hex(16), key=key, server=number)))


def control():
    value = read(control_path(), 4096)
    if (type(value.get("server")) is int and isinstance(value.get("id"), str)
            and re.fullmatch("[0-9a-f]{32}", value["id"]) and isinstance(value.get("key"), str)
            and re.fullmatch("[0-9a-f]{64}", value["key"])):
        return value
    return {}


def disable_control():
    # Always close the PLAYER window before removing the SERVER binding.
    grant_path().unlink(missing_ok=True)
    control_path().unlink(missing_ok=True)


def server_setting(command):
    from . import cms
    try:
        with cms.pairing_lock():
            binding = control()
            config = cms.registered_config()
            status = read(host.DEVICE_STATUS, 384 * 1024)
            key = read(config).get("key") if config else None
            if (not key or not isinstance(key, str) or binding.get("id") != command["grant"]
                    or binding.get("server") != command["server"] or status.get("device_id") != command["device"]
                    or approval.verify(command["envelope"], command["device"], key) !=
                       {k: v for k, v in command.items() if k != "envelope"}):
                return False
            values = command["parameters"]
            if values == {"role": "SERVER", "operation": "Disable remote control"}:
                disable_control()
                return True
            if values["operation"] == "End extended maintenance":
                window = grant()
                if not window or window["id"] != values.get("window") or window["player"] != values.get("player"):
                    return False
                grant_path().unlink(missing_ok=True)
                return True
            if values["operation"] == "Remove and disconnect PLAYER":
                from . import enrollment
                if config_orders.exchange(command["envelope"]) is not True:
                    return False
                return enrollment.call(dict(device=values["player"], disconnect=command["envelope"])) == {"ok": True}
            if values["operation"] != "Remove and disconnect SERVER":
                return values["operation"] in config_orders.OPERATIONS and config_orders.exchange(command["envelope"]) is True
            connection = cms.connection_status()["connection"]
        # The disconnect service takes the same lock and stops this agent.
        return config_orders.exchange(dict(connection=connection, order=command["envelope"])) is True
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


def routine(command, state):
    params = command["parameters"]
    if command["action"] == "display":
        return (isinstance(params, dict) and set(params) <= {"mode", "rotation"}
                and supported(state, "display", params))
    return not params and command["action"] in {"screenshot", "startDemo", "endDemo", "play", "reload", "scrollOn", "scrollOff", "pointerOn", "pointerOff"}


def grant():
    value = read(grant_path(), 4096)
    return value if type(value.get("until")) is int and value["until"] > time.time() else {}


def routes():
    report = read(host.PLAYER_SETTINGS_ROUTES)
    if type(report.get("updated_at")) is not int or not 0 <= time.time() - report["updated_at"] <= 95:
        return {}
    return report.get("routes", {})


def configure(request, connected):
    if request.get("operation") == "maintenance-off":
        grant_path().unlink(missing_ok=True)
        return {"grant": None}
    if request.get("operation") == "maintenance-status":
        return {"grant": grant() or None}
    if not connected:
        raise ValueError("Connect this SERVER to the CMS first.")
    player = request.get("player")
    source = control()
    key, server = source.get("key"), source.get("server")
    verified_players = (read(host.DEVICE_STATUS, 384 * 1024).get("player_admin") or [])
    if (type(server) is not int or not 1 <= server <= 2147483647
            or not isinstance(key, str) or re.fullmatch(r"[0-9a-f]{64}", key) is None
            or not isinstance(player, str) or re.fullmatch(r"[0-9]{4}", player) is None
            or player not in routes() or not any(isinstance(row, dict) and row.get("id") == player
                                                 and row.get("site_maintenance") is True for row in verified_players)):
        raise ValueError("Enable remote control and select an online PLAYER.")
    value = {"id": secrets.token_hex(16), "player": player, "key": key,
             "until": int(time.time()) + GRANT_SECONDS, "server": server}
    atomic_write(grant_path(), json.dumps(value))
    return {"grant": value}


def supported(state, action, parameters):
    if action not in ACTIONS or not isinstance(parameters, dict):
        return False
    if action == "signage.manage":
        return (parameters.get("role") == "PLAYER" and isinstance(state.get("usbInputs"), list)
                and parameters in state["usbInputs"])
    if action in ("pointerOn", "pointerOff"):
        return not parameters and state.get("playbackControls") is True and isinstance(state.get("pointerVisible"), bool)
    if action == "label":
        name = parameters.get("name")
        return (state.get("playbackControls") is True and set(parameters) == {"name"}
                and isinstance(name, str) and name.isprintable() and 1 <= len(name) <= 80)
    if action == "display":
        modes = state.get("displayModes")
        if not isinstance(modes, list) or not modes:
            return False
        mode = parameters.get("mode")
        rotation = parameters.get("rotation")
        return (set(parameters) <= {"mode", "rotation", "confirmation"} and isinstance(mode, str)
                and ("confirmation" not in parameters or parameters["confirmation"] == "passkey")
                and (mode == "auto" or any(isinstance(m, dict) and m.get("key") == mode for m in modes[:64]))
                and ("rotation" not in parameters or (type(state.get("displayRotation")) is int
                     and state["displayRotation"] in range(4) and rotation in ("0", "1", "2", "3"))))
    return not parameters and (action in ("screenshot", "startDemo", "endDemo")
                               or state.get("playbackControls") is True)


def authorized(command, state):
    if not command.get("grant") or command["grant"] not in (grant().get("id"), control().get("id")):
        return False
    # Live PLAYER capabilities constrain signed browser orders, even during maintenance.
    return (routine(command, state) or command["action"] in ("signage.manage", "label")
            or (command["action"] == "display" and command["parameters"].get("confirmation") == "passkey"))


def verified(order, server, window):
    if not isinstance(order, dict) or type(server) is not int:
        return None
    payload, signature = order.get("payload"), order.get("signature")
    if (not isinstance(payload, str) or len(payload) > 2048 or not isinstance(signature, str)
            or re.fullmatch(r"[0-9a-f]{128}", signature) is None):
        return None
    try:
        data = base64.b64decode(payload, validate=True)
        command = json.loads(data)
        if not isinstance(command, dict):
            return None
        now = time.time()
        if not window or window.get("id") != command.get("grant"):
            binding = control()
            device = command.get("device")
            if not binding or not isinstance(device, str) or not re.fullmatch("[0-9]{4}", device):
                return None
            window = dict(binding, player=device, until=now + 45)
        if window.get("server") != server:
            return None
        issued, expires = command.get("issued"), command.get("expires")
        if (type(issued) is not int or type(expires) is not int or not issued <= now + 5
                or not now < expires <= min(issued + 40, window["until"])
                or command.get("server") != server or command.get("device") != window.get("player")
                or command.get("grant") != window.get("id") or command.get("action") not in ACTIONS
                or not re.fullmatch(r"[0-9a-f]{32}", command.get("id", ""))
                or not re.fullmatch(r"[0-9a-f]{64}", command.get("target", ""))
                or not isinstance(command.get("parameters"), dict)):
            return None
        with tempfile.TemporaryDirectory(prefix="fluxo-maintenance-") as temporary:
            folder = Path(temporary)
            (folder / "public.der").write_bytes(bytes.fromhex("302a300506032b6570032100" + window["key"]))
            (folder / "command").write_bytes(data)
            (folder / "signature").write_bytes(bytes.fromhex(signature))
            result = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-keyform", "DER", "-rawin",
                                     "-inkey", str(folder / "public.der"), "-in", str(folder / "command"),
                                     "-sigfile", str(folder / "signature")], capture_output=True, timeout=3)
            if result.returncode or window["key"] == approval.PUBLIC.read_text().strip():
                return None
            envelope = {"payload":payload, "approval":order.get("approval")}
            if approval.verify(envelope, window["player"]) != command:
                return None
            return dict(command, envelope=envelope)
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        return None


def execute(data, command):
    if command["action"] in ("signage.remove", "signage.manage") and command["parameters"].get("role") == "SERVER":
        removal = command["parameters"].get("operation") in ("Remove and disconnect PLAYER", "Remove and disconnect SERVER")
        if (command["action"] == "signage.remove") != removal:
            return False, b""
        if control().get("id") != command["grant"] or time.time() >= command["expires"]:
            return False, b""
        if command["parameters"].get("operation") not in ("Allow USB input", "Block USB input"):
            return server_setting(command), b""
        return usb_controls.request(command["envelope"]) is True, b""
    # Resolve the address only from the fresh, locally verified device registry.
    row = routes().get(command["device"])
    if not isinstance(row, dict) or row.get("prefix") != "/config":
        return False, b""
    try:
        address = str(ipaddress.IPv4Address(row["address"]))
        fingerprint = row["fingerprint"]
        if not isinstance(fingerprint, str) or re.fullmatch(r"[0-9a-f]{64}", fingerprint) is None:
            return False, b""
        with closing(player_admin.pinned_connection(address, timeout=15)) as connection:
            if not player_admin.connect_verified(connection, fingerprint):
                return False, b""
            connection.request("GET", "/health")
            response = connection.getresponse()
            state = json.loads(response.read(16385)) if response.status == 200 else {}
            if (not isinstance(state, dict) or state.get("id") != command["device"]
                    or not supported(state, command["action"], command["parameters"])
                    or state.get("cmsKeyHash") != command["target"] or state.get("siteMaintenance") is not True
                    or not authorized(command, state)
                    or time.time() >= command["expires"]):
                return False, b""
        tickets = Path(data) / "maintenance-tickets"
        tickets.mkdir(mode=0o755, exist_ok=True)
        nonce = secrets.token_hex(32)
        ticket = tickets / (nonce + ".json")
        atomic_write(ticket, json.dumps(command["envelope"]), 0o644)
        try:
            with closing(player_admin.pinned_connection(address, timeout=15)) as connection:
                if (not player_admin.connect_verified(connection, fingerprint)
                        or time.time() >= command["expires"] or not authorized(command, state)):
                    return False, b""
                connection.request("POST", "/config/site-maintenance", urlencode({"ticket": nonce}),
                                   {"Connection": "close", "Content-Type": "application/x-www-form-urlencoded",
                                    "X-Fluxo-Maintenance": "1"})
                response = connection.getresponse()
                if command["action"] == "screenshot":
                    image = response.read(MAX_IMAGE + 1)
                    if (response.status == 200 and response.getheader("Content-Type") == "image/jpeg"
                            and len(image) <= MAX_IMAGE and image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9")):
                        return True, image
                    return False, b""
                return response.status == 204, b""
        finally:
            ticket.unlink(missing_ok=True)
    except (OSError, ValueError, http.client.HTTPException, KeyError, TypeError):
        return False, b""


def result(data, command):
    """Record the order before doing anything, including across a service restart."""
    state = Path(data) / "maintenance-result.json"
    previous = read(state, 2 * MAX_IMAGE)
    if previous.get("id") == command["id"]:
        return previous
    outcome = {"id": command["id"], "ok": False, "image": ""}
    ledger = Path(data) / "maintenance-ledger.json"
    now = time.time()
    spent = {key: expiry for key, expiry in read(ledger).items() if type(expiry) is int and expiry > now}
    if command["id"] in spent or len(spent) >= 32:
        return outcome
    spent[command["id"]] = command["expires"]
    atomic_write(ledger, json.dumps(spent))
    atomic_write(state, json.dumps(outcome))
    good, image = execute(data, command)
    outcome.update(ok=good, image=base64.b64encode(image).decode())
    atomic_write(state, json.dumps(outcome))
    return outcome


def clear_result(data):
    (Path(data) / "maintenance-result.json").unlink(missing_ok=True)


def clean(data):
    now = time.time()
    directory = Path(data)
    for path in (directory / "maintenance-tickets").glob("*.json"):
        if path.stat().st_mtime < now - 60:
            path.unlink(missing_ok=True)
    state = directory / "maintenance-result.json"
    if state.is_file() and state.stat().st_mtime < now - 60:
        clear_result(data)
