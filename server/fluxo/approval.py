"""Independent, project-specific approval verification. No key from the CMS."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

PUBLIC = Path("/etc/fluxo-approval.pub")


def project_fingerprint():
    """Diagnostics only. Never accept a verification key from a report or the CMS."""
    try:
        key = PUBLIC.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return "missing"
    if not re.fullmatch("[0-9a-f]{64}", key) or not any(bytes.fromhex(key)):
        return "missing"
    return hashlib.sha256(bytes.fromhex(key)).hexdigest()


def signed(envelope):
    if not isinstance(envelope,dict):
        raise ValueError("Missing approval")
    proof = envelope.get("approval")
    raw = envelope.get("payload")
    key = PUBLIC.read_text(encoding="ascii").strip()
    if (not re.fullmatch("[0-9a-f]{64}",key) or not isinstance(proof,str)
            or not re.fullmatch("[0-9a-f]{128}",proof) or not isinstance(raw,str) or len(raw)>2048):
        raise ValueError("Invalid approval")
    payload = base64.b64decode(raw,validate=True)
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        (root/"key").write_bytes(bytes.fromhex("302a300506032b6570032100"+key))
        (root/"signature").write_bytes(bytes.fromhex(proof))
        (root/"message").write_bytes(b"fluxo-approval-v1\n"+payload)
        result = subprocess.run(["openssl","pkeyutl","-verify","-rawin","-pubin","-keyform","DER",
                                 "-inkey",str(root/"key"),"-in",str(root/"message"),
                                 "-sigfile",str(root/"signature")],capture_output=True,timeout=3)
        if result.returncode:
            raise ValueError("Unapproved action")
    row = json.loads(payload)
    if not isinstance(row,dict):
        raise ValueError("Invalid signed request")
    return row


def verify(envelope, device, target=None):
    row = signed(envelope)
    now = time.time()
    if (not isinstance(row,dict) or row.get("purpose")!="signage.maintenance"
            or row.get("device")!=device or type(row.get("actor")) is not int or row["actor"]<1
            or type(row.get("issued")) is not int or type(row.get("expires")) is not int
            or not row["issued"] <= now+5 or not now < row["expires"] <= row["issued"]+40
            or (target is not None and row.get("target") != hashlib.sha256(target.encode()).hexdigest())):
        raise ValueError("Unexpected approval scope")
    return row
