#!/usr/bin/env python3
"""Firmware auf dem Einrichtungsrechner vorbereiten und den fluxo-Assistenten starten."""
import argparse
import hashlib
import io
import ipaddress
import platform
import re
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path

from fluxo.theme import config_template, player_config_assets


ROOT = Path(__file__).resolve().parent
FIRMWARE_NAME = "rk3566-usb-debian-trixie-core-6.1-arm64-20260806.zip"
FIRMWARE_DIR = "rk3566-usb-debian-trixie-core-6.1-arm64-20280806"
FILE_ID = "1VfDdDBXfs18_QL_0vZgBXlX6y5ms9MZX"
DOWNLOAD = f"https://drive.usercontent.google.com/download?id={FILE_ID}&export=download&confirm=t"
FILE_PAGE = f"https://drive.google.com/file/d/{FILE_ID}/view"
FIRMWARE_SHA256 = "fdc9f108d029bb9d4436465459c8491b75b763711279f5023c68983a621a4fa8"
FIRMWARE_SIZE = 645946520
ROCKCHIP_SOURCE = "https://github.com/rockchip-linux/rkdeveloptool.git"
ROCKCHIP_COMMIT = "304f073752fd25c854e1bcf05d8e7f925b1f4e14"
LIBUSB_VERSION = "1.0.30"
LIBUSB_SHA256 = "fea36f34f9156400209595e300840767ab1a385ede1dc7ee893015aea9c6dbaf"
FLASH_IMAGES = ("uboot", "misc", "dtbo", "resource", "kernel", "boot", "rootfs", "userdata")
MAC_LEASES = Path("/var/db/dhcpd_leases")
INSTALL_DECLINED = 3  # Rückgabewert des Geräteassistenten bei „nein“ vor dem Start


def verify_firmware(path):
    digest = hashlib.sha256()
    if path.stat().st_size != FIRMWARE_SIZE:
        raise ValueError(f"Unexpected size for the Debian archive {path.name}.")
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != FIRMWARE_SHA256:
        raise ValueError(f"SHA-256 checksum mismatch for {path.name}.")


def download_firmware(cache):
    target = cache / FIRMWARE_NAME
    if target.is_file():
        return target
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".download-", dir=cache) as work:
        partial = Path(work) / FIRMWARE_NAME
        print("Downloading Debian 13 Core from FriendlyELEC …", flush=True)
        try:
            with urllib.request.urlopen(DOWNLOAD, timeout=60) as response, partial.open("xb") as out:
                received = 0
                while chunk := response.read(1024 * 1024):
                    received += len(chunk)
                    if received > FIRMWARE_SIZE:
                        raise ValueError("The download exceeds the expected image size.")
                    out.write(chunk)
            verify_firmware(partial)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Download failed: {exc}\n"
                             f"Alternative download: {FILE_PAGE}\nThen pass the downloaded file with --archive.") from exc
        partial.replace(target)
    return target


def extract_firmware(archive, directory):
    verify_firmware(archive)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(directory)
    firmware = directory / FIRMWARE_DIR
    expected = ("parameter.txt", "MiniLoaderAll.bin", "RKDevTool.exe",
                *(name + ".img" for name in FLASH_IMAGES))
    if not all((firmware / filename).is_file() for filename in expected):
        raise ValueError("The Debian package is missing required files.")
    return firmware


def prepare(args):
    if args.open and platform.system() != "Windows":
        raise ValueError("RKDevTool.exe runs on Windows. Use the USB instructions on macOS or Ubuntu.")
    archive = args.archive or download_firmware(args.cache)
    args.cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".firmware-", dir=args.cache) as work:
        firmware = extract_firmware(archive, Path(work))
        destination = args.cache / f"{FIRMWARE_DIR}-{uuid.uuid4().hex[:8]}"
        firmware.rename(destination)
    print(f"Debian 13 Core verified and extracted: {destination}", flush=True)
    if args.open:
        print("Select only the intended SERVER in the vendor tool. "
              "Flashing erases its internal storage.", flush=True)
        open_rkdevtool(destination, wait=True)
    else:
        print("This step prepares the files without writing to the SERVER.")


