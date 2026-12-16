# systopic/signage

Fluxo Signage: public screens, touch terminals and presentation walls fed
from Fluxo CMS. The CMS builds an immutable content version for each server
from its assigned Players. The Debian 13 SERVER appliance fetches and verifies
these versions over HTTPS. Its active version remains available without the
CMS or Internet. WireGuard provides remote maintenance.

Playback runs in a regular browser. Open the published HTTPS kiosk URL on
the player device to show the page assigned in the CMS. The optional
Android app opens the same URL and adds guided setup, PIN-protected
settings and managed kiosk features on supported devices. The next PLAYER test
uses Armbian Ubuntu 26.04 ARM64. Its DEB provides a graphics preview.
Full CMS pairing and offline playback for Linux are still in development.
Follow the [office setup and handover checklist](EINRICHTUNG.md) for all three devices.
Use [Fluxo einrichten.command](Fluxo%20einrichten.command) in the prepared
Mac test folder to choose the [PLAYER preview](player/r1/EINRICHTUNG.md),
an Android device with an existing OS, or the SERVER server. The PLAYER
and Android options require the separately distributed installation files.

The [implementation status and operating notes](.cursor/docs/signage.md)
and [design plan](.cursor/plans/signage.plan.md) are in German.
The package includes the following components.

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
  version in the browser on the isolated preview host (`signage/preview/<server id>/<number>/`,
  `src/Preview/`).
- *Publish all on this server* builds and queues the assigned content for all the
  players of the selected server. *Deliver*, *Activate* and *Roll back*
  remain available under *Advanced → Versions*. These actions use the
  CMS hub protocol (`signage/hub/v1/`, `src/Hub/Endpoint.php`). For a manual
  delivery to an appliance without active CMS content, use
  `fluxo-server publish --cms-export` with a complete export.
- [Connect the appliance to the CMS](server/CMS-AGENT.md) and follow the
  delivery and offline acceptance steps. The same guide covers separate DEV servers.
- `bin/import-hotfolder.php` — takes a legacy hotfolder (`4x2A_Title.pdf`,
  `Welcome.txt`, `config.txt`, `screensaver_*`) over into a site as pages
  and media.
- `bin/publish-local.php` — places a finished export into a private, versioned
  directory on the CMS host.
- [fluxo SERVER](server/README.md) — Debian 13 installer and operations
  guide for the SERVER.
- [fluxo PLAYER](player/README.md) — Android build and signed APK download,
  [Debian roadmap](player/R1-PLAN.md) and [PLAYER test results](player/r1/README.md).

```bash
cd <project>
php vendor/systopic/signage/bin/import-hotfolder.php <hotfolder> <site> [--dry]
php vendor/systopic/signage/bin/build.php <server id or name> <site url>

```

Use **Open** on the version in the CMS to preview it. To deliver and activate
the version on a paired server, follow the [CMS delivery guide](server/CMS-AGENT.md).
The CMS and System checkouts
must include `Sources::page()` and `Http\Sources` respectively.
The CMS build renders project pages with PHP CLI using the site's web address
as request context. It does not need to connect back to the site's HTTP listener.
Set `SIGNAGE_PHP_CLI` if the matching CLI binary is installed separately.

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

## Isolated CMS preview

Configure a dedicated HTTPS host on a different registered domain from the
CMS, such as `preview.example.net` for `cms.example.org`. Use a host whose
last two DNS labels differ from the CMS host. This conservative check
avoids sharing a cookie domain without relying on a public suffix list.

1. In the PHP environment for this project, set `SIGNAGE_PREVIEW_ORIGIN`
   to the preview origin, without a path. Set `SIGNAGE_PREVIEW_SIGNING_KEY`
   to a unique 32-byte key encoded as 64 hex characters. Generate it with
   `openssl rand -hex 32`. Keep the key in the deployment secrets.
2. Configure the preview virtual host with the
   [Caddy example](server/caddy/preview.Caddyfile). Point it to the same
   CMS project behind a private backend listener that accepts the preview
   hostname. Preserve the request's Host header. Allow only the preview
   path and strip request cookies and Authorization plus response cookies
   and CORS headers. Include the project path in the proxy rule if the CMS
   uses a subdirectory. Configure HTTPS on the preview host and keep the
   private backend listener off the Internet.
3. Open a built version under **Signage → Devices → Server → Advanced → Versions → Preview**. The
   CMS checks your role and redirects to a signed link for that version.
   Links expire after 30 minutes. Open the version again from the CMS to
   renew access. Treat preview URLs as credentials and keep them out of
   public tickets, analytics and access logs, including proxy logs.
4. Verify that the preview host cannot reach CMS login or administration,
   that requests without a signed link fail, and that the CMS host
   redirects previews without serving their content. Packaged scripts,
   styles, media and page navigation work in the preview. The preview
   blocks requests to external origins, frames, workers and forms.

With no isolated origin and signing key, the CMS leaves the **Open**
links unavailable. A live Player uses the site's regular kiosk URL.

### Signage in Pages

A monitor icon marks pages assigned directly to a Player. In **Pages →
Publishing**, the Signage section groups those Players by Server and shows
the last reported version and playback state. CMS administrators with edit
access can publish a released page from here. Confirming publishes **all
assigned pages for all Players on the selected Server**. Other Servers are
unaffected. Use the regular page controls to change visibility or dates.
