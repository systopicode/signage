# CMS content delivery

## Set up a Fluxo appliance before shipping

1. Set up the NanoPi and verify maintenance SSH and the [site status
   page](FERNWARTUNG.md#open-the-status-page-over-wireguard).
2. In your HTTPS CMS, open **Signage → Devices → your server → Setup**.
   Copy the single line under **Fluxo Server connection**.
3. On the NanoPi, run `sudo fluxo-server cms-connect`. Paste that line
   and press Enter. The installer checks the CMS certificate, the hub
   address and the server key. The key stays out of shell history and
   is stored for the restricted delivery service.
4. In the CMS, assign a page to the Player. Choose **Build** and preview
   the result using **Open**. Choose **Deliver**. Once the version appears
   as held, choose **Activate**. Open the Player’s kiosk URL to see it.
   Assign at least one Player before building. Players still awaiting
   an assignment display a notice and the assigned Players can play.
5. On `/status`, check **CMS delivery** and **Active content version**. A
   running service can still be waiting for its first activation. Verify
   the selected version on the Player screen. Make a second test version. Confirm that
   **Deliver** leaves playback alone, **Activate** switches the page and
   **Roll back** restores it. Check playback with the hub offline.

The appliance fetches content using outgoing verified HTTPS. It keeps
serving its last active version during a hub outage. Players poll for a
new active version once a minute. CMS remote commands and authenticated
Android fleet telemetry remain outside this delivery mode. Use the
local Player settings or the approved maintenance tools. The separate
DEV relay below supports browser commands for development.

The appliance keeps enough verified content for its active version, a
pending delivery and its previous held version. Downloads are bounded by
the manifest size. Before activation the agent verifies file checksums and
repairs missing or damaged assets while the current version keeps playing. Old
partial downloads expire after a week. A delivery must leave the system
reserve free.
Before the first CMS activation, a manually published package remains
available. After activation, use the CMS to deliver or roll back.
For diagnostics run `systemctl status fluxo-cms-agent` or
`journalctl -u fluxo-cms-agent -n 50` over the maintenance tunnel.

## Separate DEV server

The development setup runs on Debian 12 (NanoPi R6S or a Debian VM). It
fetches its per-server content versions from the hub, switches to them in one
step and serves its players. No PHP, no database.

Use a separate DEV host or VM in a restricted network for this
installation. The DEV Caddy listener serves HTTP on port 80. The
[fluxo SERVER installer](README.md) sets up the NanoPi R3S-LTS, including
its own Caddy configuration, HTTPS, WireGuard and the local player network.
Use the appliance connection described above on that device.

| Part | File | Runs as |
|---|---|---|
| Agent: report to the hub, fetch, check, switch, tell the players, carry out commands | `agent/signage-agent.py` (Python 3, standard library) | `signage-agent.service`, user `signage` |
| Web server for the players: `/var/lib/signage/site`, `/connection/` → Centrifugo | `caddy/Caddyfile` | Debian package `caddy` |
| Centrifugo: commands to the players, their presence and status | config written by `install.sh` | `signage-centrifugo.service`, user `signage` |

### Install the DEV stack

In the CMS: Signage → Devices → the server → *Setup* shows the line with its
hub address and key. On the server, as root, with this folder copied over:

```bash
bash install.sh --hub https://cms.example/signage/hub/v1/ --key '<server key from CMS>'
```

Use the final hub URL, including its correct path and scheme. The agent
sends the server key to that URL and leaves it out of redirected requests.
`--insecure` is available on DEV. Once the hub has a trusted certificate,
run `bash install.sh --verify-tls` to restore validation. A second run
updates the agent and Centrifugo; the configs in `/etc/signage/` keep their
secrets. `--prefix DIR` installs below DIR without apt, users or systemd
(for a test).

DEV listens on `127.0.0.1` by default. To test a Player on a separate
device, set `--bind` to the DEV server's private address on the isolated
test LAN and open `http://<that-address>/player/?key=<player key>`. Use
the exact address so the browser origin matches the relay configuration.
For the HTTPS appliance, use its
published kiosk URL and trust the site CA. The optional Android app
uses the same HTTPS URL. Local playback runs in the browser in both
cases. This DEV agent provides the CMS delivery and browser command
features documented below.

## How a version arrives

1. In **Signage → Devices**, choose the server and build a version from its
   Players. **Open** previews a specific version in the CMS. The hub stores
   immutable files under `var/signage/hub/servers/<server>/v<number>/`.
2. **Deliver** tells the agent to fetch the manifest and missing file
   hashes. The manifest assigns each file to the version that owns it.
   The agent verifies the file size and SHA-256 before marking the version
   as held. It retains older dependencies and keeps playing the active
   version while downloading.
3. **Activate** publishes `current.json` and sends a reload over Centrifugo.
   **Roll back** selects an older available version. A Player that misses
   the reload checks the active pointer when the socket reconnects and
   periodically while it plays. If the hub disconnects, local playback
   continues from the active files.
4. **Consolidate** makes a new complete version without relying on earlier
   folders. Use it for a self-contained NanoPi import or before retiring
   the old version chain.

The Phase 7 agent requires manifest format 2. Keep any existing legacy
agent data and the previous working configuration until the new DEV
deployment has delivered and activated a verified format 2 version. The
agent leaves earlier layouts on disk. A format 1 version needs a fresh
CMS build for Phase 7 delivery.

```
/etc/signage/agent.json         hub and agent credentials
/etc/signage/centrifugo.json    loopback client and API configuration
/var/lib/signage/site/          active pointer, loaders and immutable version files
/var/lib/signage/manifests/     manifests for held versions
/var/lib/signage/incoming/      downloads in progress
```

Operation: `journalctl -u signage-agent -n 50`, `systemctl status signage-centrifugo caddy`.

## Players and commands

Each player (`player.js`) connects to Centrifugo through Caddy, without a
token, and

- subscribes to `signage:all` and `signage:player.<key>` — being subscribed
  to its own channel is what makes it *online* (presence);
- publishes `{url, error, time, screen}` to `signage:status.<key>` on each
  page and every minute (the channel keeps the last ones, 10 min);
- says `{key}` on `signage:hello`, also with a key the version does not
  know: the agent reports those as `unknown`, the CMS offers *Add as player*.

The agent puts presence and the last status of every player of the active
version into its report. Commands come with the answer of the hub, each
with an id, and go back as `done` with the next report; the agent keeps
what it carried out in `commands.json` and never does one twice.

| Command | Done by |
|---|---|
| `reload`, `identify`, `screenOff`, `screenOn` | published to `signage:player.<key>`, or to `signage:all` for all players of the server |
| `restart` | `sudo -n systemctl restart caddy signage-centrifugo` |
| `reboot` | `sudo -n systemctl reboot`, after reporting it |

`install.sh` writes `/etc/sudoers.d/signage-agent`, which allows the user
`signage` exactly these two `systemctl` calls. *Screen off* lays black over
the page (kept over reloads); switching the display off (HDMI-CEC) needs
something on the player itself (plan E4).

## Not here yet

- The network: WAN port to the customer (outgoing only), LAN port with its
  own subnet and DHCP for the players.
- WireGuard to a hub of type `server` (Lars).