def open_rkdevtool(firmware, *, wait):
    process = subprocess.Popen([str((firmware / "RKDevTool.exe").resolve())], cwd=firmware)
    if wait and process.wait():
        raise ValueError("RKDevTool exited with an error.")
    return process


def flash_plan(firmware):
    parameters = (firmware / "parameter.txt").read_text(encoding="ascii")
    if "MACHINE_MODEL: RK3566" not in parameters or "TYPE: GPT" not in parameters:
        raise ValueError("The image has no RK3566 GPT partition layout.")
    partitions = {name: (int(start, 16), int(size, 16) if size != "-" else None)
                  for size, start, name in re.findall(
                      r"(0x[0-9a-f]+|-)@(0x[0-9a-f]+)\(([a-z]+)(?::grow)?\)", parameters)}
    plan = []
    for name in FLASH_IMAGES:
        image = firmware / (name + ".img")
        start, capacity = partitions.get(name, (0, 0))
        size = image.stat().st_size
        with image.open("rb") as source:
            header = source.read(28)
        if header[:4] == b"\x3a\xff\x26\xed":
            sparse = struct.unpack("<I4H4I", header)
            size = sparse[5] * sparse[6]
        if start < 0x4000 or not size or (capacity is not None and size > capacity * 512):
            raise ValueError(f"{name} does not fit the partition layout.")
        plan.append((start, image))
    return plan


def build_command(command, directory):
    result = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    if result.returncode:
        details = "\n".join(result.stdout.splitlines()[-24:])
        raise ValueError(f"Could not build the USB tool ({command[0]}).\n{details}")


def build_rockchip_macos(source):
    compiler = subprocess.run(["/usr/bin/xcrun", "--find", "clang++"], capture_output=True, text=True)
    if compiler.returncode or not compiler.stdout.strip():
        raise ValueError("Install the Apple Command Line Tools with xcode-select --install.")
    libusb_dir = f"libusb-{LIBUSB_VERSION}"
    archive = source.parent / f"{libusb_dir}.tar.bz2"
    url = f"https://github.com/libusb/libusb/releases/download/v{LIBUSB_VERSION}/{archive.name}"
    with urllib.request.urlopen(url, timeout=60) as response, archive.open("xb") as out:
        shutil.copyfileobj(response, out)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != LIBUSB_SHA256:
        raise ValueError("Checksum mismatch for the libusb source archive.")
    subprocess.run(["/usr/bin/tar", "-xf", str(archive)], cwd=source.parent, check=True)
    libusb = source.parent / libusb_dir
    build_command(["./configure", "--disable-shared", "--enable-static",
                   "CC=/usr/bin/clang", "CXX=/usr/bin/clang++"], libusb)
    build_command(["/usr/bin/make", "-j4", "-C", "libusb"], libusb)

    # The pinned Rockchip source uses two fixed sector sizes as C++ array bounds.
    main_source = source / "main.cpp"
    original = main_source.read_bytes()
    declaration = b"int nSectorSize = 512;\n\tBYTE pBuf[nSectorSize * DEFAULT_RW_LBA];"
    if original.count(declaration) != 2:
        raise ValueError("Unexpected sector buffers in the rkdeveloptool source.")
    main_source.write_bytes(original.replace(declaration, b"const " + declaration))
    (source / "config.h").write_text('#define PACKAGE_VERSION "1.32"\n', encoding="ascii")
    sources = ("main.cpp", "crc.cpp", "RKBoot.cpp", "RKComm.cpp", "RKDevice.cpp",
               "RKImage.cpp", "RKLog.cpp", "RKScan.cpp")
    build_command([compiler.stdout.strip(), "-O2", "-fno-strict-aliasing", "-D_FILE_OFFSET_BITS=64",
                   "-I.", "-I", str(libusb / "libusb"), *sources,
                   str(libusb / "libusb/.libs/libusb-1.0.a"),
                   "-framework", "IOKit", "-framework", "CoreFoundation", "-framework", "Security",
                   "-o", "rkdeveloptool"], source)


