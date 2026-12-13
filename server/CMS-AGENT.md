# CMS delivery agent · DEV

The development setup runs on Debian 12 (NanoPi R6S or a Debian VM). It
fetches its versions from the hub, switches to them in one
step and serves its players. No PHP, no database.

Use a separate DEV host or VM in a restricted network for this
installation. The DEV Caddy listener serves HTTP on port 80. The
[fluxo SERVER installer](README.md) sets up the NanoPi R3S-LTS, including
its own Caddy configuration, HTTPS, WireGuard and the local player network.
The CMS delivery agent still needs integration with that installation.

| Part | File | Runs as |
|---|---|---|
| Agent: report to the hub, fetch, check, switch, tell the players, carry out commands | `agent/signage-agent.py` (Python 3, standard library) | `signage-agent.service`, user `signage` |
| Web server for the players: `/var/lib/signage/site`, `/connection/` → Centrifugo | `caddy/Caddyfile` | Debian package `caddy` |
| Centrifugo: commands to the players, their presence and status | config written by `install.sh` | `signage-centrifugo.service`, user `signage` |

## Install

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

On the DEV network, open `http://<server>/player/?key=<player key>` in
the browser on the player device. For the HTTPS appliance, use its
published kiosk URL and trust the site CA. The optional Android app
uses the same HTTPS URL. Local playback runs in the browser in both
cases. This DEV agent provides the CMS delivery and browser command
features documented below.

## How a version arrives

1. The agent reports every 10 s (`POST status`, hub protocol v1, see
   `src/Hub/Endpoint.php`) and gets back what it is to do.
2. *Deliver vN* (CMS, Devices → the server): it fetches the manifest and
   every file it does not hold yet, by sha256 (an interrupted file
   continues where it stopped), checks each and puts it where the manifest
   says: `site/v<k>/<path>`, in the folder of the version that brought it.
   A file that did not change since an older version stays in that
   version's folder and is not fetched again. Then the structure is
   checked (every page has its layer, every player its page) and the
   manifest kept as `manifests/vN.json`. Only then the version counts as held.
3. *Activate vN* (CMS, Devices, or at once with auto-activate): the agent
   copies the loaders of vN to `site/index.html` and
   `site/player/index.html`, writes `site/current.json` (where the
   structure and `player.js` of vN lie) in one rename, and the players get
   `reload` on `signage:all`.
4. *Roll back*: the same to the newest held version below the active one.
   The agent keeps the active version, the wanted ones and one to go back
   to, and removes every file below `site/v<k>/` none of them needs.

A version with the client of the website (`client` in structure.json,
`.cursor/plans/signage-phase8.md`) shows its pages at their own addresses.
On *Activate* the agent (0.6) puts a copy of the loader at each of them
(`site/insel_02/jakob/index.html`), so a full load of any page starts the
player without a rule in the web server, and removes those the new version
no longer has. The kiosk address stays `/player/?key=…`.

No store, no links: each file lies once. Versions built before 2026-12-10
(manifest format 1) are not taken — build again in the CMS. An agent
before 0.4 left `store/`, `versions/` and `current`; 0.4 removes them on
start, the hub delivers again.

The agent does not have to wait for its next report: it listens on
`signage:agent` of its Centrifugo (unidirectional SSE, a token it signs
with `client.token.hmac_secret_key`, both set by `install.sh`). A *poke*
there makes it report at once; after it carried something out it reports
at once too. The hub sends the poke over the VPN (with the VPN, plan §10;
until then the 10 s round). On the DEV machine the Centrifugo of the CMS
plays both parts (`dev/dev-server-daemon.py`).

Without the hub the players play on; the agent reports the error once it
is back.

```
/etc/signage/agent.json         hub, key, data, insecure, centrifugo api + key
/etc/signage/centrifugo.json    127.0.0.1:8000 (players via Caddy), API 127.0.0.1:8001
/var/lib/signage/site/          served at /: v<k>/… (never change, cached),
                                current.json, index.html, player/index.html,
                                <page address>/index.html (copies of the loader)
/var/lib/signage/addresses.json the page addresses that hold a loader
/var/lib/signage/manifests/     v<n>.json: the versions it holds
/var/lib/signage/incoming/      files being fetched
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
