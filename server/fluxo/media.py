"""Lokale Pakete vollständig kopieren und atomar freischalten."""
import contextlib
import fcntl
import hashlib
import json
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


def copy_regular(source, target, parent_fd):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(source.name, flags, dir_fd=parent_fd), "rb") as src:
        if not stat.S_ISREG(os.fstat(src.fileno()).st_mode):
            raise ValueError(f"Keine reguläre Datei: {source}")
        with target.open("xb") as dst:
            os.fchmod(dst.fileno(), 0o644)
            shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())


def copy_tree(source, target, *, parent_fd=None):
    folder = os.open(source if parent_fd is None else source.name,
                     os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                mode = entry.stat(follow_symlinks=False).st_mode
                dest = target / entry.name
                if stat.S_ISDIR(mode):
                    dest.mkdir(mode=0o755)
                    copy_tree(source / entry.name, dest, parent_fd=folder)
                elif stat.S_ISREG(mode):
                    copy_regular(source / entry.name, dest, folder)
                else:
                    raise ValueError(f"Nur reguläre Dateien und Verzeichnisse erlaubt: {source / entry.name}")
    finally:
        os.close(folder)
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


def is_cms_export(stage):
    if all((stage / name).is_file()
           for name in ("structure.json", "player/index.html", "player/player.js")):
        return True
    manifest_path = stage / "manifest.json"
    if not manifest_path.is_file():
        return False
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return False
    return isinstance(manifest, dict) and {"package", "version", "contentHash", "files"} <= manifest.keys()


def verify_cms_export(stage):
    manifest_path = stage / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError("Im CMS-Export fehlt manifest.json.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(files, dict) or not files:
        raise ValueError("manifest.json enthält keine Dateiliste für einen CMS-Export.")

    actual = {item.relative_to(stage).as_posix(): item for item in stage.rglob("*")
              if item.is_file() and item != manifest_path}
    missing = files.keys() - actual.keys()
    extra = actual.keys() - files.keys()
    if missing:
        raise ValueError(f"Im CMS-Export fehlt eine Datei aus dem Manifest: {min(missing)}.")
    if extra:
        raise ValueError(f"Eine Datei fehlt im CMS-Manifest: {min(extra)}.")

    required = {"index.html", "player/index.html", "player/player.js", "structure.json"}
    missing_player = required - actual.keys()
    if missing_player:
        raise ValueError(f"Im CMS-Export fehlt eine Player-Datei: {min(missing_player)}.")
    for name, metadata in files.items():
        if not isinstance(metadata, dict):
            raise ValueError(f"Ungültige Dateidaten im CMS-Manifest: {name}.")
        sha256, size = metadata.get("sha256"), metadata.get("size")
        if (type(size) is not int or size < 0 or not isinstance(sha256, str)
                or re.fullmatch(r"[a-f0-9]{64}", sha256) is None):
            raise ValueError(f"Ungültige Dateidaten im CMS-Manifest: {name}.")
        path = actual[name]
        if path.stat().st_size != size:
            raise ValueError(f"Dateigröße stimmt nicht mit dem CMS-Manifest überein: {name}.")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha256:
                raise ValueError(f"SHA-256 stimmt nicht mit dem CMS-Manifest überein: {name}.")

    structure = json.loads(actual["structure.json"].read_text(encoding="utf-8"))
    if not isinstance(structure, dict):
        raise ValueError("structure.json enthält keine Player-Struktur.")
    pages, urls = structure.get("pages"), structure.get("urls")
    if not isinstance(pages, dict) or not pages or not isinstance(urls, dict) or not urls:
        raise ValueError("structure.json enthält keine Seiten und Adressen.")
    start = structure.get("start")
    if not isinstance(start, str) or start not in urls:
        raise ValueError("structure.json enthält keine gültige Startseite.")
    assets = structure.get("assets")
    if not isinstance(assets, dict) or any(
        not isinstance(assets.get(kind), list) or any(not isinstance(item, str) for item in assets[kind])
        for kind in ("css", "js", "meta")
    ):
        raise ValueError("structure.json enthält keine gültigen Listen für CSS, JavaScript und Meta-Tags.")
    for page in pages.values():
        layer = page.get("layer") if isinstance(page, dict) else None
        if not isinstance(layer, str) or layer not in actual:
            raise ValueError("Für eine CMS-Seite fehlt der zugehörige Layer.")
        data = json.loads(actual[layer].read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("body"), str):
            raise ValueError(f"Der CMS-Layer enthält keinen HTML-Inhalt: {layer}.")
    if any(str(node) not in pages for node in urls.values()):
        raise ValueError("Eine Adresse im CMS-Export verweist auf eine fehlende Seite.")
    players = structure.get("players", {})
    if players == []:
        return
    if not isinstance(players, dict):
        raise ValueError("structure.json enthält eine ungültige Player-Zuordnung.")
    for player in players.values():
        if not isinstance(player, dict):
            raise ValueError("structure.json enthält eine ungültige Player-Zuordnung.")
        address = player.get("url")
        if address is not None and (not isinstance(address, str) or address not in urls):
            raise ValueError("Eine CMS-Player-Zuordnung verweist auf eine fehlende Seite.")


def publish(content, source, version, *, cms_export=False):
    if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}", version) is None:
        raise ValueError("Ungültige Inhaltsversion.")
    source = source.resolve(strict=True)
    if not source.is_dir() or source.is_relative_to(content) or content.is_relative_to(source):
        raise ValueError("Der Quellordner muss außerhalb des Inhaltsspeichers liegen.")
    releases = content / "releases"
    releases.mkdir(parents=True, exist_ok=True, mode=0o755)
    with locked(content / ".publish.lock"):
        release = releases / version
        for stale in releases.glob(".incoming-*"):
            if not stale.is_symlink() and stale.is_dir():
                shutil.rmtree(stale)
        stage = Path(tempfile.mkdtemp(prefix=".incoming-", dir=releases))
        link = content / ".current-next"
        try:
            copy_tree(source, stage)
            if cms_export or is_cms_export(stage):
                verify_cms_export(stage)
            elif not any((stage / p).is_file() for p in ("index.html", "wall/index.html", "touch/index.html")):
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