def build_rockchip_linux(source):
    has_build_tools = all(shutil.which(name) for name in ("autoreconf", "automake", "pkg-config", "make"))
    has_usb_headers = has_build_tools and subprocess.run(
        ["pkg-config", "--exists", "libusb-1.0"], check=False).returncode == 0
    if not has_usb_headers:
        print("Installing rkdeveloptool build dependencies …", flush=True)
        subprocess.run(["sudo", "apt-get", "install", "-y", "build-essential", "autoconf",
                        "automake", "pkg-config", "libusb-1.0-0-dev", "libudev-dev"], check=True)
    for command in (["autoreconf", "-i"], ["./configure"], ["make", "-j4"]):
        build_command(command, source)


def rockchip_tool(cache):
    mac = platform.system() == "Darwin"
    suffix = f"-{platform.machine()}-libusb{LIBUSB_VERSION}" if mac else ""
    target = cache / f"rkdeveloptool-{ROCKCHIP_COMMIT[:12]}{suffix}"
    if target.is_file():
        return str(target.resolve())
    if mac and subprocess.run(["/usr/bin/xcrun", "--find", "clang++"], capture_output=True).returncode:
        raise ValueError("Install the Apple Command Line Tools with xcode-select --install.")
    if not mac and not shutil.which("git"):
        subprocess.run(["sudo", "apt-get", "install", "-y", "git"], check=True)
    print("Preparing the USB tool. This may take a moment.", flush=True)
    with tempfile.TemporaryDirectory(prefix=".rockchip-", dir=cache) as work:
        source = Path(work) / "src"
        git = "/usr/bin/git" if mac else "git"
        build_command([git, "clone", "--quiet", ROCKCHIP_SOURCE, str(source)], Path(work))
        build_command([git, "checkout", "--quiet", "--detach", ROCKCHIP_COMMIT], source)
        build = build_rockchip_macos if mac else build_rockchip_linux
        build(source)
        (source / "rkdeveloptool").replace(target)
    return str(target.resolve())


def usb_command(tool, *arguments, success=None):
    result = subprocess.run(["sudo", tool, *map(str, arguments)], capture_output=True, text=True,
                            timeout=1800 if arguments[0] == "wl" else 60)
    output = result.stdout + result.stderr
    if result.returncode or (success and success.casefold() not in output.casefold()):
        raise ValueError(f"Rockchip command {arguments[0]} failed: {output.strip()}")
    return output


def usb_device(tool, *, mask=False):
    output = usb_command(tool, "ld")
    lines = [line for line in output.splitlines() if "DevNo=" in line]
    return (len(lines) == 1 and
            re.search(r"Vid=0x2207,\s*Pid=0x350a\b", lines[0], re.IGNORECASE) is not None
            and (not mask or "maskrom" in lines[0].lower()))


def wait_usb(tool, *, mask=False):
    print("Waiting for the SERVER over USB …", flush=True)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if usb_device(tool, mask=mask):
            return
        time.sleep(2)
    raise ValueError("Could not identify a single SERVER in the expected USB mode.")


def flash_native(firmware, tool):
    plan = flash_plan(firmware)
    subprocess.run(["sudo", "-p", "Computer login password for USB access: ", "-v"], check=True)
    wait_usb(tool, mask=True)
    print("SERVER detected. Reinstalling erases the device. "
          "Connect only this SERVER and remove its microSD card.", flush=True)
    ack = input("Erase this SERVER and reinstall Debian? [yes/No] ").strip().lower()
    if ack not in {"yes", "ja"}:
        raise ValueError("Flashing canceled.")
    print("Reinstalling Debian. Keep the USB cable connected.", flush=True)
    usb_command(tool, "db", firmware / "MiniLoaderAll.bin", success="Downloading bootloader succeeded")
    wait_usb(tool)
    usb_command(tool, "cs", "1", success="Change Storage OK")
    usb_command(tool, "gpt", firmware / "parameter.txt", success="Writing gpt succeeded")
    usb_command(tool, "ul", firmware / "MiniLoaderAll.bin", success="Upgrading loader succeeded")
    for number, (start, image) in enumerate(plan, start=1):
        print(f"Writing Debian ({number}/{len(plan)}) …", flush=True)
        if not usb_device(tool):
            raise ValueError(f"Could not identify a single USB device before writing {image.name}.")
        usb_command(tool, "wl", hex(start), image)
    usb_command(tool, "rd", success="Reset Device OK")


