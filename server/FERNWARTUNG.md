# fluxo remote maintenance on macOS and Windows

Each fluxo SERVER connects to the WireGuard hub. Each maintenance computer
uses its own WireGuard profile for all assigned SERVERS. The hub relays
only the ports that the maintenance role needs.

| Maintenance endpoint | Hub relay target |
| --- | --- |
| `10.213.67.1:21001` | `fluxo-1001` at `10.213.67.2:22` |
| `https://fluxo-1001.local/config/` | `fluxo-1001` at `10.213.67.2:443`, then port 8443 |
| `https://fluxo-1001.local:8443/1002/config/` | PLAYER settings on `fluxo-1001` at `10.213.67.2:8443` |

The SSH client authenticates to the box itself. The hub forwards encrypted
SSH and HTTPS. It keeps IPv4 and IPv6 forwarding disabled in the WireGuard
network namespace. Joining the VPN does not route the rest of the
maintenance computer's Internet traffic into it.

## Customer handover check

Record the device IDs, time and result for each site. Repeat after a planned
WAN interruption on the test bench and after a cold start. Keep the release
on hold if either management path fails.

1. Check CMS → SERVER status. Connection uses the latest CMS report (120 s).
   Maintenance VPN uses the SERVER's WAN route and last handshake with the
   configured WireGuard hub (180 s at sampling time). A missing or stale report
   is inconclusive. The two indicators can differ.
2. From the assigned maintenance client, open both configuration links above
   with the site's actual names and IDs. Verify TLS and the correct login pages.
3. From the signage checkout, run
   `python3 player/r1/setup-r1.py --via fluxo-1001 --player-id 1002 --operation check`
   for each managed Linux PLAYER, substituting the verified device IDs.
   Confirm the package, running service and project match.
4. If SSH closes before authentication, check the SERVER peer's last handshake
   at the hub and the relay service logs for the same time. Check local SERVER
   service status and the configured WAN route before changing device settings.
   A recent handshake alone cannot verify relay forwarding or login.

When the configured peer has no recent handshake but the WAN route is up,
the SERVER retries the configured endpoint during local status collection
at most once every five minutes. It keeps existing keys and routes. A retry
does not count as a successful handshake.

## Set up a maintenance computer once

1. In the WireGuard app on macOS or Windows, create an empty tunnel.
   Give the administrator its public key and keep the private key in the
   app. The administrator assigns a unique tunnel IP and provides the
   hub public key, its endpoint and any additional options. For the
   fluxo hub, use `vpn.fluxo.systems:51820` and
   `AllowedIPs = 10.213.67.1/32`. If you receive a complete profile instead,
   use **Import tunnel(s) from file** and protect the file like a password.
2. Use `ssh -V` in macOS Terminal or `ssh.exe -V` in PowerShell to check
   the SSH client. On Windows, install **OpenSSH Client** under **Optional
   features** if it is missing. Give the administrator your public SSH
   key as well if you need shell access. Use `ssh-keygen -t ed25519` if you
   need a key. Cancel if prompted to overwrite a key you already use.
3. Add the SSH alias to `~/.ssh/config` on macOS or
   `%USERPROFILE%\.ssh\config` on Windows. Set `IdentityFile` to your own
   key and secure the file on macOS with `chmod 600 ~/.ssh/config`.

   ```sshconfig
   Host fluxo-1001
       HostName 10.213.67.1
       Port 21001
       User fluxo-1001
       HostKeyAlias fluxo-1001
       IdentityFile ~/.ssh/id_ed25519
       IdentitiesOnly yes
       ForwardAgent no
       StrictHostKeyChecking ask
   ```

4. Activate the WireGuard profile and run `ssh fluxo-1001`. Compare the
   SSH fingerprint with the one confirmed by the administrator for the
   box before accepting it. The original Mac setup uses a pinned key in
   `~/.ssh/known_hosts_fluxo`, with strict key checking enabled.
5. On the box, verify the path through the tunnel:

   ```sh
   hostname
   sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server check --from-vpn --expect-closed-wan
   ```

   The hostname should be `fluxo-1001`. Use the device password at the
   sudo prompt. To finish maintenance, run `exit` and deactivate the
   WireGuard profile.

## Set up the SSH and HTTPS client

After a colleague's WireGuard peer is on the hub and their SSH key is
authorized on the box, generate a dedicated SSH profile:

