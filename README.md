# systopic/signage

Fluxo Signage: public screens, touch terminals and presentation walls fed
from Fluxo CMS. Editors maintain the content as pages; the pages the players
of a server show are exported as a versioned, immutable package. The
on-site server (NanoPi) verifies and activates it, then serves it to its
local players without PHP or a database. WireGuard provides a separate
path for remote maintenance. Automated CMS delivery through a hub is
currently available on the development setup.

Playback runs in a regular browser. Open the published HTTPS kiosk URL on
the player device to show the page assigned in the CMS. The optional
Android app opens the same URL and adds guided setup, PIN-protected
settings and managed kiosk features on supported devices.

The [implementation status and operating notes](.cursor/docs/signage.md)
and [design plan](.cursor/plans/signage.plan.md) are in German.
The package includes the following components.

- Admin panel **Signage** (`panels/admin/015_signage/`): an overview of
  what needs a look and the latest events (`overview/`, also a dashboard
  widget), hubs, servers and players as a tree with the versions of each
  server (`devices/`); tables `signage_*` in `src/Tables/`.
- Status and commands on DEV: servers report their players (online, page
  shown, errors); *Reboot*, *Restart services*, and for players *Identify*,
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
- Delivery on DEV: *Deliver*, *Activate*, *Roll back* in the panel;
  the CMS answers the hub protocol v1 for hubs of type `local`
  (`signage/hub/v1/`, `src/Hub/Endpoint.php`). The NanoPi appliance
  verifies and activates a locally transferred CMS export with
  `fluxo-server publish --cms-export`.
- [CMS delivery agent](server/CMS-AGENT.md) — Debian development setup
  for CMS deliveries, the browser player and the hub protocol.
- `bin/import-hotfolder.php` — takes a legacy hotfolder (`4x2A_Title.pdf`,
  `Welcome.txt`, `config.txt`, `screensaver_*`) over into a site as pages
  and media.
- `bin/publish-local.php` — places a finished export into a private, versioned
  directory on the CMS host.
- [fluxo SERVER](server/README.md) — Debian 13 installer and operations
  guide for the NanoPi R3S-LTS.
- [fluxo PLAYER](player/README.md) — Android project and signed APK download.

```bash
cd <project>
php vendor/systopic/signage/bin/import-hotfolder.php <hotfolder> <site> [--dry]
php vendor/systopic/signage/bin/build.php <server id or name> <site url>

# play a version locally
php -S 127.0.0.1:8090 -t var/signage/hub/servers/<server>/v<number>
# → http://127.0.0.1:8090/player/?key=<player key>
```

## Local publishing on Plesk

In **Websites & Domains → Hosting Settings**, confirm the actual document root.
Create a separate publishing directory under the subscription home. Run the
command as the subscription user, using the PHP CLI for PHP 8.4 or newer and a
completed export directory that will stay unchanged during the copy.

```bash
mkdir -m 750 "$HOME/fluxo-signage-exports"
php vendor/systopic/signage/bin/publish-local.php \
  "$EXPORT_DIR" hzd 2026-12-08.1 "$HOME/fluxo-signage-exports" "$DOCUMENT_ROOT"
```

The command prints the completed directory, e.g.
`fluxo-signage-exports/hzd/2026-12-08.1`. It publishes the version directory
only after copying all files. Repeating the command with the same files succeeds
again. Changed files require a new version. Release readers should select the
finished version directories and skip dot-prefixed staging and lock entries.
The output is the input for independent approval and signing. Serve only the
approved copy from the package service.

Requires PHP 8.4, `ext-imagick`, [systopic/system](https://github.com/systopicode/system),
[systopic/db](https://github.com/systopicode/db) and [systopic/cms](https://github.com/systopicode/cms).

© 2026 systopic GmbH, see [LICENSE](LICENSE).