def show_network_steps(system):
    print(
        "\nStep 3 of 4 · Connect Ethernet\n"
        "Keep this terminal open.\n"
        "1. Disconnect the USB data cable and plug in the SERVER power supply.\n"
        "2. Connect the SERVER WAN port directly to the setup computer. "
        "Use the computer's Ethernet port or adapter. "
        "Leave the SERVER LAN port free.\n"
        "3. Share the setup computer's Internet connection over that Ethernet port. "
        "This gives the SERVER an IP address and Internet access for installation.",
        flush=True,
    )
    if system == "Darwin":
        print(
            "\nOn Mac, open System Settings → General → Sharing → Internet Sharing. "
            "Share the current Internet connection, such as Wi-Fi, only to the Ethernet adapter. "
            "Turn off sharing when setup is complete.",
            flush=True,
        )
    print(
        "\nIf both devices use a router, check its device list for the "
        "SERVER IPv4 address. "
        "On the SERVER console, run ip -br -4 addr.",
        flush=True,
    )


def mac_address_suggestion():
    try:
        leases = MAC_LEASES.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    candidates = set()
    for record in re.findall(r"\{([^{}]*)\}", leases):
        fields = dict(re.findall(r"^\s*([a-z_]+)=(\S+)", record, re.MULTILINE))
        name = fields.get("name", "").lower()
        if not name.startswith(("nanopi", "friendlyelec")):
            continue
        try:
            address = ipaddress.IPv4Address(fields["ip_address"])
            expires = int(fields["lease"], 0)
        except (KeyError, ValueError):
            continue
        if address.is_private and not address.is_link_local and expires > time.time():
            candidates.add(str(address))
    return next(iter(candidates)) if len(candidates) == 1 else None


def wait_for_mac_address(timeout=90):
    print("Looking for the SERVER. You can connect Ethernet now.", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        address = mac_address_suggestion()
        if address:
            try:
                with socket.create_connection((address, 22), timeout=1):
                    return address
            except OSError:
                pass
        time.sleep(2)
    print("The Mac could not identify the SERVER. "
          "Check the cable and Internet Sharing, then try again.")
    return None


def ask_address(system):
    mac = system == "Darwin"
    suggestion = wait_for_mac_address() if mac else None
    while True:
        if suggestion:
            prompt = (f"Found the SERVER at {suggestion}. "
                      "Press Enter to use it or enter another IP address: ")
        elif mac:
            prompt = "Press Enter to search again or enter the IP address: "
        else:
            prompt = "SERVER IP address: "
        entry = input(prompt).strip() or suggestion
        if not entry and mac:
            suggestion = wait_for_mac_address()
            continue
        try:
            return str(ipaddress.IPv4Address(entry))
        except ValueError:
            print("Enter an IPv4 address, for example 192.168.1.42.")


def verified_project_key(path, expected):
    if path is None:
        print("CMS project · Open approvals → Public project key → Download public key.\n"
              "Use the public file only. Keep activate.fluxo and all private keys off the device.")
        value = input("Path to fluxo-project-public.key: ").strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        elif sys.platform != "win32":
            value = value.replace("\\ ", " ")
        path = Path(value)
    path = path.expanduser()
    if not path.is_file() or path.stat().st_size not in (64, 65):
        raise ValueError("Select the project's public.key file from CMS setup.")
    raw = path.read_bytes()
    if not re.fullmatch(rb"[0-9a-f]{64}\n?", raw) or not any(bytes.fromhex(raw.decode())):
        raise ValueError("Select the project's public.key file from CMS setup.")
    key = raw.decode("ascii").strip()
    if expected is None:
        expected = input("Paste the public key from the independent project record (64 characters): ").strip()
    if key != expected:
        raise ValueError("The public key differs from the CMS setup record.")
    return key


def setup(args):
    system = platform.system()
    if system not in {"Darwin", "Linux", "Windows"}:
        raise ValueError("Setup supports macOS, Ubuntu and Windows.")
    address = str(ipaddress.IPv4Address(args.address)) if args.address else ""
    key = verified_project_key(args.public_key, args.expected)
    print("Set up fluxo SERVER\n\nStep 1 of 4 · Prepare Debian", flush=True)
    archive = args.archive or download_firmware(args.cache)
    args.cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".setup-", dir=args.cache) as work:
        firmware = extract_firmware(archive, Path(work))
        print("\nStep 2 of 4 · Install Debian on the SERVER\n"
              "Hold MASK while the SERVER is off. "
              "Connect its USB data cable to this computer, wait three seconds and release MASK. "
              "If the SERVER is already connected in this mode, leave it connected.", flush=True)
        if system == "Windows":
            print("On Windows, install the FriendlyELEC Rockchip driver DriverAssitant_v5.12.zip once. Get it "
                  "from the 05_Tools folder: https://download.friendlyelec.com/NanoPiR3S\n"
                  "In the vendor tool, wait for 'Found One MASKROM Device', "
                  "start flashing, then close the window when it succeeds.", flush=True)
            open_rkdevtool(firmware, wait=True)
        else:
            flash_native(firmware, rockchip_tool(args.cache))
    show_network_steps(system)
    address = address or ask_address(system)
    print("\nStep 4 of 4 · Set up fluxo", flush=True)
    install(argparse.Namespace(address=address), project_key=key)
    clean_downloads(args.cache, archive if args.archive is not None else None)


