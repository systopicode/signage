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
            ["php", str(Path(__file__).with_suffix(".php")), sys.argv[1], str(Path(work) / "cms")]))
        approval.PUBLIC = Path(work)/"approval.pub"
        approval.PUBLIC.write_text(public)
        state = {"displayModes": [{"key": "1920x1080:1114636288"}], "playbackControls": True}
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
    print(f"PASS {len(orders)} signed CMS orders, acknowledgement, actor, target and signature checks")


if __name__ == "__main__":
    main()
