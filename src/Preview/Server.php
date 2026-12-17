<?php

declare(strict_types=1);

namespace Systopic\Signage\Preview;

use Systopic\Db\Scope;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Manifest;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Http\Send;
use Systopic\System\Auth\Session;

/** The CMS opens a version on the dedicated preview origin. The preview
 * origin serves only that version's manifest assets through a signed link.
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

    public static function available(): bool
    {
        return Access::load()?->isSeparateFrom((string) \http::$siteUrl) ?? false;
    }

    public static function handle(string $path): never
    {
        $previewHost = Access::isPreviewHost();
        if ($previewHost) {
            self::isolateResponse();
        }
        $method = (string) ($_SERVER['REQUEST_METHOD'] ?? 'GET');
        if ($method !== 'GET' && $method !== 'HEAD') {
            header('Allow: GET, HEAD');
            Send::fail(405, 'Method not allowed');
        }
        if (!preg_match('~^' . preg_quote(self::PREFIX, '~')
            . '([1-9][0-9]{0,17})/([1-9][0-9]{0,17})(/.*)?$~D', ltrim($path, '/'), $parts)) {
            Send::fail(404, 'Not found');
        }
        $serverId = (int) $parts[1];
        $number = (int) $parts[2];
        $rest = $parts[3] ?? '';
        $base = self::baseOf($serverId, $number);
        $access = Access::load();
        if (!$previewHost) {
            self::openFromCms($access, $base, $rest, $serverId, $number);
        }
        if ($access === null || !preg_match('~^/([^/]+)(/.*)?$~D', $rest, $preview)) {
            Send::fail(403, 'Invalid content link');
        }
        if (str_starts_with($preview[1], 'live.')) {
            $target = Devices::of(Scope::default())->server($serverId);
            $ancestor = $target ? \Systopic\Signage\Hub\Standalone::frameOrigin($target, $number, $base, $preview[1]) : null;
            if (!$ancestor) Send::fail(403, 'Playback link revoked');
            header_remove('X-Frame-Options');
            self::isolateResponse($ancestor);
        } elseif (!$access->accepts($base, $preview[1], time())) {
            Send::fail(403, 'Preview link is invalid or expired. Open it again from the CMS.');
        }
        $base .= $preview[1] . '/';
        $rest = $preview[2] ?? '';
        $server = $target ?? Devices::of(Scope::default())->server($serverId);
        $manifest = $server === null ? null : Builder::manifestOf($server, $number);
        if ($manifest === null) {
            Send::fail(404, 'No such preview version');
        }
        if ($rest === '' || $rest === '/') {
            self::redirect($base . 'player/');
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

    private static function openFromCms(?Access $access, string $base, string $rest, int $serverId, int $number): never
    {
        if (!in_array($rest, ['', '/', '/player', '/player/', '/player/index.html'], true)) {
            Send::fail(404, 'Preview assets are served on the preview host.');
        }
        if (!Session::known() || !Session::hasOneRole('cmsAdmin', 'cmsEditor')) {
            Send::fail(403, 'Editors only');
        }
        if ($access === null || !$access->isSeparateFrom((string) \http::$siteUrl)) {
            Send::fail(503, 'Configure a separate HTTPS origin for previews.');
        }
        $server = Devices::of(Scope::default())->server($serverId);
        if ($server === null || Builder::manifestOf($server, $number) === null) {
            Send::fail(404, 'No such preview version');
        }
        self::redirect($access->link($base, time()));
    }

    private static function redirect(string $target): never
    {
        $player = $_GET['key'] ?? null;
        if (is_string($player) && preg_match('~^[A-Za-z0-9_-]{4,64}$~D', $player)) {
            $target .= '?key=' . rawurlencode($player);
        }
        Send::clearOutput();
        header('Cache-Control: no-store');
        header('Referrer-Policy: no-referrer');
        header('Location: ' . $target, true, 302);
        exit;
    }

    private static function isolateResponse(string $ancestor = "'none'"): void
    {
        header_remove('Set-Cookie');
        header_remove('Access-Control-Allow-Origin');
        header_remove('Access-Control-Allow-Credentials');
        header('Referrer-Policy: no-referrer');
        header('X-Robots-Tag: noindex, nofollow');
        header('Cross-Origin-Opener-Policy: same-origin');
        header('Cross-Origin-Resource-Policy: same-origin');
        header('Origin-Agent-Cluster: ?1');
        // Published pages can use their bundled scripts. External requests,
        // embedding, workers and form submissions are unavailable in preview.
        header("Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; "
            . "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob: data:; "
            . "font-src 'self' data:; connect-src 'self'; frame-src 'none'; frame-ancestors $ancestor; "
            . "object-src 'none'; worker-src 'none'; base-uri 'none'; form-action 'none'");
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