def clean_downloads(cache, supplied_archive):
    downloaded = cache / FIRMWARE_NAME
    try:
        if supplied_archive is None or supplied_archive.resolve() != downloaded.resolve():
            downloaded.unlink(missing_ok=True)
        name_pattern = re.compile(re.escape(FIRMWARE_DIR) + r"-[0-9a-f]{8}")
        for directory in cache.iterdir():
            if name_pattern.fullmatch(directory.name) and not directory.is_symlink() and directory.is_dir():
                if all((directory / name).is_file() for name in ("parameter.txt", "MiniLoaderAll.bin", "RKDevTool.exe")):
                    shutil.rmtree(directory)
    except OSError as exc:
        print(f"Setup succeeded. Could not clean up {cache}: {exc}")
    else:
        print("Setup complete. Temporary downloads removed.")


def make_server_archive(destination):
    options = {"name": destination} if isinstance(destination, Path) else {"fileobj": destination}
    with tarfile.open(mode="w:gz", **options) as bundle:
        template = ROOT / "status.html"
        html = config_template(template).encode("utf-8")
        entry = bundle.gettarinfo(str(template), arcname=template.name)
        entry.size = len(html)
        bundle.addfile(entry, io.BytesIO(html))
        assets = ("PLAYER_ASSETS = " + repr(player_config_assets()) + "\n").encode()
        entry = tarfile.TarInfo("fluxo/config_assets.py")
        entry.mode = 0o644
        entry.size = len(assets)
        bundle.addfile(entry, io.BytesIO(assets))
        for source in [ROOT / "bootstrap.sh", ROOT / "maintenance/update_runtime.py",
                       ROOT / "agent/signage-agent.py", *sorted((ROOT / "fluxo").glob("*.py")),
                       *sorted((ROOT / "systemd").glob("fluxo-*.service")),
                       *sorted((ROOT / "systemd").glob("fluxo-*.timer"))]:
            bundle.add(source, arcname=source.relative_to(ROOT).as_posix(), recursive=False)


def probe(_args):
    tool = shutil.which("rkdeveloptool")
    if tool is None:
        raise ValueError("Install rkdeveloptool for your operating system.")
    help_result = subprocess.run([tool, "--help"], capture_output=True, text=True)
    if "list-partitions" in help_result.stdout + help_result.stderr:
        command = "list"
    else:
        command = "ld"
    subprocess.run([tool, command], check=True)