```sh
python3 server/maintenance/setup-client.py fluxo-1001 \
  --hub-ip 10.213.67.1 --ssh-port 21001 \
  --host-key fluxo-1001-host.pub --fingerprint SHA256:EXPECTED
```

The device handover shows the public SSH host key and fingerprint.
Save the public key in `fluxo-1001-host.pub` and confirm the fingerprint
through an independent trusted channel. The helper works with OpenSSH on
macOS and Windows. It verifies and pins the supplied key, prints the
connection command and keeps the existing SSH profiles intact. Repeating
the same input is safe. For a known existing alias such as `fluxo-1001`,
continue using that alias.

On macOS, add both `--browser-ca fluxo-1001-ca.crt` and
`--browser-fingerprint EXPECTED_CA_SHA256` to the same setup-client command
to configure Safari and name resolution. Add `--browser-alias dekarium.local`
to trust the site's existing LAN alias as well. Use the site CA fingerprint
verified from the device handover. This is a one-time step per SERVER and
maintenance computer. Each additional PLAYER uses that same site trust.
On a Mac with an existing SSH alias, use the smaller browser setup command:

```sh
sudo sh server/maintenance/setup-status-macos.sh \
  fluxo-1001.local 10.213.67.1 fluxo-1001-ca.crt 'EXPECTED_FINGERPRINT' dekarium.local
```

The last argument is optional and is the site's existing .local alias.
The script verifies the fingerprint before importing the certificate,
refuses to overwrite a conflicting hosts entry and removes the managed
settings hostname entries written by the previous version. Windows still uses the
site's approved trust policy and hosts configuration. The WireGuard app
imports and activates the assigned profile. Hub peer and allowlist
changes remain administrator actions.

## Software updates over the maintenance tunnel

With the maintenance profile active, the same SSH relay carries file
transfers and administrative commands. A technician needs an authorized
SSH key and sudo access. Get the signed archive and its signature from
the approved release, then run the updater from the maintenance computer.

```sh
python3 server/setup-host.py update fluxo-1001 \
  --release fluxo-server.tar.gz --signature fluxo-server.tar.gz.sig
```

To update a registered PLAYER in the same run, add
`--player-apk fluxo-player.apk --player-id 1002`. The updater checks the
APK signer and version against the installed app first. It installs the
PLAYER only after the signed SERVER update and its health checks succeed.
The new paths are `/config/` on the SERVER and `/1002/config/` for that
PLAYER. Use the Android SDK tools required by the PLAYER updater.

With a dedicated SSH profile, append
`--ssh-config ~/.ssh/fluxo-maintenance/fluxo-1001.conf`. Enter the SERVER
device password when sudo prompts. The SERVER verifies the signature
using its installed Ed25519 public key before unpacking or running the
release. It rejects older releases. The updater validates the new Caddy
configuration and refreshes the appliance code, web configuration and
SERVER Config. It preserves the site configuration, content, certificate
store and active maintenance access. It restarts the web and PLAYER settings
services, the certificate button service, and DNS and mDNS on the isolated
LAN. It reloads the firewall to add the PLAYER settings port to the approved
interfaces. An ordinary failure during activation or the final health check
restores the previous code and configuration.

Before accepting the update, the SERVER checks that its HTTPS root and
existing CMS pairing are intact and that the previously active CMS
content is served over local HTTPS. If the hub was reachable before the
update, it must still identify the same SERVER afterward. If the site was
already offline, verify playback locally and check the hub when WAN returns.

Verify a second maintenance SSH connection and SERVER Config in the browser
after the update. Record the device PIN from `sudo fluxo-server config-pin` and the admin password from `sudo fluxo-server config-password` separately in the team vault. Check
**Software version**, **CMS delivery** and **Open PLAYER Config**. Verify that
the PLAYER resumes the assigned content. The pilot may keep its existing manually installed
VPN HTTPS policy during this routine update.

After updating from a release with a separate network PIN, the SERVER
Config session authorizes website rules and live data sources. The updater
removes the previous PIN file after the health check. The SERVER Config
password and PLAYER PINs carry over. Existing website rules from before
0.1.46 appear under the relevant PLAYER with **Approval required**. The rule
can be enabled and saved once the correct PLAYER is verified. From then on
the approval is tied to that PLAYER’s certificate. A replaced or
reprovisioned PLAYER needs its own approval, even with the same device ID.
Local CMS playback continues while a website rule awaits approval.

