# CMS delivery agent · DEV

The development setup runs on Debian 12 (NanoPi R6S or a Debian VM). It
fetches the versions of its package from the hub, switches to them in one
step and serves its players. No PHP, no database.

Use a separate DEV host or VM in a restricted network for this
installation. The DEV Caddy listener serves HTTP on port 80. The
[fluxo SERVER installer](README.md) sets up the NanoPi R3S-LTS, including
its own Caddy configuration, HTTPS, WireGuard and the local player network.
The CMS delivery agent still needs integration with that installation.

| Part | File | Runs as |
|---|---|---|
| Agent: report to the hub, fetch, check, switch, tell the players, carry out commands | `agent/signage-agent.py` (Python 3, standard library) | `signage-agent.service`, user `signage` |
| Web server for the players: `/var/lib/signage/current`, `/connection/` → Centrifugo | `caddy/Caddyfile` | Debian package `caddy` |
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
2. *Deliver vN* (CMS, Packages): it fetches the manifest and every file it
   does not hold yet, by sha256, into `store/` — an interrupted file
   continues where it stopped. Each file is checked; then `versions/N` is
   built from hard links and its structure checked (every page has its
   layer, every player its page). Only then it counts as held.
3. *Activate vN* (CMS, Devices, or at once with auto-activate): `current`
   is replaced by a symlink to `versions/N` in one rename, and the players
   get `reload` on `signage:all`.
4. *Roll back*: the same to the newest held version below the active one.
   The agent keeps the active version, the wanted ones and one to go back
   to; the store keeps only their files.

Without the hub the players play on; the agent reports the error once it
is back.

```
/etc/signage/agent.json         hub, key, data, insecure, centrifugo api + key
/etc/signage/centrifugo.json    127.0.0.1:8000 (players via Caddy), API 127.0.0.1:8001
/var/lib/signage/store/         every file once, by sha256
/var/lib/signage/versions/<n>/  complete, checked versions
/var/lib/signage/current        -> versions/<n>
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
