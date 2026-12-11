<?php

declare(strict_types=1);

namespace Systopic\Signage\Preview;

use Systopic\Db\Scope;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Manifest;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Http\Send;
use Systopic\System\Auth\Session;

/**
 * Plays a version from `var/signage/hub/` in the browser of the CMS ("Open"
 * at a server in admin/signage/devices, plan §4):
 *
 *   <root>signage/preview/<server id>/<number>/player/?key=<player key>
 *
 * Below that path it answers like the server does at its root (plan
 * §12.3): `current.json` names version `<number>`, `player/` and
 * `index.html` are the loader of that version, `v<k>/<path>` is the file in
 * the folder of version k. Text files get their addresses moved below the
 * path (Readdress) — the version itself stays as the server plays it.
 * Editors and admins only. Videos are sent in parts (Range), so they can
 * seek. Versions of the old layout (before 2026-12-10) are one folder.
 */
final class Server
{
    public const PREFIX = 'signage/preview/';

    private const READDRESSED = ['html', 'json', 'css', 'js', 'svg'];

    /** Is this request (root-relative path) a preview? */
    public static function claims(string $path): bool
    {
        return str_starts_with(ltrim($path, '/'), self::PREFIX);
    }

    /** The address a version plays at. */
    public static function baseOf(int $serverId, int $number): string
    {
        return rtrim((string) \http::$root, '/') . '/' . self::PREFIX . "$serverId/$number/";
    }

    public static function handle(string $path): never
    {
        if (!preg_match('~^' . preg_quote(self::PREFIX, '~') . '(\d+)/(\d+)(/.*)?$~', ltrim($path, '/'), $m)) {
            Send::fail(404, 'Not found');
        }
        $serverId = (int) $m[1];
        $number = (int) $m[2];
        $rest = (string) ($m[3] ?? '');
        if (!Session::known() || !Session::hasOneRole('cmsAdmin', 'cmsEditor')) {
            Send::fail(403, 'Editors only');
        }
        $server = Devices::of(Scope::default())->server($serverId);
        $manifest = $server === null ? null : Builder::manifestOf($server, $number);
        if ($manifest === null) {
            Send::fail(404, "No version $number of server $serverId");
        }
        $base = self::baseOf($serverId, $number);
        if ($rest === '' || $rest === '/') {
            Send::clearOutput();
            $query = (string) ($_SERVER['QUERY_STRING'] ?? '');
            header('Location: ' . $base . 'player/' . ($query !== '' ? "?$query" : ''), true, 302);
            exit;
        }
        $relative = ltrim($rest, '/');
        if (str_ends_with($relative, '/')) {
            $relative .= 'index.html';
        }
        $serverDir = Builder::serverDir($server->folder);
        $structurePath = $manifest->isVersioned()
            ? ltrim($manifest->addressOf('structure.json') ?? '', '/')
            : 'structure.json';
        [$structureFile] = self::locate($manifest, $serverDir, $number, $structurePath);
        $structure = $structureFile === null ? null : json_decode((string) file_get_contents($structureFile), true);
        $urls = array_keys((array) ($structure['urls'] ?? []));

        if ($manifest->isVersioned()) {
            $readdress = new Readdress($base, Readdress::namesOf($serverDir, $urls, ['current.json', 'index.html', 'player']));
            if ($relative === 'current.json') {
                Send::text($readdress->json((string) json_encode($manifest->current(), JSON_UNESCAPED_SLASHES)), 'application/json');
            }
        } else {
            $dir = Builder::dirOf($server, $number);
            $readdress = new Readdress($base, Readdress::namesOf($dir, $urls));
        }
        [$file, $inVersion] = self::locate($manifest, $serverDir, $number, $relative);
        if ($file === null) {
            Send::fail(404, 'Not in this version');
        }

        $extension = strtolower(pathinfo($file, PATHINFO_EXTENSION));
        // the player's own files stay as they are: they work out their addresses themselves
        if (in_array($extension, self::READDRESSED, true) && !str_starts_with($inVersion, 'player/') && $inVersion !== 'index.html') {
            $content = (string) file_get_contents($file);
            Send::text($extension === 'json' ? $readdress->json($content) : $readdress->text($content), Send::typeOf($file));
        }
        Send::file($file, Send::typeOf($file), 'private, no-store');
    }

    /**
     * The file a path below the preview names: the loader of the version
     * (`index.html`, `player/…`) or `v<k>/<path>` from the folder of k.
     *
     * @return array{0: ?string, 1: string} file, its path within its version
     */
    private static function locate(Manifest $manifest, string $serverDir, int $number, string $relative): array
    {
        foreach (array_unique([$relative, rawurldecode($relative)]) as $candidate) {
            $asset = $candidate;
            $folder = $number;
            if ($manifest->isVersioned()) {
                if (preg_match('~^v([1-9]\d*)/(.+)$~D', $candidate, $parts)) {
                    $folder = (int) $parts[1];
                    $asset = $parts[2];
                } elseif ($asset === 'index.html' || str_starts_with($asset, 'player/')) {
                    $folder = $manifest->folderOf($asset);
                } else {
                    continue;
                }
                if ($folder === null || $manifest->folderOf($asset) !== $folder) {
                    continue;
                }
            } elseif (!isset($manifest->files[$asset])) {
                continue;
            }

            $file = self::fileIn("$serverDir/v$folder", $asset);
            if ($file !== null) {
                return [$file, $asset];
            }
        }
        return [null, $relative];
    }

    /** Check the real path so a symlink cannot leave the version's directory. */
    private static function fileIn(string $dir, string $relative): ?string
    {
        if (is_link($dir) || str_contains($relative, "\0")
            || in_array('..', explode('/', str_replace('\\', '/', $relative)), true)) {
            return null;
        }
        $root = realpath($dir);
        $file = realpath("$dir/$relative");
        return $root !== false && $file !== false && str_starts_with($file, $root . DIRECTORY_SEPARATOR)
            && is_file($file) ? $file : null;
    }
}
