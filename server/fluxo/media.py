"""Lokale Pakete vollständig kopieren und atomar freischalten."""
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

RELEASE_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}")
ENTRY_POINTS = ("index.html", "wall/index.html", "touch/index.html")


def read_regular(path, limit, *, allow_empty=False):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f"{path.name} must be a regular file.")
        data = stream.read(limit + 1)
    if (not data and not allow_empty) or len(data) > limit:
        raise ValueError(f"{path.name} has an invalid size.")
    return data


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path, data, mode=0o600, *, gid=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".fluxo-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            if gid is not None:
                os.fchown(stream.fileno(), -1, gid)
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
            raise ValueError(f"Not a regular file: {source}")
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
                    raise ValueError(f"Only regular files and directories are allowed: {source / entry.name}")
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
    return (isinstance(manifest, dict)
            and {"version", "contentHash", "files"} <= manifest.keys()
            and ("package" in manifest or manifest.get("format") == 2))


def verify_cms_export(stage):
    manifest_path = stage / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError("The CMS export is missing manifest.json.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(files, dict) or not files:
        raise ValueError("manifest.json has no CMS export file list.")

    manifest_format = manifest.get("format", 1)
    if type(manifest_format) is not int or manifest_format not in (1, 2):
        raise ValueError("Unsupported CMS manifest format.")
    version = manifest.get("version") if manifest_format == 2 else None
    private_metadata = {"manifest.json"}
    if manifest_format == 2:
        if type(version) is not int or version < 1:
            raise ValueError("Invalid CMS version number.")
        if any(not isinstance(metadata, dict) or type(metadata.get("v")) is not int
               or metadata["v"] != version for metadata in files.values()):
            raise ValueError("This CMS version depends on other versions. Use Consolidate before exporting it.")
        private_metadata.update({"source.json", "changes.txt"})
        if private_metadata & files.keys() or (stage / f"v{version}").exists():
            raise ValueError("The CMS export uses a reserved path.")
    actual = {item.relative_to(stage).as_posix(): item for item in stage.rglob("*")
              if item.is_file() and item.relative_to(stage).as_posix() not in private_metadata}
    missing = files.keys() - actual.keys()
    extra = actual.keys() - files.keys()
    if missing:
        raise ValueError(f"The CMS export is missing a file listed in its manifest: {min(missing)}.")
    if extra:
        raise ValueError(f"A file is missing from the CMS manifest: {min(extra)}.")

    required = {"index.html", "player/index.html", "player/player.js", "structure.json"}
    missing_player = required - actual.keys()
    if missing_player:
        raise ValueError(f"The CMS export is missing a PLAYER file: {min(missing_player)}.")
    for name, metadata in files.items():
        if not isinstance(metadata, dict):
            raise ValueError(f"Invalid file record in the CMS manifest: {name}.")
        sha256, size = metadata.get("sha256"), metadata.get("size")
        if (type(size) is not int or size < 0 or not isinstance(sha256, str)
                or re.fullmatch(r"[a-f0-9]{64}", sha256) is None):
            raise ValueError(f"Invalid file record in the CMS manifest: {name}.")
        path = actual[name]
        if path.stat().st_size != size:
            raise ValueError(f"File size does not match the CMS manifest: {name}.")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha256:
                raise ValueError(f"SHA-256 does not match the CMS manifest: {name}.")

    address_prefix = f"/v{version}/" if version is not None else ""
    addresses = {address_prefix + name: path for name, path in actual.items()}
    structure = json.loads(actual["structure.json"].read_text(encoding="utf-8"))
    if not isinstance(structure, dict):
        raise ValueError("structure.json has no PLAYER structure.")
    pages, urls = structure.get("pages"), structure.get("urls")
    if not isinstance(pages, dict) or not pages or not isinstance(urls, dict) or not urls:
        raise ValueError("structure.json has no pages or addresses.")
    start = structure.get("start")
    if not isinstance(start, str) or start not in urls:
        raise ValueError("structure.json does not specify a valid start page.")
    assets = structure.get("assets")
    if not isinstance(assets, dict) or any(
        not isinstance(assets.get(kind), list) or any(not isinstance(item, str) for item in assets[kind])
        for kind in ("css", "js", "meta")
    ):
        raise ValueError("structure.json does not have valid CSS, JavaScript and metadata lists.")
    for page in pages.values():
        layer = page.get("layer") if isinstance(page, dict) else None
        if not isinstance(layer, str) or layer not in addresses:
            raise ValueError("A CMS page is missing its layer.")
        data = json.loads(addresses[layer].read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("body"), str):
            raise ValueError(f"The CMS layer has no HTML content: {layer}.")
    if any(str(node) not in pages for node in urls.values()):
        raise ValueError("An address in the CMS export refers to a missing page.")
    players = structure.get("players", {})
    if players != [] and not isinstance(players, dict):
        raise ValueError("structure.json has an invalid PLAYER mapping.")
    for player in players.values() if isinstance(players, dict) else ():
        if not isinstance(player, dict):
            raise ValueError("structure.json has an invalid PLAYER mapping.")
        address = player.get("url")
        if address is not None and (not isinstance(address, str) or address not in urls):
            raise ValueError("A CMS PLAYER mapping refers to a missing page.")
    if version is None:
        return
    for kind in ("css", "js"):
        if any(not asset.startswith(("http://", "https://", "//", "data:"))
               and unquote(urlsplit(asset).path) not in addresses for asset in assets[kind]):
            raise ValueError("A local CSS or JavaScript file is missing from the CMS export.")
    return version


def prepare_versioned_content(stage, version):
    # The validated release holds one complete CMS version. Keep metadata
    # outside the published document root.
    for name in ("manifest.json", "source.json", "changes.txt"):
        (stage / name).unlink(missing_ok=True)
    address_prefix = f"/v{version}/"
    children = list(stage.iterdir())
    version_dir = stage / f"v{version}"
    version_dir.mkdir(mode=0o755)
    for child in children:
        child.rename(version_dir / child.name)
    (stage / "player").mkdir(mode=0o755)
    for path in ("index.html", "player/index.html"):
        os.link(version_dir / path, stage / path)
    atomic_write(stage / "current.json", json.dumps({
        "version": version,
        "structure": f"{address_prefix}structure.json",
        "player": f"{address_prefix}player/player.js",
    }) + "\n", 0o644)
    sync_dir(stage / "player")
    sync_dir(version_dir)


def prune_releases(content):
    releases = content / "releases"
    if releases.is_dir() and not releases.is_symlink():
        with locked(content / ".publish.lock"):
            prune_releases_locked(content)


def prune_releases_locked(content, previous=None):
    releases = content / "releases"
    current = content / "current"
    if not current.is_symlink():
        return
    target = current.readlink()
    if target.parent != Path("releases"):
        return
    versions = {release.name: release for release in releases.iterdir()
                if RELEASE_NAME.fullmatch(release.name) and not release.is_symlink()
                and release.is_dir() and any((release / entry).is_file() for entry in ENTRY_POINTS)}
    if target.name not in versions:
        return
    del versions[target.name]
    if previous not in versions:
        activated = current.lstat().st_mtime_ns
        timestamps = {name: release.stat().st_mtime_ns for name, release in versions.items()}
        previous = max((name for name, stamp in timestamps.items() if stamp <= activated),
                       key=timestamps.get, default=None)
    versions.pop(previous, None)
    for release in versions.values():
        try:
            shutil.rmtree(release)
        except OSError as error:
            print(f"Could not remove old content version {release.name}: {error}", file=sys.stderr)


def publish(content, source, version, *, cms_export=False):
    if RELEASE_NAME.fullmatch(version) is None:
        raise ValueError("Invalid content version.")
    source = source.resolve(strict=True)
    if not source.is_dir() or source.is_relative_to(content) or content.is_relative_to(source):
        raise ValueError("Use a source folder outside the content store.")
    releases = content / "releases"
    releases.mkdir(parents=True, exist_ok=True, mode=0o755)
    if releases.is_symlink():
        raise ValueError("The content release directory must not be a symbolic link.")
    with locked(content / ".publish.lock"):
        previous = active_version(content)
        release = releases / version
        for stale in releases.glob(".incoming-*"):
            if not stale.is_symlink() and stale.is_dir():
                shutil.rmtree(stale)
        stage = Path(tempfile.mkdtemp(prefix=".incoming-", dir=releases))
        link = content / ".current-next"
        try:
            copy_tree(source, stage)
            if cms_export or is_cms_export(stage):
                cms_version = verify_cms_export(stage)
                if cms_version is not None:
                    prepare_versioned_content(stage, cms_version)
            elif not any((stage / entry).is_file() for entry in ENTRY_POINTS):
                raise ValueError("The package needs index.html, wall/index.html or touch/index.html.")
            if release.exists() or release.is_symlink():
                if release.is_symlink() or not release.is_dir() or tree_digest(stage) != tree_digest(release):
                    raise ValueError("This version already contains different content. Use a new version.")
            else:
                stage.chmod(0o755)
                os.rename(stage, release)
                sync_dir(releases)
            current = content / "current"
            target = Path("releases") / version
            if not current.is_symlink() or current.readlink() != target:
                link.unlink(missing_ok=True)
                link.symlink_to(target, target_is_directory=True)
                os.replace(link, current)
                sync_dir(content)
            prune_releases_locked(content, previous)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
            link.unlink(missing_ok=True)


def active_version(content):
    target = content / "current"
    return Path(os.readlink(target)).name if target.is_symlink() else None
