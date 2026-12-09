"""Lokale Pakete vollständig kopieren und atomar freischalten."""
import contextlib
import fcntl
import hashlib
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path, data, mode=0o600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".fluxo-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(data.encode() if isinstance(data, str) else data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        sync_dir(path.parent)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temp)


@contextlib.contextmanager
def locked(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def copy_tree(source, target):
    for entry in source.iterdir():
        mode = entry.lstat().st_mode
        dest = target / entry.name
        if stat.S_ISDIR(mode):
            dest.mkdir(mode=0o755)
            copy_tree(entry, dest)
        elif stat.S_ISREG(mode):
            with entry.open("rb") as src, dest.open("xb") as dst:
                os.fchmod(dst.fileno(), 0o644)
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())
        else:
            raise ValueError(f"Nur reguläre Dateien und Verzeichnisse erlaubt: {entry}")
    sync_dir(target)


def tree_digest(root):
    digest = hashlib.sha256()
    for item in sorted(root.rglob("*")):
        digest.update(os.fsencode(item.relative_to(root)) + b"\0")
        if item.is_dir():
            digest.update(b"d")
        else:
            with item.open("rb") as stream:
                digest.update(b"f" + hashlib.file_digest(stream, "sha256").digest())
    return digest.digest()


def publish(content, source, version):
    if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}", version) is None:
        raise ValueError("Ungültige Inhaltsversion.")
    source = source.resolve(strict=True)
    if not source.is_dir() or source.is_relative_to(content) or content.is_relative_to(source):
        raise ValueError("Der Quellordner muss außerhalb des Inhaltsspeichers liegen.")
    releases = content / "releases"
    releases.mkdir(parents=True, exist_ok=True, mode=0o755)
    with locked(content / ".publish.lock"):
        release = releases / version
        stage = Path(tempfile.mkdtemp(prefix=".incoming-", dir=releases))
        link = content / ".current-next"
        try:
            copy_tree(source, stage)
            if not any((stage / p).is_file() for p in ("index.html", "wall/index.html", "touch/index.html")):
                raise ValueError("Im Paket fehlt index.html, wall/index.html oder touch/index.html.")
            if release.exists() or release.is_symlink():
                if release.is_symlink() or not release.is_dir() or tree_digest(stage) != tree_digest(release):
                    raise ValueError("Die Version existiert mit anderem Inhalt. Bitte eine neue Version verwenden.")
            else:
                stage.chmod(0o755)
                os.rename(stage, release)
                sync_dir(releases)
            link.unlink(missing_ok=True)
            link.symlink_to(Path("releases") / version, target_is_directory=True)
            os.replace(link, content / "current")
            sync_dir(content)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
            link.unlink(missing_ok=True)


def active_version(content):
    target = content / "current"
    return Path(os.readlink(target)).name if target.is_symlink() else None