Debian package updates use the existing SSH session. Review them with
`sudo apt-get update` and `apt-get -s upgrade` before applying them in the
maintenance window. The fluxo installer and updater disable translated package
descriptions. The fluxo updater clears downloaded Debian packages and old
translation caches after the health check. It keeps existing Debian package
indexes available for maintenance.

After a successful software update the SERVER also trims manually published
content to the active release and one rollback release. On an older SERVER,
it chooses the newest complete release that existed before the current one
was activated. The CMS agent manages its separately delivered content.

### Linux PLAYER over the SERVER

With SERVER 0.1.74 or newer, keep the PLAYER on the isolated LAN. Choose option 7 in the setup assistant or run the following from the package directory.

    python3 player/r1/setup-r1.py --via fluxo-1001 --player-id 1002

The default checks the installed version and service. Use --operation verify for a signed file comparison, --operation update to install the signed DEB, or --operation shell for an interactive login. The SERVER resolves a unique, recently verified ID on its own PLAYER interface. The workstation verifies the PLAYER SSH key saved at setup and uses the existing personal login. The SERVER needs no PLAYER private key or new listening port. General SSH forwarding remains disabled. See the [PLAYER setup guide](../player/r1/EINRICHTUNG.md#fernwartung-über-den-server) for handover and existing devices.

### Prepare signed releases and provision the appliance

Generate a team Ed25519 release key once using OpenSSL 3. Keep the
private key in the team's restricted signing environment. Export the
public key to the maintenance computer through an approved channel.

```sh
umask 077
openssl genpkey -algorithm ED25519 -out server-release.key
openssl pkey -in server-release.key -pubout -out server-release.pub.pem
```

Install the verified public key during initial setup with
`sudo fluxo-server install --release-key /path/to/server-release.pub.pem`.
For an older appliance, first install the verifier over maintenance SSH from an
approved checkout using `python3 server/setup-host.py update fluxo-1001 --from-checkout`.
That mode is for migration, recovery or development by a trusted administrator.

```sh
scp server-release.pub.pem fluxo-1001:
ssh -t fluxo-1001 'sudo fluxo-server trust-release-key "$HOME/server-release.pub.pem"'
```

On the signing machine, pack an approved source version and sign the
archive. Distribute the archive and detached signature together.

```sh
python3 server/setup-host.py pack-release fluxo-server-0.1.27.tar.gz
openssl pkeyutl -sign -rawin -inkey server-release.key \
  -in fluxo-server-0.1.27.tar.gz -out fluxo-server-0.1.27.tar.gz.sig
```

## Update fluxo PLAYER

Use the approved, signed release APK and one authorized ADB device.
Run the command without `--apply` first:

```sh
python3 player/update-player.py /path/to/fluxo-player.apk --serial SERIAL
python3 player/update-player.py /path/to/fluxo-player.apk --serial SERIAL --apply
```

The helper compares the release package name, installed version code
and signing certificate. It installs in place and verifies the version
Android reports. Set `--adb`, `--aapt2` and `--apksigner` if Android SDK
tools are not on PATH. Connect the Orbsmart by local USB or use an authorized ADB connection
on the isolated PLAYER LAN. For a remote site, the maintenance tunnel
reaches the SERVER. The SERVER then runs ADB over its own LAN, so it
does not need to publish an ADB or forwarding port.

Prepare remote maintenance before shipping. If the site's IT policy
allows ADB, install Debian's `adb` package on the assigned SERVER. Connect
the Orbsmart to that SERVER's isolated PLAYER LAN and enable ADB over
Ethernet. Connect as the same SERVER user that will perform maintenance.
At the bench, confirm the known SERVER key on the Orbsmart and select
**Always allow from this computer**. Reconnect from a fresh maintenance
session and verify that `adb devices -l` reports `device`. Check again
after a planned setup restart before handover. Keep the assigned SERVER
and maintenance account with the site. Revoking the authorization,
resetting Android or changing the maintenance key requires a new
approval. Sites that disallow ADB need a separately approved update
method.

For an already registered PLAYER use the four-digit ID on the SERVER
status page. Activate the maintenance tunnel and run:

```sh
python3 player/update-player.py /path/to/fluxo-player.apk \
  --via fluxo-1001 --player-id 1002 --apply
```

The updater resolves one current registration on the isolated PLAYER LAN.
It checks the route, Android's ADB authentication, package, version and
signing certificate before it installs. If the identical APK is installed,
it reports success without restarting playback. Omit `--apply` for preflight
only. If the PLAYER is not registered, replace `--player-id 1002` with the
verified LAN addresses, for example `--lan-ip 172.27.73.1 --serial 172.27.73.194:5555`.
Check that the PIN, device ID and start URL still work and playback
resumes. If the site uses browser installation instead, give the operator
an approved HTTPS download for the signed APK and have them confirm the
update in Android. The download must be reachable from the PLAYER or
available through a browser on the site's network. An isolated PLAYER LAN
may have no route to a public download. When playback resumes, check the
installed version in the PLAYER's settings.

## Open SERVER Config over WireGuard

1. Map `fluxo-1001.local` to `10.213.67.1` on the maintenance computer.
   The LAN alias resolves locally through mDNS.
   The pilot uses an administrator-edited hosts file, `/etc/hosts` on
   macOS or `%SystemRoot%\System32\drivers\etc\hosts` on Windows.
   On networks that also resolve `.local` via mDNS, verify that the
   name reaches the Hub while the maintenance tunnel is active.
2. Obtain the public root certificate through verified SSH, from the
   USB export or from an administrator via a trusted channel. Run
   `sudo fluxo-server handover` on the new firmware to get its expected
   fingerprint. Compare it to the downloaded file with
   `openssl x509 -in fluxo-1001-ca.crt -noout -fingerprint -sha256`.
   Confirm the fingerprint independently before importing the root.
3. On macOS, use Keychain Access to import the certificate. Apply the
   hostname-scoped SSL trust policy if your administrator provides one.
   On Windows, have your administrator import the certificate into the
   approved trust store. If Firefox uses a separate trust store, ask
   your administrator to apply the browser's trust policy. Keep TLS
   validation enabled.
4. Open [SERVER Config](https://fluxo-1001.local/config/) and enter the
   device PIN from the team vault. Choose **Unlock admin settings** and enter
   the SERVER password for changes. The authenticated page offers
   a copy of the public certificate for another device.

Choose **Open PLAYER Config** in SERVER Config. The link opens a new tab and keeps the
SERVER name used to open that page and starts at a path such as
`/1002/config/`. That path redirects to the HTTPS login on port 8443.
The playback origin uses port 443. In the isolated PLAYER LAN, use the device name or its configured .local alias.
Through WireGuard, use the device name configured on the maintenance
computer. The macOS helper configures hostname-scoped SSL trust. Use
Safari on a Mac configured with this helper. Chrome skips these
hostname-scoped entries. [Chromium trust store implementation](https://chromium.googlesource.com/chromium/src/+/main/net/cert/internal/trust_store_mac.cc#113)
Provision and register each PLAYER before using its link.

The SERVER journal has a 64 MiB disk budget, a 16 MiB runtime budget
and a 14-day retention limit for archived journals. Debian's logrotate
timer rotates text logs. The PLAYER contact log is rotated in `/run`.
Software updates remove their upload and staging folders. If rollback
cannot be completed, the updater reports a recovery directory to keep
until the appliance has been recovered.

## Add or remove maintenance access

1. Create a separate peer on `wg0` with the colleague's public key and a
   free tunnel IP with a `/32` prefix. Restrict its client route to
   `10.213.67.1/32`. The current Mac is named **Wartungszugang Lars** and
   uses `10.213.67.3/32`.
2. Add the assigned maintenance IP to `/etc/fluxo-wartung/peers` on the
   hub, one IP per line. Reload the allowlist with
   `/usr/local/sbin/fluxo-wartung-relay --reload-allowlist`. This replaces
   the nftables set atomically without restarting the relay.
3. For shell access, add the colleague's SSH public key on the SERVER
   and verify their sign-in. Test HTTPS on their computer with the
   approved trust settings.
4. To revoke access, disable the WireGuard peer, remove its allowlist
   entry, reload the allowlist and remove its SSH key from each box.

Use the same profile when adding supported devices. Each added SERVER
needs its own WireGuard peer, fixed relay target and SSH alias. The
current HTTPS relay has one fixed target. Add an explicit hostname-to-box
mapping or a separate VPN HTTPS port for additional boxes. The three
ports in the [pilot relay script](maintenance/hub-relay.sh) currently
target `fluxo-1001` only.

## Hub and SERVER operation

On the Linux hub, `fluxo-wartung-relay.service` starts
`/usr/local/sbin/fluxo-wartung-relay`. The script enters the network
namespace of `fluxo-wireguard-wireguard-1` and binds its TCP ports to
`10.213.67.1`. It waits for the container to exit so systemd can restart
it in the replacement namespace. The `inet fluxo_wartung` filter only
accepts those connections on `wg0` from the maintenance allowlist.
Keep device peers out of the allowlist and leave both forwarding settings
at zero. Physical Ethernet isolation depends on the site's network
segmentation.

SERVER setup offers **Allow HTTPS from the WireGuard hub** after pairing.
The default is **no** for a new SERVER. Enabling it listens on the box's
WireGuard interface and allows only the configured hub IP to reach
TCP 443 and 8443. For an existing site, the hub administrator installs
the updated [relay script](maintenance/hub-relay.sh) and restarts the
relay service before updating the SERVER. The additional listener binds
to the WireGuard address and uses the existing maintenance allowlist.
The site WAN stays closed for both HTTPS ports. Limit traffic on the site's WAN and keep the
PLAYER LAN on its dedicated switch.

The pilot used a manual override before setup gained this option.
Plan the migration from a working local Debian console, since replacing
the setup configuration can interrupt the current connection. Back up
`/etc/fluxo-server` securely. Stop and disable the manual
`fluxo-vpn-https.socket` and stop its service. Move
`/etc/systemd/system/fluxo-firewall.service.d/80-vpn-https.conf` outside
the systemd unit directories, reload systemd and run the updated
`sudo fluxo-server install` from the console. Enable maintenance HTTPS
at the prompt. After setup, confirm the new socket, active firewall and
HTTPS through the hub. Retain the backup for rollback until these
checks pass.

## Before shipping

1. Set up the PLAYER on the assigned SERVER's isolated LAN with its
   intended address, approved signed app and HTTPS profile. Finish the
   PLAYER setup on the bench. It waits for the SERVER's status report to
   confirm the PLAYER certificate and opens SERVER Config.
2. On the PLAYER LAN, choose **Open PLAYER Config** in SERVER Config.
   Verify the trusted HTTPS sign-in screen and confirm that the assigned
   content plays after a restart. Record the PLAYER ID and address in
   the handover.
3. In **Signage → Devices** in the CMS, assign the PLAYER to its SERVER,
   check the content version, and confirm the SERVER and PLAYER report.
   Test the SERVER status page and the approved maintenance access from
   a separate connection to the maintenance tunnel.
4. Verify the approved software update path before delivery. The CMS
   Devices panel handles content versions. The signed PLAYER APK and
   SERVER software still use the maintenance tools described above.

## Acceptance checks

- Confirm SSH and trusted HTTPS from an authorized maintenance computer.
  Verify that a new connection fails with WireGuard off.
- Check the live nftables rules, counters and IPv4 and IPv6 forwarding in
  the hub container namespace. Test between two independent test peers
  to confirm isolation. Verify that a device peer cannot reach the relay
  ports and that an authorized peer cannot reach the other hub ports.
- Check the SERVER firewall and test TCP 22, 443 and 8443 from the site WAN.
  From outside the VPN, confirm that the hub does not publish the
  maintenance relay or fluxo status page. The public WireGuard portal,
  hub SSH and hosting control panel need their own operational review.
- Confirm the temporary WAN SSH allowance is closed after setup and the
  checks still pass after a reboot. Use `sudo fluxo-server check --expect-closed-wan`
  to verify the WAN SSH allowance, global IPv4 and IPv6 forwarding settings
  and the local ADB host listener. Review individual Internet permissions
  under **Other devices on the PLAYER LAN**. Test DHCP, DNS and PLAYER
  HTTPS on the isolated LAN. Keep these results with the site handover.
- Record the PLAYER model, Android security patch level, build type,
  bootloader state and the site's ADB policy before handing over the
  box. Use a vendor-supported production build with a locked bootloader.
  Keep ADB disabled for normal operation unless the site's IT team has
  approved authenticated ADB on the isolated PLAYER LAN for updates.
