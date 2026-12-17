# CMS content delivery

[Werksfreigabe und Gerätetausch](../EINRICHTUNG.md) · Neue isolierte Standorte nutzen die signierte Zuordnung. Ein Ersatzgerät erhält eine eigene ID und eine separate CMS-Zuweisung. Der Einmalcode gilt nur für Bestandsstandorte ohne Werksfreigabe.


## Set up a fluxo appliance before shipping

1. Set up the SERVER. The setup shows the SERVER Config address, device PIN and
   admin password. From a computer on the PLAYER LAN, open that HTTPS address,
   for example `https://fluxo-1001.local/config/`, and sign in with the PIN. Choose **Unlock admin settings** and enter the admin password. The page is
   available before CMS pairing. Use the site CA and verify its fingerprint
   from the setup handover. For remote access, use the site's configured
   [WireGuard maintenance route](FERNWARTUNG.md#open-server-config-over-wireguard).
2. In your HTTPS CMS, open **Signage → Devices**. To reconnect, reload and
   select the existing SERVER. For a new installation, choose **Add SERVER** in
   the overview to use this CMS as the hub, or open a hub and add the SERVER
   there. Name the SERVER, choose **Get connection link**, then **Copy connection link**.
3. Sign in to **SERVER Config** on that appliance. Paste the link under
   **Connect to CMS** and submit it. Alternatively, use the displayed hub
   address and one-time code. Both options redeem the same invitation. The link can be used once within ten
   minutes. Return to the CMS and choose **Check connection** after the
   appliance confirms the connection.
4. Connect the Android or PLAYER to the isolated PLAYER LAN. Select
   **Check for players** to read the latest report. Allow up to a minute
   for the next network inventory and CMS report. From SERVER 0.1.53 the
   agent also reports up to 32 unverified DHCP names matching `fluxo-####`.
   A lease may remain after unplugging a device. A name alone grants no
   access. Verify the PLAYER certificate and complete registration first.
   Factory-assigned sites verify the prepared PLAYER automatically. Keep the
   assignment when reconnecting the SERVER to its existing CMS entry.
   Only at legacy sites without factory assignment, select
   **Connect** next to the correct unverified ID in SERVER Config or CMS → Devices.
   Alternatively select **Show code on PLAYER** in PIN-protected PLAYER Config. This only requests a code on the physical display.
   Screenshots are disabled while the code is visible. The PLAYER requires the
   approved site CA. Android requires the managed office profile and an
   empty manual Start URL. Match the device ID and enter the eight digits
   in **Connect PLAYER** in SERVER Config or the CMS. The code expires
   after two minutes, five wrong entries or one successful use.
   The SERVER consumes the code before registration. The form closes on success and the device list refreshes automatically. The PLAYER connects automatically and closes the code screen upon confirmation. Allow 40 seconds for the SERVER to collect a CMS request. SERVER Config waits up to 60 seconds for the PLAYER connection report.
   For terminal access, use e.g. `sudo fluxo-server confirm-player 1002`
   and enter the code at the prompt.
   On the SERVER's CMS page, choose **Add PLAYER** under **Discovered PLAYERS**.
   Choose **Choose a page** next to the newly added PLAYER, select the page
   under **Screen → Page to display**. Selecting a result saves the assignment automatically.
   In the CMS card under **Publish**, choose **Publish all on this SERVER**. The build includes
   the assigned pages for the whole SERVER. A provisioned PLAYER with no manual
   Start URL uses its CMS assignment automatically. The device tree shows
   **Hub → SERVER → PLAYER**. Expand the hub and SERVER to find the assigned
   PLAYER again later. The PLAYER uses its local network connection to the
   SERVER and does not need a CMS connection link of its own.
5. In the CMS, wait for **Playing**. Under **Screen**, compare **Active on SERVER**
   with the page and version under **On screen**. **Last contact** shows when the
   PLAYER was reachable. If playback is waiting, the PLAYER’s last reported
   page and version stay visible.
   Check **CMS delivery** and **Active content version** in SERVER Config
   and confirm the screen output. Recover a previous version under
   **Versions**. Verify an offline cold start before handover.

Use **PLAYERS → Check for PLAYERS** to pair a fluxo PLAYER. For a separate
kiosk browser, choose **PLAYERS → Add manually → Create PLAYER**. Assign and
publish a page, then copy **Manual kiosk setup → Kiosk URL** to the browser.

**Versions → Playback after Deliver** controls the signed **Deliver** command.
**Wait for Activate** keeps the current version playing until you choose
**Activate**. **Play after verification** switches once the SERVER has checked the
files. **Publish all** always requests playback after verification.

For terminal setup, use the connection line under **Terminal setup** with
`sudo fluxo-server cms-connect`. Open SERVER Config and PLAYER Config with
their own credentials.

## Test pairing in the local GUI

Use a local HTTPS CMS and a test SERVER with an empty CMS connection. The test
SERVER must be able to reach the CMS address and verify its HTTPS certificate.
For staging acceptance, create a separate CMS SERVER entry and use a test
appliance with an empty connection. Keep the existing SERVER entry with its
PLAYER assignments and versions available for the test. The pairing link
is issued before the first report of the new entry.

1. In **Signage → Devices**, choose **Add SERVER** in the overview or open the
   local hub and add the SERVER there. Give the test entry a distinct name.
   Choose **Get connection link → Copy connection link**.
2. Open **SERVER Config** for the test SERVER and sign in with the device PIN. Choose **Unlock admin settings** and enter the admin password.
   Paste the full link under **Connect to CMS** and submit it. The link can be used
   once within ten minutes. If it expires, choose **Get a new link** in the CMS.
3. When **SERVER Config** shows **Connected**, return to the CMS and choose
   **Check connection**. Under **Discovered PLAYERS**, choose **Add PLAYER** next
   to the test PLAYER. If the list is still empty, choose **Check for players**
   after the agent has reported.
4. Open **Choose a page** on the test PLAYER. Reaching **Page to display** verifies
   the connection and discovery. With a physical test PLAYER, choose a page,
   publish it, and check the PLAYER card under **Delivery status**.

Open **Latest events** or the SERVER's **Activity → Events** to
check the report. Verify a WAN disconnect and return while the PLAYER keeps
playing the active version. Use the signed release update procedure for an
already paired appliance. [SERVER and PLAYER updates](FERNWARTUNG.md#software-updates-over-the-maintenance-tunnel)

## Delivery and recovery

The appliance fetches content using outgoing verified HTTPS. It keeps
serving its last active version during a hub outage and after a restart.
Activation flushes the referenced local assets before committing the new
version pointer. An assigned PLAYER on the updated appliance listens for
content changes on a read-only Centrifugo stream served by the appliance's
HTTPS host. It checks the local version pointer on a notification or after
subscribing again. If the appliance disappears, the loaded page stays open
while the stream reconnects. A PLAYER starting during a complete appliance
outage and assets it has never loaded still require a reachable copy of the
content. Earlier appliances and already published PLAYER scripts can still
check the pointer once a minute. Publish again after updating the appliance
to include the current PLAYER script. The DEV PLAYER keeps its websocket
and checks the version after subscribing again. Use the local PLAYER settings
or the approved maintenance tools for playback commands on an appliance.

The current CMS hub stores the requested versions and unacknowledged
commands in the CMS database. The appliance's outgoing HTTPS reports check
that mailbox about every ten seconds. The Centrifugo wake-up for this link is
implemented for DEV SERVERS. The planned separate hub needs a transport and
authentication contract before it can wake appliances. A push implementation
should read the durable mailbox at startup, on connection recovery and on a
wake-up. Content files still transfer over authenticated HTTPS. Configured
external data sources with no notification interface still use their own
refresh interval.

See [Remote maintenance security](REMOTE-MAINTENANCE-SECURITY.md) for the
local approval flow and safeguards for direct screenshots, the timed demo
and supported Android display settings.

The appliance verifies the CMS manifest checksum and each asset before
activating a version. It keeps the active version and any delivery awaiting
activation. It retains only the files those versions reference, including files
shared with older versions. The CMS keeps the version history. **Roll back** in
**Signage → Devices → SERVER → Versions** downloads any missing files
and verifies the requested version before the appliance switches over. Playback
keeps running from the active version while the CMS is unreachable, and a queued
rollback resumes when it reconnects. Downloads are bounded by
the manifest size. Before activation the agent verifies file checksums and
repairs missing or damaged assets while the current version keeps playing. Old
partial downloads expire after a week. A delivery must leave the system
reserve free.
Before the first CMS activation, a manually published package remains
available. After activation, use the CMS to deliver or roll back.
For diagnostics run `systemctl status fluxo-cms-agent` or
`journalctl -u fluxo-cms-agent -n 50` over the maintenance tunnel.

## Separate DEV SERVER

The development setup runs on Debian 12 (SERVER R6S or a Debian VM). It
fetches its per-server content versions from the hub, switches to them in one
step and serves its PLAYERS. No PHP, no database.

Use a separate DEV host or VM in a restricted network for this
installation. The DEV Caddy listener serves HTTP on port 80. The
[fluxo SERVER installer](README.md) sets up the SERVER, including
its own Caddy configuration, HTTPS, WireGuard and the local PLAYER network.
Use the appliance connection described above on that device.

| Part | File | Runs as |
|---|---|---|
| Agent: report to the hub, fetch, check, switch, tell the PLAYERS, carry out commands | `agent/signage-agent.py` (Python 3, standard library) | `signage-agent.service`, user `signage` |
| Web SERVER for the PLAYERS: `/var/lib/signage/site`, `/connection/` → Centrifugo | `caddy/Caddyfile` | Debian package `caddy` |
| Centrifugo: commands to the PLAYERS, their presence and status | config written by `install.sh` | `signage-centrifugo.service`, user `signage` |

### Install the DEV stack

On the SERVER page in the CMS, open **Terminal setup**. Use the command under **Separate DEV SERVER**
on the DEV host as root, with this folder copied over.

```bash
bash install.sh --hub https://cms.example/signage/hub/v1/ --key '<server key from CMS>'
```

Use the final hub URL, including its correct path and scheme. The agent
sends the SERVER key to that URL and leaves it out of redirected requests.
`--insecure` is available on DEV. Once the hub has a trusted certificate,
run `bash install.sh --verify-tls` to restore validation. A second run
updates the agent and Centrifugo; the configs in `/etc/signage/` keep their
secrets. `--prefix DIR` installs below DIR without apt, users or systemd
(for a test).

DEV listens on `127.0.0.1` by default. To test a PLAYER on a separate
device, set `--bind` to the DEV SERVER's private address on the isolated
test LAN and open `http://<that-address>/player/?key=<player key>`. Use
the exact address so the browser origin matches the relay configuration.
For the HTTPS appliance, use its
published kiosk URL and trust the site CA. The optional Android app
uses the same HTTPS URL. Local playback runs in the browser in both
cases. This DEV agent provides the CMS delivery and browser command
features documented below.

## How a version arrives

1. In **Signage → Devices**, choose the SERVER and build a version from its
   PLAYERS. **Open** previews a specific version in the CMS. The hub stores
   immutable files under `var/signage/hub/servers/<server>/v<number>/`.
2. **Deliver** tells the agent to fetch the manifest and missing file
   hashes. The manifest assigns each file to the version that owns it.
   The agent verifies the file size and SHA-256 before marking the version
   as held. It retains older dependencies and keeps playing the active
   version while downloading.
3. **Activate** publishes `current.json` and sends a reload over Centrifugo.
   **Roll back** selects an older available version. A PLAYER that was not
   connected at that moment keeps its version until its next full load;
   PLAYERS do not ask for the active version. If the hub disconnects,
   local playback continues from the active files.
4. **Consolidate** makes a new complete version without relying on earlier
   folders. Use it for a self-contained SERVER import or before retiring
   the old version chain.

The Phase 7 agent requires manifest format 2. Keep any existing legacy
agent data and the previous working configuration until the new DEV
deployment has delivered and activated a verified format 2 version. The
agent leaves earlier layouts on disk. A format 1 version needs a fresh
CMS build for Phase 7 delivery.

A version with the client of the website (`client` in structure.json,
`.cursor/plans/signage-phase8.md`) shows its pages at their own addresses.
On *Activate* the agent (0.6) puts a copy of the loader at each of them
(`site/insel_02/jakob/index.html`), so a full load of any page starts the
PLAYER without a rule in the web SERVER, and removes those the new version
no longer has. The kiosk address stays `/player/?key=…`.

The DEV agent listens on `signage:agent` for wake-ups over Centrifugo
using an SSE connection. It reports immediately after a wake-up or after
processing a command. The CMS Centrifugo also serves this role for the DEV
daemon (`dev/dev-server-daemon.py`). Appliances currently use the authenticated
HTTPS mailbox described in [Delivery and recovery](#delivery-and-recovery).

```
/etc/signage/agent.json         hub and agent credentials
/etc/signage/centrifugo.json    loopback client and API configuration
/var/lib/signage/site/          active pointer, loaders and immutable version files,
                                <page address>/index.html (copies of the loader)
/var/lib/signage/addresses.json the page addresses that hold a loader
/var/lib/signage/manifests/     manifests for held versions
/var/lib/signage/incoming/      downloads in progress
```

Operation: `journalctl -u signage-agent -n 50`, `systemctl status signage-centrifugo caddy`.

## PLAYERS and commands

Each PLAYER (`player.js`) connects to Centrifugo through Caddy, without a
token, and

- subscribes to `signage:all` and `signage:player.<key>` — being subscribed
  to its own channel is what makes it *online* (presence);
- publishes `{url, error, time, screen}` to `signage:status.<key>` on each
  page and every minute (the channel keeps the last ones, 10 min);
- says `{key}` on `signage:hello`, also with a key the version does not
  know: the agent reports those as `unknown`, the CMS offers *Add as player*.

The agent puts presence and the last status of every PLAYER of the active
version into its report. It also listens on these channels (its SSE
connection, agent 0.7.0): a PLAYER that connects or is gone (`join`,
`leave` on `signage:player.<key>`), a status and a hello each make it
report at once. That needs `join_leave` and `force_push_join_leave` in the
namespace `signage` (`install.sh` sets both); without them a PLAYER that
comes or goes shows with the next round. A connection that ends without a
close is a leave 25 s later, when Centrifugo misses the answer to its ping.
The agent is subscribed to the channels of its PLAYERS itself: for
*online* it counts the clients that are not `signage-agent`. An active CMS
administrator can queue commands with a five-minute lifetime. The hub
delivers them with an ID and receives their result in the next report as
`done`. The agent writes the ID and an outcome of “unknown” to
`commands.json` before starting an action. If execution is interrupted,
the next report preserves that outcome for review.

| Command | Done by |
|---|---|
| `reload`, `identify`, `screenOff`, `screenOn` | published to `signage:player.<key>`, or to `signage:all` for all PLAYERS of the SERVER |
| `restart` | `sudo -n systemctl restart caddy signage-centrifugo` |
| `reboot` | `sudo -n systemctl reboot`, after reporting it |

`install.sh` writes `/etc/sudoers.d/signage-agent`, which allows the user
`signage` exactly these two `systemctl` calls. *Screen off* lays black over
the page (kept over reloads); switching the display off (HDMI-CEC) needs
something on the PLAYER itself (plan E4).

### Access and startup reports

Paired content-only appliances can include a single pending `denials` batch
in the authenticated HTTPS status request. The object contains an opaque
64-character lowercase hex `id` and 1–48 rows of UTC microseconds, service
(`wan`, `config`, `ssh`) and IP. The hub stores only the validated rows in
private per-server daily files, separately from device and activity records.
Only a matching `denialsAck` advances the persistent delivery position.
Older hubs ignore this optional field. See [retention and troubleshooting](BETRIEB.md#zugriff-im-cms).

The optional device field `integrity` reports `unchanged`, `changed` or
`unverified`. This is a local check against the installation baseline.
A privileged attacker could also alter the checker or its report.

## Disconnect and reconnect the same SERVER

With SERVER 0.1.64 and the matching CMS, keep the SERVER entry in Signage.
In SERVER Config choose **CMS connection → Disconnect from CMS** and confirm
with the SERVER Config password. This requires a reachable CMS. The CMS rotates
the key, invalidates pairing links and keeps the version history. Local playback
and factory authorizations remain. Temporary CMS maintenance ends.
If the response is lost, check the connection again and retry the disconnect.
Reload the same SERVER in Signage → Devices and get a new connection link.
Paste it into SERVER Config and verify a fresh report in the CMS.
Moving to another CMS or SERVER record requires a separate content migration.
Removing the CMS entry is not a disconnect procedure.
