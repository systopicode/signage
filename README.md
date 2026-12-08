# systopic/signage

Fluxo Signage: public screens, touch terminals and presentation walls fed
from Fluxo CMS. Editors maintain the content as pages; a subtree is exported
as a versioned, immutable package and delivered through a hub (WireGuard) to
an on-site server that runs without PHP or a database and serves its players.

Status: early. The concept is in [.cursor/plans/signage.plan.md](.cursor/plans/signage.plan.md),
the current state and how to use it in [.cursor/docs/signage.md](.cursor/docs/signage.md)
(both German). Available so far:

- Admin panel **Signage** (`panels/admin/015_signage/`): hubs, servers and
  players as a tree (`devices/`), packages and their versions (`packages/`);
  tables `signage_*` in `src/Tables/`.
- `bin/import-hotfolder.php` — takes a legacy hotfolder (`4x2A_Title.pdf`,
  `Welcome.txt`, `config.txt`, `screensaver_*`) over into a site as pages
  and media.

```bash
cd <project>
php vendor/systopic/signage/bin/import-hotfolder.php <hotfolder> <site> [--dry]
```

Requires PHP 8.4, `ext-imagick`, [systopic/system](https://github.com/systopicode/system),
[systopic/db](https://github.com/systopicode/db) and [systopic/cms](https://github.com/systopicode/cms).

© 2026 systopic GmbH, see [LICENSE](LICENSE).
