# CMS content delivery

## Set up a Fluxo appliance before shipping

1. Set up the NanoPi and verify [Server Config](FERNWARTUNG.md#open-server-config-over-wireguard).
2. In your HTTPS CMS, open **Signage → Devices**. Choose **Add server** in
   the overview to use this CMS as the hub, or open a hub and add the server
   there. Name the server, choose **Get connection link**, then **Copy connection link**.
3. Sign in to **Server Config** on that appliance. Paste the link under
   **Connect to CMS** and submit it. The link can be used once within ten
   minutes. Return to the CMS and choose **Check connection** after the
   appliance confirms the connection.
4. Connect an office-provisioned Android Player to the isolated Player LAN.
   On the server's CMS page, choose **Add player** under **Discovered players**.
   Choose **Choose a page** next to the newly added player, select the page
   from **Page to play**, and choose **Publish to players**. The build includes
   the assigned pages for the whole server. A provisioned Player with no manual
   Start URL uses its CMS assignment automatically. The device tree shows
   **Hub → Server → Player**. Expand the hub and server to find the assigned
   player again later.
5. In the CMS, wait for **Playing**. Under **Screen**, compare **Active on server**
   with the page and version under **On screen**. **Last contact** shows when the
   player was reachable. If playback is waiting, the player’s last reported
   page and version stay visible.
   Check **CMS delivery** and **Active content version** in Server Config
   and confirm the screen output. Recover a previous version under
   **Advanced → Versions**. Verify an offline cold start before handover.

A Player with an existing manual Start URL keeps it. For older APKs or
unmanaged kiosk browsers, use **Advanced → Manual setup → Add player manually**
on the server page, then open **Advanced → Manual kiosk setup** on the Player
page for its **Kiosk URL**. Older server builds can connect with
`sudo fluxo-server cms-connect` using the connection line under
**Advanced → Manual setup → Connect a server using the terminal**. Open Server
Config and Player Config with their own credentials.

## Test pairing in the local GUI

Use a local HTTPS CMS and a test server with an empty CMS connection. The test
server must be able to reach the CMS address and verify its HTTPS certificate.

1. In **Signage → Devices**, choose **Add server** in the overview or open the
   local hub and add the server there. Give the test entry a distinct name.
   Choose **Get connection link → Copy connection link**.
2. Open **Server Config** for the test server and sign in with its web password.
   Paste the full link under **Connect to CMS** and submit it. The link can be used
   once within ten minutes. If it expires, choose **Get a new link** in the CMS.
3. When **Server Config** shows **Connected**, return to the CMS and choose
   **Check connection**. Under **Discovered players**, choose **Add player** next
   to the test player. If the list is still empty, choose **Check for players**
   after the agent has reported.
4. Open **Choose a page** on the test player. Reaching **Page to play** verifies
   the connection and discovery. With a physical test player, choose a page,
   publish it, and confirm the page and version under **Screen → On screen**.

## Delivery and recovery

The appliance fetches content using outgoing verified HTTPS. It keeps
serving its last active version during a hub outage and after a restart.
Activation flushes the referenced local assets before committing the new
version pointer. An assigned Player on
the appliance checks its local version pointer every minute and reopens its
assigned page after activation or rollback. The DEV Player uses its
websocket and checks the version once after subscribing again so that a
missed activation is recovered. Use the local Player settings or the
approved maintenance tools for playback commands on an appliance. The separate
DEV relay below supports browser commands for development.

The appliance verifies the CMS manifest checksum and each asset before
activating a version. It keeps enough verified content for its active version, a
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

On the server page in the CMS, open **Advanced → Manual setup → Connect a
server using the terminal**. Use the command under **Separate DEV server**
on the DEV host as root, with this folder copied over.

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
   **Roll back** selects an older available version. A Player that was not
   connected at that moment keeps its version until its next full load;
   Players do not ask for the active version. If the hub disconnects,
   local playback continues from the active files.
4. **Consolidate** makes a new complete version without relying on earlier
   folders. Use it for a self-contained NanoPi import or before retiring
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
player without a rule in the web server, and removes those the new version
no longer has. The kiosk address stays `/player/?key=…`.

The agent does not have to wait for its next report: it listens on
`signage:agent` of its Centrifugo (unidirectional SSE, a token it signs
with `client.token.hmac_secret_key`, both set by `install.sh`). A *poke*
there makes it report at once; after it carried something out it reports
at once too. The hub sends the poke over the VPN (with the VPN, plan §10;
until then the 10 s round). On the DEV machine the Centrifugo of the CMS
plays both parts (`dev/dev-server-daemon.py`).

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
version into its report. It also listens on these channels (its SSE
connection, agent 0.7.0): a player that connects or is gone (`join`,
`leave` on `signage:player.<key>`), a status and a hello each make it
report at once. That needs `join_leave` and `force_push_join_leave` in the
namespace `signage` (`install.sh` sets both); without them a player that
comes or goes shows with the next round. A connection that ends without a
close is a leave 25 s later, when Centrifugo misses the answer to its ping.
The agent is subscribed to the channels of its players itself: for
*online* it counts the clients that are not `signage-agent`. Commands come with the answer of the hub, each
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