def install(args, *, project_key=None):
    if project_key is None:
        project_key = verified_project_key(args.public_key, args.expected)
    if not args.address:
        system = platform.system()
        show_network_steps(system)
        args.address = ask_address(system)
    address = str(ipaddress.IPv4Address(args.address))
    for tool in ("ssh", "scp"):
        if shutil.which(tool) is None:
            raise ValueError(f"{tool} is missing. Install the OpenSSH client on this computer.")
    target = f"pi@{address}"
    remote = ".fluxo-setup-" + uuid.uuid4().hex
    try:
        with socket.create_connection((address, 22), timeout=5):
            pass
    except OSError as exc:
        raise ValueError(f"SSH is not responding at {address}. "
                         "Check the power, WAN cable and Internet Sharing. "
                         "Once Debian is reachable, resume with “install "
                         f"{address}”. You can reuse the existing Debian installation.") from exc
    ssh_options = ["-o", "ConnectTimeout=8", "-o", "ConnectionAttempts=1"]
    print(f"Connecting to the SERVER at {address}. If SSH shows a device fingerprint, "
          "compare it with the Debian console before accepting it. On the console, run "
          "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub. "
          "If you see “REMOTE HOST IDENTIFICATION HAS CHANGED” after flashing, verify the new fingerprint on the device. "
          f"If it matches, run ssh-keygen -R {address} on the setup computer and retry “install {address}”.\n"
          "FriendlyELEC: https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S#Work_with_Debian_Core\n\n"
          ">>> ENTER THE FACTORY DEBIAN PASSWORD FOR pi\n"
          "    Password: pi\n"
          "    Enter pi at each SSH or sudo password prompt for the pi account.\n"
          "    The terminal hides what you type. You choose the new device password in the next step.\n",
          flush=True)
    with tempfile.TemporaryDirectory(prefix="fluxo-setup-") as work:
        archive = Path(work) / "server.tar.gz"
        make_server_archive(archive)
        subprocess.run(["ssh", *ssh_options, target, f"umask 077; mkdir {remote}"], check=True)
        subprocess.run(["scp", *ssh_options, archive.name, f"{target}:{remote}/server.tar.gz"],
                       cwd=archive.parent, check=True)
        remote_command = (
            f"cd {remote} && tar -xzf server.tar.gz && sudo sh bootstrap.sh && "
            f'cd "$HOME" && rm -rf -- {remote} && '
            'sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server install --project-key ' + shlex.quote(project_key)
        )
        result = subprocess.run(["ssh", *ssh_options, "-t", target, remote_command], check=False)
        if result.returncode == INSTALL_DECLINED:
            prefix = "& " if platform.system() == "Windows" else ""
            restart = f'{prefix}"{sys.executable}" "{Path(__file__).resolve()}" install {address}'
            raise ValueError(f"Debian is already installed. Resume fluxo setup with:\n  {restart}")
        if result.returncode:
            raise ValueError("SERVER setup requires follow-up. "
                             "Read the last message above. Debian is already installed.")


def maintenance_ssh(args):
    if re.fullmatch(r"fluxo-[0-9]{4}", args.target) is None:
        raise ValueError("Use a configured fluxo SSH alias, for example fluxo-1001.")
    ssh = ["-o", "ConnectTimeout=8", "-o", "ConnectionAttempts=1", "-o", "StrictHostKeyChecking=yes"]
    if args.ssh_config:
        ssh += ["-F", str(args.ssh_config.expanduser().resolve(strict=True))]
    return ssh


def trust_project(args):
    """Pin only the public key. An existing, different project needs explicit recovery."""
    ssh = maintenance_ssh(args)
    key = verified_project_key(args.public_key, args.expected)
    script = """set -eu
file=/etc/fluxo-approval.pub
test -f /usr/local/bin/fluxo-server || test -d /usr/lib/fluxo-r1
if [ -e "$file" ] || [ -L "$file" ]; then
    test ! -L "$file" && [ "$(cat "$file")" = "$1" ] && exit 0
    echo "Another project key is installed. No changes made." >&2
    exit 1
fi
umask 022
temp=$(mktemp /etc/fluxo-approval.XXXXXXXX)
trap 'rm -f -- "$temp"' EXIT
printf %s "$1" > "$temp"
chmod 644 "$temp"
ln "$temp" "$file"
"""
    command = shlex.join(["sudo", "/bin/sh", "-c", script, "fluxo", key])
    helper = ROOT.parent / "macos" / "fluxo_touch.py"
    completed = False
    if sys.platform == "darwin" and sys.stdin.isatty() and helper.is_file():
        import runpy
        completed = runpy.run_path(str(helper))["maintenance"](["ssh", *ssh], args.target, command)
    if not completed:
        subprocess.run(["ssh", *ssh, "-t", args.target, command], check=True)
    print("Project public key verified on", args.target)


