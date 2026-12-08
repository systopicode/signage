<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use DateTimeImmutable;
use RuntimeException;
use Systopic\Db\Scope;
use Systopic\Db\Type\BigInt;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\Packages\Packages;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Packages\Model as Package;
use Systopic\Signage\Tables\Versions\Model as Version;
use Systopic\System\Tables\Users\Model as User;

/**
 * Builds a version of a package (plan §3):
 *
 *     var/signage/<package id>/<number>/
 *       manifest.json        every file with sha256 and size
 *       structure.json       pages, addresses, players, assets
 *       layers/<node>.json   per page: title, body class, body
 *       index.html, player/  the player (loader)
 *       css/ js/ var/ …      the files the pages use, at their paths below public/
 *
 * Each page is rendered by the site itself, over HTTP and without a
 * session: what a visitor sees is what the version holds — unpublished
 * pages answer 404 and stay out. Addresses are moved to the version root
 * `/` (Rebase). A build with the same content as the latest version is
 * dropped.
 */
final class Builder
{
    /** @var list<string> what happened, for the editor */
    public array $notes = [];

    private Rebase $rebase;
    private Store $store;

    public function __construct(
        private readonly Scope $scope,
        /** `var/signage/` of the project */
        private readonly string $workDir,
        /** `public/` of the project */
        private readonly string $publicDir,
        /** the application root, e.g. `/projects/x/public/` */
        string $root,
        /** the same, absolute: where the pages are fetched from */
        private readonly string $siteUrl,
    ) {
        $this->rebase = new Rebase($root, $siteUrl);
        $this->store = new Store(rtrim($workDir, '/\\') . '/store');
    }

    /** `var/signage/` of the project, as a native path with forward slashes. */
    public static function workDir(): string
    {
        return self::native((string) \fs::$projectRoot) . '/var/signage';
    }

    /** A builder for this project; the pages are fetched from `$siteUrl`, its path is the application root. */
    public static function forProject(Scope $scope, string $siteUrl): self
    {
        $siteUrl = rtrim($siteUrl, '/') . '/';
        $root = rtrim((string) (parse_url($siteUrl, PHP_URL_PATH) ?: '/'), '/') . '/';
        return new self($scope, self::workDir(), self::native((string) \fs::$siteRoot), $root, $siteUrl);
    }

    /** `/V/www/x/` (the system's own form) to `V:/www/x`. */
    private static function native(string $path): string
    {
        return rtrim(str_replace('\\', '/', \fs::toNative($path)), '/');
    }

    /** The folder of a version. */
    public static function dirOf(string $workDir, int $packageId, int $number): string
    {
        return rtrim($workDir, '/\\') . "/$packageId/$number";
    }

    /** @return Version|null null: nothing changed since the latest version */
    public function build(Package $package, ?int $userId): ?Version
    {
        @set_time_limit(0);
        $pages = PageChoice::of($this->scope);
        $source = $package->relationId('node');
        $nodes = array_values(array_filter(array_keys($pages->pages), static fn(int $node): bool => $pages->isWithin($node, $source)));
        if ($nodes === []) {
            throw new RuntimeException('The package has no pages.');
        }

        $packageDir = rtrim($this->workDir, '/\\') . '/' . (int) $package->id;
        $temp = "$packageDir/.build-" . bin2hex(random_bytes(4));
        Store::ensureDir($temp);
        try {
            $manifest = new Manifest();
            $structure = $this->writePages($package, $nodes, $pages, $temp, $manifest);
            $this->writePlayer($temp, $manifest);
            $this->writeJson($temp, 'structure.json', $structure, $manifest);
            $this->store->save();

            $latest = Packages::of($this->scope)->latest($package);
            $hash = $manifest->contentHash();
            if ($latest !== null && $latest->manifestHash === $hash) {
                self::remove($temp);
                $this->notes[] = 'Nothing changed since v' . (int) $latest->number . '.';
                return null;
            }

            $version = new Version();
            $version->package = $package;
            $version->number = (int) ($latest?->number ?? 0) + 1;
            $version->manifestHash = $hash;
            $version->files = count($manifest->files);
            $version->size = new BigInt($manifest->size());
            $version->created = new DateTimeImmutable();
            $version->createdBy = $userId !== null && $userId > 0 ? User::withId($userId) : null;

            $manifest->meta = [
                'package' => ['id' => (int) $package->id, 'name' => (string) $package->name],
                'version' => $version->number,
                'created' => $version->created->format(DATE_ATOM),
                'contentHash' => $hash,
            ];
            file_put_contents("$temp/manifest.json", $manifest->toJson());

            $dir = self::dirOf($this->workDir, (int) $package->id, $version->number);
            if (is_dir($dir)) {
                self::remove($dir);   // left over from a build that was not recorded
            }
            if (!rename($temp, $dir)) {
                throw new RuntimeException("Cannot move the build to $dir");
            }
            $this->scope->save($version);
            return $version;
        } catch (\Throwable $e) {
            self::remove($temp);
            throw $e;
        }
    }

