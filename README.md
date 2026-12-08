# systopic/signage

Fluxo Signage: public screens, touch terminals and presentation walls fed
from Fluxo CMS. Editors maintain the content as pages; a subtree is exported
as a versioned, immutable package and delivered through a hub (WireGuard) to
an on-site server that runs without PHP or a database and serves its players.

Status: early. The concept is in [.cursor/plans/signage.plan.md](.cursor/plans/signage.plan.md),
the current state and how to use it in [.cursor/docs/signage.md](.cursor/docs/signage.md)
(both German). Available so far:

- Admin panel **Signage** (`panels/admin/015_signage/`): an overview of
  what needs a look and the latest events (`overview/`, also a dashboard
  widget), hubs, servers and players as a tree (`devices/`), packages and
  their versions (`packages/`); tables `signage_*` in `src/Tables/`.
- Status and commands: servers report their players (online, page shown,
  errors); *Reboot*, *Restart services*, and for players *Identify*,
  *Reload*, *Screen off/on* go out with the hub's answer and over
  Centrifugo; everything lands in the events.
- Export (`src/Export/`): *Build* renders the pages of a package and writes
  a version to `var/signage/<package>/<number>/` (layers, structure, files,
  manifest; unchanged files shared through `var/signage/store/`), with the
  player from `public/player/`. `bin/build.php` does the same from the
  command line. *Open* plays a version in the browser of the CMS
  (`signage/preview/<package>/<number>/`, `src/Preview/`).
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
php vendor/systopic/signage/bin/build.php <package id> <site url>

# play a version locally
php -S 127.0.0.1:8090 -t var/signage/<package>/<number>
# → http://127.0.0.1:8090/player/?key=<player key>
```

Requires PHP 8.4, `ext-imagick`, [systopic/system](https://github.com/systopicode/system),
[systopic/db](https://github.com/systopicode/db) and [systopic/cms](https://github.com/systopicode/cms).

© 2026 systopic GmbH, see [LICENSE](LICENSE).
