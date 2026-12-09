<?php

declare(strict_types=1);

namespace Systopic\Signage\Preview;

use Systopic\Signage\Export\Builder;
use Systopic\Signage\Http\Send;
use Systopic\System\Auth\Session;

/**
 * Plays a version from `var/signage/` in the browser of the CMS ("Open" in
 * admin/signage/packages, plan §4):
 *
 *   <root>signage/preview/<package>/<number>/player/?key=<player key>
 *
 * Serves the files of the version; text files with their addresses moved
 * below that path (Readdress) — the version itself stays as the server
 * plays it, at the root of its host. Editors and admins only. Videos are
 * sent in parts (Range), so they can seek.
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
    public static function baseOf(int $packageId, int $number): string
    {
        return rtrim((string) \http::$root, '/') . '/' . self::PREFIX . "$packageId/$number/";
    }

    public static function handle(string $path): never
    {
        if (!preg_match('~^' . preg_quote(self::PREFIX, '~') . '(\d+)/(\d+)(/.*)?$~', ltrim($path, '/'), $m)) {
            Send::fail(404, 'Not found');
        }
        $packageId = (int) $m[1];
        $number = (int) $m[2];
        $rest = (string) ($m[3] ?? '');
        if (!Session::known() || !Session::hasOneRole('cmsAdmin', 'cmsEditor')) {
            Send::fail(403, 'Editors only');
        }
        $dir = Builder::dirOf(Builder::workDir(), $packageId, $number);
        if (!is_dir($dir)) {
            Send::fail(404, "No version $number of package $packageId");
        }
        $base = self::baseOf($packageId, $number);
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
        $file = self::fileIn($dir, $relative);
        if ($file === null) {
            Send::fail(404, 'Not in this version');
        }

        $extension = strtolower(pathinfo($file, PATHINFO_EXTENSION));
        if (in_array($extension, self::READDRESSED, true) && !str_starts_with($relative, 'player/')) {
            $structure = json_decode((string) @file_get_contents("$dir/structure.json"), true);
            $readdress = new Readdress($base, Readdress::namesOf($dir, array_keys((array) ($structure['urls'] ?? []))));
            $content = (string) file_get_contents($file);
            Send::text($extension === 'json' ? $readdress->json($content) : $readdress->text($content), Send::typeOf($file));
        }
        // a version never changes
        Send::file($file, Send::typeOf($file), 'private, max-age=86400');
    }

    /** The file of the version a path names — as sent or decoded; never outside. */
    private static function fileIn(string $dir, string $relative): ?string
    {
        foreach (array_unique([$relative, rawurldecode($relative)]) as $candidate) {
            if (in_array('..', explode('/', str_replace('\\', '/', $candidate)), true)) {
                return null;
            }
            $file = "$dir/$candidate";
            if (is_file($file)) {
                return $file;
            }
        }
        return null;
    }
}