    /**
     * Renders every page, writes its layer, places the files it uses.
     *
     * @param list<int> $nodes
     * @return array<string, mixed> structure.json
     */
    private function writePages(Package $package, array $nodes, PageChoice $pages, string $dir, Manifest $manifest): array
    {
        $structure = ['package' => ['id' => (int) $package->id, 'name' => (string) $package->name], 'start' => null, 'pages' => [], 'urls' => [], 'players' => [], 'assets' => ['css' => [], 'js' => [], 'meta' => []]];
        $files = [];
        foreach ($nodes as $node) {
            $url = PageChoice::link($this->scope, $node);
            if ($url === null) {
                $this->notes[] = 'No address: ' . $pages->label($node);
                continue;
            }
            [$status, $html] = $this->fetch($url);
            if ($status !== 200) {
                $this->notes[] = "Left out ($status): " . $pages->label($node) . " $url";
                continue;
            }
            $layer = Layer::fromHtml($node, $url, $html, $this->rebase);
            $this->writeJson($dir, "layers/$node.json", $layer->toArray(), $manifest);
            $structure['pages'][$node] = ['url' => $url, 'title' => $layer->title, 'parent' => $pages->pages[$node]['parent'] ?: null, 'layer' => "layers/$node.json"];
            $structure['urls'][$url] = $node;
            $structure['start'] ??= $url;
            foreach (['css', 'js', 'meta'] as $kind) {
                foreach ($layer->$kind as $item) {
                    if (!in_array($item, $structure['assets'][$kind], true)) {
                        $structure['assets'][$kind][] = $item;
                    }
                }
            }
            foreach ($this->rebase->paths($html) as $path) {
                $files[$path] = true;
            }
        }
        if ($structure['pages'] === []) {
            throw new RuntimeException('No page of the package could be rendered.');
        }
        $this->placeFiles(array_keys($files), $dir, $manifest);
        $structure['players'] = $this->players($package, $structure['urls'], $pages);
        return $structure;
    }

    /**
     * The players of the servers that play this package.
     *
     * @param array<string, int> $urls
     * @return array<string, array<string, mixed>> key => player
     */
    private function players(Package $package, array $urls, PageChoice $pages): array
    {
        $out = [];
        $devices = Devices::of($this->scope);
        $byNode = array_flip($urls);
        foreach ($devices->serversWithPackage((int) $package->id) as $server) {
            foreach ($devices->playersOf($server) as $player) {
                $node = $player->relationId('node');
                $url = $node !== null ? ($byNode[$node] ?? null) : null;
                if ($node !== null && $url === null) {
                    $this->notes[] = "Player {$player->name}: its page " . $pages->label($node) . ' is not in the version.';
                }
                $out[(string) $player->key] = [
                    'name' => (string) $player->name,
                    'server' => (string) $server->name,
                    'node' => $url !== null ? $node : null,
                    'url' => $url,
                    'width' => (int) $player->width,
                    'height' => (int) $player->height,
                    'orientation' => (string) $player->orientation,
                    'input' => (string) $player->input,
                ];
            }
        }
        ksort($out, SORT_STRING);
        return $out;
    }

    /**
     * Places the files of public/ the pages use, and what their stylesheets
     * use (fonts, images), at the same paths.
     *
     * @param list<string> $paths below public/
     */
    private function placeFiles(array $paths, string $dir, Manifest $manifest): void
    {
        $public = rtrim($this->publicDir, '/\\');
        $queue = $paths;
        $done = [];
        while ($queue !== []) {
            $path = ltrim(str_replace('\\', '/', (string) array_shift($queue)), '/');
            if (isset($done[$path]) || str_contains($path, '..') || str_ends_with($path, '.php')) {
                continue;
            }
            $done[$path] = true;
            $file = "$public/$path";
            $temp = null;
            if (!is_file($file) && str_starts_with($path, 'var/formats/') && !preg_match('~\s~', $path)) {
                // image formats are made on the first request: ask the site for them
                [$status, $body] = $this->fetch(implode('/', array_map('rawurlencode', explode('/', $path))));
                clearstatcache(true, $file);
                if ($status !== 200) {
                    $this->notes[] = "Missing ($status): $path";
                    continue;
                }
                if (!is_file($file)) {
                    $temp = $file = (string) tempnam(sys_get_temp_dir(), 'sig');
                    file_put_contents($temp, $body);
                }
            }
            if (!is_file($file)) {
                continue;
            }
            $hash = $this->store->place($file, "$dir/$path");
            $manifest->add($path, $hash, (int) filesize($file));
            if (str_ends_with(strtolower($path), '.css')) {
                foreach (self::cssReferences((string) file_get_contents($file), dirname($path)) as $ref) {
                    $queue[] = $ref;
                }
            }
            if ($temp !== null) {
                @unlink($temp);
            }
        }
    }

