"""Verify disposable CMS orders with the real NanoPi verifier, without network access."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from fluxo import approval, maintenance


def main():
    with tempfile.TemporaryDirectory() as work:
        grant, orders, public = json.loads(subprocess.check_output(
            ["php", str(Path(__file__).with_suffix(".php")), sys.argv[1], str(Path(work) / "cms"), "usb"]))
        approval.PUBLIC = Path(work)/"approval.pub"
        approval.PUBLIC.write_text(public)
        maintenance.host.CMS_PAIRED_CONFIG = Path(work)/"agent.json"
        maintenance.enable_control({"id":7,"controlKey":grant["key"]})
        remote = maintenance.control()
        assert remote["id"] != grant["id"]
        remote["id"] = grant["id"]
        maintenance.control_path().write_text(json.dumps(remote))
        revoke = orders.pop()
        assert not maintenance.verified(dict(revoke, approval=None), 7, {})
        assert not maintenance.verified(revoke, 8, {})
        cmd = maintenance.verified(revoke, 7, {})
        assert cmd and not maintenance.routine(cmd, {})
        maintenance.host.CMS_CONFIG = Path(work)/"static.json"
        maintenance.host.DEVICE_STATUS = Path(work)/"device.json"
        maintenance.host.CMS_PAIRED_CONFIG.write_text(json.dumps({"key":"test-server"}))
        maintenance.grant_path().write_text(json.dumps(dict(grant, id="a"*32)))
        maintenance.host.DEVICE_STATUS.write_text(json.dumps({"device_id":"1005"}))
        assert not maintenance.execute(work,cmd)[0]
        maintenance.host.DEVICE_STATUS.write_text(json.dumps({"device_id":"1001"}))
        maintenance.host.CMS_PAIRED_CONFIG.write_text(json.dumps({"key":"other"}))
        assert not maintenance.execute(work,cmd)[0]
        maintenance.host.CMS_PAIRED_CONFIG.write_text(json.dumps({"key":"test-server"}))
        assert maintenance.control() and maintenance.grant()
        assert maintenance.result(work,cmd)["ok"]
        assert not maintenance.control() and not maintenance.grant()
        assert json.loads(maintenance.host.CMS_PAIRED_CONFIG.read_text()) == {"key":"test-server"}
        maintenance.enable_control({"id":7,"controlKey":grant["key"]})
        assert not maintenance.verified(revoke,7,{}) and not maintenance.execute(work,cmd)[0]
        assert maintenance.control()
        print("PASS signed revocation, matching SERVER, expired binding, both grants closed, CMS still connected")
        maintenance.control_path().write_text(json.dumps(remote))
        for order, role, number, key in zip(orders[-2:], ("PLAYER","SERVER"), ("1003","1001"), ("island3","test-server")):
            cmd = maintenance.verified(order, 7, {})
            assert cmd and cmd["parameters"]["role"] == role and cmd["action"] == "signage.manage"
            assert approval.verify(cmd["envelope"], number, key)["parameters"] == cmd["parameters"]
            assert not maintenance.routine(cmd, {})
            assert maintenance.supported({"usbInputs":[cmd["parameters"]]},cmd["action"],cmd["parameters"]) == (role=="PLAYER")
        orders = orders[:-2]
        maintenance.control_path().unlink()
        state = {"displayModes": [{"key": "1920x1080:1114636288"}], "playbackControls": True, "pointerVisible": False}
        for order in orders:
            command = maintenance.verified(order, 7, grant)
            assert command and maintenance.supported(state, command["action"], command["parameters"])
            assert approval.verify(command["envelope"],"1003","island3")["action"] == command["action"]
            assert not maintenance.verified(dict(order, approval=None), 7, grant)
            assert not maintenance.verified(dict(order, approval="0"*128), 7, grant)
            assert not maintenance.verified(dict(order, approval=orders[0 if order!=orders[0] else 1]["approval"]), 7, grant)
            assert not maintenance.verified(order, 8, grant)
            assert not maintenance.verified(order, 7, dict(grant, player="1004"))
            assert not maintenance.verified(dict(order, signature="0" * 128), 7, grant)
        maintenance.control_path().write_text(json.dumps(remote))
        for order in orders:
            command = maintenance.verified(order, 7, {})
            assert command
            assert maintenance.routine(command, state) == (command["action"] in {"scrollOn", "scrollOff", "pointerOn", "pointerOff", "startDemo", "endDemo"})
        maintenance.control_path().unlink()
        assert not maintenance.verified(orders[0], 7, {})
    print(f"PASS {len(orders)} signed CMS orders + 2 USB passkey orders, acknowledgement, actor, target and signature checks")


if __name__ == "__main__":
    main()