def connect_cms(args):
    ssh = maintenance_ssh(args)
    print("In the CMS, open Signage → Devices → your server → Advanced → Manual setup.")
    print("Open Connect a server using the terminal and copy the connection settings.", flush=True)
    print("Enter the SERVER device password when sudo asks for it. Paste the CMS connection at the next prompt.", flush=True)
    subprocess.run(["ssh", *ssh, "-t", args.target, "sudo /usr/local/bin/fluxo-server cms-connect"], check=True)
    print("Verify SERVER status in CMS → Devices. New isolated SERVER installations include the factory public key. Use assign-screen.py in the workshop. The customer only connects the cables.")


def update(args):
    ssh = maintenance_ssh(args)
    if args.from_checkout and args.signature:
        raise ValueError("Use a signature with --release.")
    if args.release and not args.signature:
        raise ValueError("Provide the release signature with --signature.")
    remote = ".fluxo-update-" + uuid.uuid4().hex
    target = args.target
    with tempfile.TemporaryDirectory(prefix="fluxo-update-") as work:
        archive = Path(work) / "server.tar.gz"
        uploads = [archive.name]
        if args.from_checkout:
            make_server_archive(archive)
            action = "tar -xzf server.tar.gz && sudo /usr/bin/python3 -BEs maintenance/update_runtime.py"
        else:
            signature = Path(work) / "server.tar.gz.sig"
            shutil.copyfile(args.release.expanduser(), archive)
            shutil.copyfile(args.signature.expanduser(), signature)
            uploads.append(signature.name)
            # The installed launcher changes to its own code directory.
            action = 'sudo /usr/local/bin/fluxo-server apply-release "$PWD/server.tar.gz" "$PWD/server.tar.gz.sig"'
        subprocess.run(["ssh", *ssh, target, f"umask 077; mkdir {remote}"], check=True)
        try:
            subprocess.run(["scp", *ssh, *uploads, f"{target}:{remote}/"], cwd=archive.parent, check=True)
            helper = ROOT.parent / "macos" / "fluxo_touch.py"
            if sys.platform == "darwin" and not args.from_checkout and helper.is_file() and sys.stdin.isatty():
                import runpy
                if runpy.run_path(str(helper))["maintenance"](["ssh", *ssh], target, f"cd {remote} && {action}"):
                    return
            print("Enter the SERVER device password when sudo asks for it.", flush=True)
            subprocess.run(["ssh", *ssh, "-t", target, f"cd {remote} && {action}"], check=True)
        finally:
            subprocess.run(["ssh", *ssh, "-o", "BatchMode=yes", target, f"rm -rf -- {remote}"], check=False)


def pack_release(args):
    archive = args.archive.expanduser()
    with archive.open("xb") as stream:
        make_server_archive(stream)
    print(f"Built {archive}. Sign it before distribution.")


def update_site(args):
    if args.player_apk is None:
        return update(args)

    player_updater = ROOT.parent / "player" / "update-player.py"
    if not player_updater.is_file():
        raise ValueError("Run the combined update from the checkout containing server and player.")
    with tempfile.TemporaryDirectory(prefix="fluxo-site-update-") as work:
        snapshot = Path(work) / "approved-player.apk"
        shutil.copyfile(args.player_apk.expanduser(), snapshot)
        player = [sys.executable, "-B", str(player_updater), str(snapshot),
                  "--via", args.target, "--player-id", args.player_id]
        if args.ssh_config:
            player += ["--ssh-config", str(args.ssh_config.expanduser())]
        subprocess.run(player, check=True)
        update(args)
        try:
            subprocess.run([*player, "--apply"], check=True)
        except subprocess.CalledProcessError as error:
            raise ValueError("The Server update passed. The Player updater reported a failure. "
                             "Read its output before retrying the Player update.") from error