    /**
     * The local files a stylesheet refers to, as paths below public/.
     *
     * @return list<string>
     */
    public static function cssReferences(string $css, string $base): array
    {
        $out = [];
        preg_match_all('~url\(\s*([\'"]?)([^\'")]+)\1\s*\)|@import\s+([\'"])([^\'"]+)\3~i', $css, $matches, PREG_SET_ORDER);
        foreach ($matches as $match) {
            $ref = trim($match[2] !== '' ? $match[2] : ($match[4] ?? ''));
            $ref = preg_replace('~[?#].*$~', '', $ref) ?? $ref;
            if ($ref === '' || preg_match('~^(data:|[a-z]+:|//|/|#)~i', $ref)) {
                continue;
            }
            $parts = [];
            foreach (explode('/', ($base === '.' ? '' : $base . '/') . $ref) as $part) {
                if ($part === '..') {
                    array_pop($parts);
                } elseif ($part !== '' && $part !== '.') {
                    $parts[] = $part;
                }
            }
            $out[] = rawurldecode(implode('/', $parts));
        }
        return $out;
    }

    /** The player: index.html at the root and under player/, its script. */
    private function writePlayer(string $dir, Manifest $manifest): void
    {
        $player = dirname(__DIR__, 2) . '/public/player';
        foreach (['index.html' => 'index.html', 'player/index.html' => 'index.html', 'player/player.js' => 'player.js'] as $target => $source) {
            $content = (string) file_get_contents("$player/$source");
            if ($target === 'index.html') {
                // the same page one folder up: the script stays in player/
                $content = str_replace('src="player.js"', 'src="player/player.js"', $content);
            }
            $this->writeFile($dir, $target, $content, $manifest);
        }
    }

    private function writeJson(string $dir, string $path, array $data, Manifest $manifest): void
    {
        $this->writeFile($dir, $path, (string) json_encode($data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE), $manifest);
    }

    private function writeFile(string $dir, string $path, string $content, Manifest $manifest): void
    {
        Store::ensureDir(dirname("$dir/$path"));
        if (file_put_contents("$dir/$path", $content) === false) {
            throw new RuntimeException("Cannot write $path");
        }
        $manifest->add($path, hash('sha256', $content), strlen($content));
    }

    /**
     * A redirect to the same path is followed (http → https: the site URL
     * of a CLI request or behind a proxy); one to another path is not — a
     * page that forwards elsewhere is left out, not exported under its URL.
     *
     * @return array{0: int, 1: string} status, body
     */
    private function fetch(string $url): array
    {
        $address = rtrim($this->siteUrl, '/') . '/' . ltrim($url, '/');
        $curl = curl_init($address);
        curl_setopt_array($curl, [
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_FOLLOWLOCATION => true,
            CURLOPT_MAXREDIRS => 3,
            CURLOPT_TIMEOUT => 120,
            // the site renders project scripts only for a browser
            CURLOPT_USERAGENT => 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36 FluxoSignage/1',
            // the CMS asks itself, often on a local certificate
            CURLOPT_SSL_VERIFYPEER => false,
            CURLOPT_SSL_VERIFYHOST => 0,
        ]);
        $body = curl_exec($curl);
        $status = (int) curl_getinfo($curl, CURLINFO_RESPONSE_CODE);
        $error = curl_error($curl);
        if ($body === false) {
            throw new RuntimeException("Cannot fetch $url: $error");
        }
        $landed = (string) curl_getinfo($curl, CURLINFO_EFFECTIVE_URL);
        if (parse_url($landed, PHP_URL_PATH) !== parse_url($address, PHP_URL_PATH)) {
            return [302, ''];
        }
        return [$status, (string) $body];
    }

    public static function remove(string $dir): void
    {
        if (!is_dir($dir)) {
            return;
        }
        $items = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($dir, \FilesystemIterator::SKIP_DOTS), \RecursiveIteratorIterator::CHILD_FIRST);
        foreach ($items as $item) {
            $item->isDir() && !$item->isLink() ? @rmdir($item->getPathname()) : @unlink($item->getPathname());
        }
        @rmdir($dir);
    }
}
