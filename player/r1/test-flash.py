"""Offline checks for the USB wizard. All writes stay in a disposable file."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import flash_r1 as app


class Fixture:
    port = "4"
    sectors = 36000

    def __init__(self, path):
        self.work = path
        self.disk = path / "test-emmc"
        self.writes = []
        self.reads = 0
        self.damage_at = None
        with self.disk.open("wb") as stream:
            stream.seek(512)
            stream.write(b"EFI PART")
            stream.seek(32768)
            stream.write(b"youyeetoo,r1")
            stream.seek(16 * app.BLOCK + 1080)
            stream.write(b"\x53\xef")
            stream.seek((self.sectors - 1) * 512)
            stream.write(b"EFI PART")
            stream.truncate(self.sectors * 512)

    def guard(self):
        pass

    def storage(self):
        return self.sectors

    def read(self, start, count):
        self.reads += 1
        with self.disk.open("rb") as stream:
            stream.seek(start * 512)
            data = stream.read(count * 512)
        dest = self.work / "readback"
        if self.reads == self.damage_at:
            data = b"?" + data[1:]
        dest.write_bytes(data)
        return dest

    def run(self, cmd, start, path):
        assert cmd == "wl"
        self.writes.append(start)
        with self.disk.open("r+b") as stream:
            stream.seek(start * 512)
            stream.write(path.read_bytes())


class Flash(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.board = Fixture(self.folder)
        self.raw = self.folder / "image"
        self.raw.write_bytes(b"R1" * 2048)
        self.original = app.digest(self.board.disk)

    def simulate(self, answers=("j", "PLAYER")):
        with patch("builtins.input", side_effect=answers), patch.object(app, "RAW_SIZE", 4096), \
                patch.object(app, "RAW_HASH", hashlib.sha256(self.raw.read_bytes()).hexdigest()):
            return app.flash(self.board, self.raw, self.folder)

    def test_device(self):
        device = "DevNo=1\tVid=0x2207,Pid=0x350b,LocationID=1a\tLoader"
        self.assertEqual(app.identify(device), ("1a", "loader"))
        self.assertEqual(app.identify(device.replace("Loader", "Maskrom")), ("1a", "maskrom"))
        for bad in ("", device + "\n" + device, device.replace("350b", "350a")):
            with self.assertRaises(ValueError):
                app.identify(bad)

    def test_loader_storage_and_port(self):
        self.enterContext(patch.object(app, "usb_tool", return_value=self.folder/"fixture"))
        found = "DevNo=1 Vid=0x2207,Pid=0x350b,LocationID=1 Loader"
        for info in ("", "Flash Size: 4096 Sectors", "Flash Size: 122142720 Sectors"):
            with patch.object(app.Rockchip, "run", side_effect=[found, found, "Change Storage OK", info]):
                with self.assertRaisesRegex(ValueError, "eMMC"):
                    app.Rockchip(self.folder, self.folder)
        replies = [found, found, "Change Storage OK", "Flash Size: 61071360 Sectors",
                   found.replace("LocationID=1", "LocationID=2")]
        with patch.object(app.Rockchip, "run", side_effect=replies):
            board = app.Rockchip(self.folder, self.folder)
            with self.assertRaisesRegex(ValueError, "Anschluss"):
                board.guard()

    def test_existing_backup_and_verified_write(self):
        self.assertTrue(self.simulate())
        self.assertEqual(self.original, app.digest(self.folder / "R1-emmc.img"))
        self.assertEqual(self.board.writes, [0, self.board.sectors - 33])

    def test_cancel(self):
        self.assertFalse(self.simulate(("j", "ja")))
        self.assertEqual(self.board.writes, [])

    def test_bad_backup(self):
        self.board.damage_at = 3
        with self.assertRaisesRegex(ValueError, "Sicherung"):
            self.simulate()
        self.assertEqual(self.board.writes, [])

    def test_changed_device(self):
        self.board.damage_at = 4
        with self.assertRaisesRegex(ValueError, "Ziel"):
            self.simulate()
        self.assertEqual(self.board.writes, [])

    def test_failed_verify(self):
        self.board.damage_at = 5
        with self.assertRaisesRegex(ValueError, "Schreibprüfung"):
            self.simulate()
        self.assertEqual(self.board.writes, [0])
        self.assertEqual(self.original, app.digest(self.folder / "R1-emmc.img"))

    def test_blank_emmc_has_no_board_identity(self):
        with self.board.disk.open("wb") as stream:
            stream.truncate(self.board.sectors * 512)
        with self.assertRaisesRegex(ValueError, "Leerer Bootbereich"):
            self.simulate()
        self.assertEqual(self.board.writes, [])

    def test_other_board(self):
        with self.board.disk.open("r+b") as stream:
            stream.seek(32768)
            stream.write(b"other")
        with self.assertRaisesRegex(ValueError, "PLAYER-Installation"):
            self.simulate()
        self.assertEqual(self.board.writes, [])


if __name__ == "__main__":
    unittest.main()