def main():
    parser = argparse.ArgumentParser(description="fluxo SERVER · Setup from macOS, Windows or Ubuntu")
    commands = parser.add_subparsers(dest="command", required=True)
    full = commands.add_parser("setup", help="prepare and flash Debian, then install fluxo")
    full.add_argument("--address", help="SERVER IPv4 address after Debian starts")
    firmware = commands.add_parser("prepare", help="download, verify and extract the Debian USB package")
    for command in (full, firmware):
        command.add_argument("--archive", type=Path, help="use a previously downloaded vendor ZIP file")
        command.add_argument("--cache", type=Path, default=Path.home() / "Downloads" / "fluxo-setup")
    firmware.add_argument("--open", action="store_true", help="open RKDevTool on Windows")
    commands.add_parser("probe", help="find the Rockchip device over USB with rkdeveloptool")
    server = commands.add_parser("install", help="install fluxo on a SERVER running Debian")
    server.add_argument("address", metavar="NANOPI_IP", nargs="?", help="omit for guided network setup")
    for command in (full, server):
        command.add_argument("--public-key", type=Path, help="public project key file downloaded from Open approvals")
        command.add_argument("--expected", help="public key from the independent project record")
    upgrade = commands.add_parser("update", help="update an installed server through its maintenance SSH alias")
    upgrade.add_argument("target", metavar="SSH_ALIAS")
    upgrade.add_argument("--ssh-config", type=Path, help="use a dedicated maintenance SSH profile")
    source = upgrade.add_mutually_exclusive_group(required=True)
    source.add_argument("--release", type=Path, help="signed Server release archive")
    source.add_argument("--from-checkout", action="store_true", help="use an approved checkout for recovery or development")
    upgrade.add_argument("--signature", type=Path, help="detached Ed25519 signature for --release")
    upgrade.add_argument("--player-apk", type=Path, help="approved signed APK to install after the Server check")
    upgrade.add_argument("--player-id", help="four-digit ID of the registered Player to update")
    connection = commands.add_parser("cms-connect", help="connect a SERVER to its CMS using the maintenance SSH alias")
    connection.add_argument("target", help="configured fluxo SSH alias, for example fluxo-1001")
    connection.add_argument("--ssh-config", type=Path, help="use a dedicated maintenance SSH profile")
    trust = commands.add_parser("trust-project", help="pin the CMS public key on SERVER or Linux PLAYER")
    trust.add_argument("target", metavar="SSH_ALIAS")
    trust.add_argument("public_key", type=Path)
    trust.add_argument("--expected", required=True, help="public key printed by the office setup")
    trust.add_argument("--ssh-config", type=Path)
    packaging = commands.add_parser("pack-release", help="build the Server archive for release signing")
    packaging.add_argument("archive", type=Path)
    argv = sys.argv[1:]
    if argv[:1] == ["--guided"]:
        argv = argv[1:]
        if argv[:1] != ["install"]:
            argv.insert(0, "setup")
    args = parser.parse_args(argv)
    if args.command == "update":
        if bool(args.player_apk) != bool(args.player_id):
            upgrade.error("provide both --player-apk and --player-id for a combined update")
        if args.player_id and not re.fullmatch(r"[0-9]{4}", args.player_id):
            upgrade.error("--player-id must have four digits")
        if args.player_apk and not args.release:
            upgrade.error("the combined update requires a signed Server release")
    if hasattr(args, "cache"):
        args.cache = args.cache.expanduser().resolve()
    try:
        {"setup": setup, "prepare": prepare, "probe": probe, "install": install,
         "update": update_site, "trust-project": trust_project, "cms-connect": connect_cms, "pack-release": pack_release}[args.command](args)
    except (EOFError, ValueError, OSError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"fluxo Setup: {exc}\n")


if __name__ == "__main__":
    main()
