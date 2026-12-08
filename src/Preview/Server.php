<?php

declare(strict_types=1);

namespace Systopic\Signage\Preview;

use Systopic\Signage\Export\Builder;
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

    private const TYPES = [
        'html' => 'text/html', 'json' => 'application/json', 'css' => 'text/css', 'js' => 'text/javascript',
        'svg' => 'image/svg+xml', 'txt' => 'text/plain',
        'webp' => 'image/webp', 'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'png' => 'image/png', 'gif' => 'image/gif', 'avif' => 'image/avif', 'ico' => 'image/x-icon',
        'mp4' => 'video/mp4', 'webm' => 'video/webm', 'mov' => 'video/quicktime', 'mp3' => 'audio/mpeg', 'm4a' => 'audio/mp4', 'wav' => 'audio/wav',
        'woff2' => 'font/woff2', 'woff' => 'font/woff', 'ttf' => 'font/ttf', 'otf' => 'font/otf', 'pdf' => 'application/pdf',
    ];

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
            self::fail(404, 'Not found');
        }
        $packageId = (int) $m[1];
        $number = (int) $m[2];
        $rest = (string) ($m[3] ?? '');
        if (!Session::known() || !Session::hasOneRole('cmsAdmin', 'cmsEditor')) {
            self::fail(403, 'Editors only');
        }
        $dir = Builder::dirOf(Builder::workDir(), $packageId, $number);
        if (!is_dir($dir)) {
            self::fail(404, "No version $number of package $packageId");
        }
        $base = self::baseOf($packageId, $number);
        if ($rest === '' || $rest === '/') {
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
            self::fail(404, 'Not in this version');
        }

        self::clearOutput();
        $extension = strtolower(pathinfo($file, PATHINFO_EXTENSION));
        $type = self::TYPES[$extension] ?? 'application/octet-stream';
        if (in_array($extension, self::READDRESSED, true) && !str_starts_with($relative, 'player/')) {
            self::sendText($file, $extension, $type, $dir, $base);
        }
        self::sendFile($file, $type);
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

    private static function sendText(string $file, string $extension, string $type, string $dir, string $base): never
    {
        $structure = json_decode((string) @file_get_contents("$dir/structure.json"), true);
        $readdress = new Readdress($base, Readdress::namesOf($dir, array_keys((array) ($structure['urls'] ?? []))));
        $content = (string) file_get_contents($file);
        $content = $extension === 'json' ? $readdress->json($content) : $readdress->text($content);
        header("Content-Type: $type; charset=utf-8");
        header('Content-Length: ' . strlen($content));
        header('Cache-Control: no-store');
        echo $content;
        exit;
    }

    /** A file as it is, in parts when asked (Range). */
    private static function sendFile(string $file, string $type): never
    {
        set_time_limit(0);
        $size = (int) filesize($file);
        $from = 0;
        $to = $size - 1;
        if (preg_match('~^bytes=(\d*)-(\d*)$~', (string) ($_SERVER['HTTP_RANGE'] ?? ''), $range) && ($range[1] !== '' || $range[2] !== '')) {
            $from = $range[1] === '' ? max(0, $size - (int) $range[2]) : (int) $range[1];
            $to = $range[1] !== '' && $range[2] !== '' ? min((int) $range[2], $size - 1) : $size - 1;
            if ($from > $to) {
                http_response_code(416);
                header("Content-Range: bytes */$size");
                exit;
            }
            http_response_code(206);
            header("Content-Range: bytes $from-$to/$size");
        }
        header("Content-Type: $type");
        header('Content-Length: ' . ($to - $from + 1));
        header('Accept-Ranges: bytes');
        // a version never changes
        header('Cache-Control: private, max-age=86400');
        $handle = fopen($file, 'rb');
        fseek($handle, $from);
        for ($left = $to - $from + 1; $left > 0 && !connection_aborted(); $left -= strlen($part)) {
            $part = (string) fread($handle, min(8 * 1024 * 1024, $left));
            if ($part === '') {
                break;
            }
            echo $part;
            flush();
        }
        fclose($handle);
        exit;
    }

    /** Nothing of the debug tool or a buffer in front of the file. */
    private static function clearOutput(): void
    {
        foreach (['systopic\debug\sysdebug', 'sysdebug'] as $class) {
            if (class_exists($class, false) && $class::$debug !== null) {
                $class::$debug->erase(true);
            }
        }
        while (ob_get_level() > 0) {
            ob_end_clean();
        }
    }

    private static function fail(int $status, string $text): never
    {
        self::clearOutput();
        http_response_code($status);
        header('Content-Type: text/plain; charset=utf-8');
        header('Cache-Control: no-store');
        echo $text;
        exit;
    }
}
