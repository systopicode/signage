# systopic/signage

Fluxo Signage: public screens, touch terminals and presentation walls as
sites of Fluxo CMS. Editors maintain the content as pages; an approved state
is exported as a versioned static HTML5 package and transferred to an
on-site signage server that runs without PHP or a database.

Status: early. The concept is in [.cursor/plans/signage.plan.md](.cursor/plans/signage.plan.md),
the current state and how to use it in [.cursor/docs/signage.md](.cursor/docs/signage.md)
(both German). Available so far:

- `bin/import-hotfolder.php` — takes a legacy hotfolder (`4x2A_Title.pdf`,
  `Welcome.txt`, `config.txt`, `screensaver_*`) over into a site as pages
  and media.
- `bin/publish-local.php` — places a finished export into a private, versioned
  directory on the CMS host.
- [`server/`](server/README.md) — Fluxo Server installer and operations
  guide for the NanoPi R3S-LTS.
- [`player/`](player/README.md) — Android project and test APK for the Fluxo Player.

```bash
cd <project>
php vendor/systopic/signage/bin/import-hotfolder.php <hotfolder> <site> [--dry]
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
