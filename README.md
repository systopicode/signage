# systopic/signage

Fluxo Signage: public screens, touch terminals and presentation walls fed
from Fluxo CMS. Editors maintain the content as pages; the pages the players
of a server show are exported as a versioned, immutable package and delivered
through a hub (WireGuard) to that on-site server, which runs without PHP or a
database and serves its players.

Status: early. The concept is in [.cursor/plans/signage.plan.md](.cursor/plans/signage.plan.md),
the current state and how to use it in [.cursor/docs/signage.md](.cursor/docs/signage.md)
(both German). Available so far:

- Admin panel **Signage** (`panels/admin/015_signage/`): an overview of
  what needs a look and the latest events (`overview/`, also a dashboard
  widget), hubs, servers and players as a tree with the versions of each
  server (`devices/`); tables `signage_*` in `src/Tables/`.
- Status and commands: servers report their players (online, page shown,
  errors); *Reboot*, *Restart services*, and for players *Identify*,
  *Reload*, *Screen off/on* go out with the hub's answer and over
  Centrifugo; everything lands in the events.
- Export (`src/Export/`): *Build* renders the page of each player of a
  server, the pages below it and (per player) the pages they link to, and
  writes a version to `var/signage/hub/servers/<server>/v<number>/` (layers,
  structure, manifest, `changes.txt`, and only the files that are new: a
  version addresses every file in the folder of the version that brought
  it, `/v<k>/<path>`), with the player from `public/player/`.
  *Consolidate* puts the content of the latest version into a new one with
  every file in its own folder; older versions can then be removed. Which
  files and pages a page uses is recorded while it renders
  (`systopic/system` `Http\Sources`, `src/Export/Recording.php`).
  `bin/build.php` does the same from the command line. *Open* plays a
  version in the browser of the CMS (`signage/preview/<server id>/<number>/`,
  `src/Preview/`).
- Delivery to the servers: *Deliver*, *Activate*, *Roll back* in the panel;
  the CMS answers the hub protocol v1 for hubs of type `local`
  (`signage/hub/v1/`, `src/Hub/Endpoint.php`).
- [server/](server/README.md): what runs on a server — the agent, Caddy,
  Centrifugo and `install.sh` for Debian 12.
- `bin/import-hotfolder.php` — takes a legacy hotfolder (`4x2A_Title.pdf`,
  `Welcome.txt`, `config.txt`, `screensaver_*`) over into a site as pages
  and media.

```bash
cd <project>
php vendor/systopic/signage/bin/import-hotfolder.php <hotfolder> <site> [--dry]
php vendor/systopic/signage/bin/build.php <server id or name> <site url>

# play a version locally
php -S 127.0.0.1:8090 -t var/signage/hub/servers/<server>/v<number>
# → http://127.0.0.1:8090/player/?key=<player key>
```

Requires PHP 8.4, `ext-imagick`, [systopic/system](https://github.com/systopicode/system),
[systopic/db](https://github.com/systopicode/db) and [systopic/cms](https://github.com/systopicode/cms).

© 2026 systopic GmbH, see [LICENSE](LICENSE).
