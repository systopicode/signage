<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use DateTimeImmutable;
use RuntimeException;
use Systopic\Db\Scope;
use Systopic\Db\Type\BigInt;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Versions\Model as Version;
use Systopic\System\Auth\Identity;
use Systopic\System\Queries\MediaNodes\MediaNodes;
use Systopic\System\Tables\Users\Model as User;

/**
 * Builds a version for a server (plan §3, §12):
 *
 *     var/signage/hub/
 *       hashes.json                         sha256 of the files of public/, by size and time
 *       servers/<server>/v<n>/              what came new with version n, at its path:
 *         manifest.json        every file of the version with sha256, size and `v`,
 *                              the folder it lies in (format 2)
 *         structure.json       pages, addresses, players, assets
 *         layers/<node>.json   per page: title, body class, body
 *         index.html, player/  the player (loader and script)
 *         css/ js/ var/ …      the files the pages use, at their paths below public/
 *         changes.txt          what changed against the version before (hub only)
 *         source.json          the pages as the site rendered them (hub only):
 *                              what Consolidate builds from
 *
 * A version addresses a file in the folder it lies in: `/v7/css/a.css`. A
 * file that did not change since the version before stays in its folder,
 * so a version folder holds only what is new — no store, no links
 * (plan §12.3, E11). Consolidate copies every file of the latest version
 * into a new one; after that the older versions can be removed (Cleanup).
 *
 * What goes in comes from the players of the server: the page of each, the
 * pages below it and - unless the player stays below its page - every page
 * they link to, again and again. Each page is rendered by the site itself,
 * over HTTP and without a session: what a visitor sees is what the version
 * holds — unpublished pages answer 404 and stay out. While it renders, the
 * page records which files and pages the system made addresses for
 * (Recording); what its HTML holds besides is taken too and reported as
 * hand-written when it is a medium. A build with the same content as the
 * latest version is dropped.
 */
final class Builder
{
    /** @var list<string> what happened, for the editor */
    public array $notes = [];

    private Rebase $rebase;
    private Files $hashes;

    /** @var array<int, array{layer: Layer, links: list<int>}|null> node => rendered page, null: left out */
    private array $rendered = [];

    /** @var array<string, true> files recorded by the pages */
    private array $recorded = [];

    /** @var array<string, string> family prefix => one of its files */
    private array $families = [];

    /** @var array<string, string> hand-written medium => label of the page */
    private array $handWritten = [];

    /** @var list<string> files fetched from the site that are not in public/ */
    private array $temporary = [];

    private int $unrecorded = 0;
    private ?array $visitorAcls = null;
    private array $readableMedia = [];

    /**
     * What the pages load of the client of the website (Client::recipe()),
     * gathered over the pages; false: one page gave none, the version is
     * written without it (the player swaps the body, as before phase 8).
     *
     * @var array{settings: array<string, mixed>, bodyId: string, scripts: array<string, true>, lazy: array<string, array<string, mixed>>}|false|null
     */
    private array|false|null $client = null;

    /** @var array<string, string> path in the version => file: the scripts of the client outside public/ */
    private array $clientFiles = [];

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
    }

    /** `var/signage/` of the project, as a native path with forward slashes. */
    public static function workDir(): string
    {
        return self::native((string) \fs::$projectRoot) . '/var/signage';
    }

    /** `var/signage/hub/`: what this CMS holds as a hub. */
    public static function hubDir(?string $workDir = null): string
    {
        return rtrim($workDir ?? self::workDir(), '/\\') . '/hub';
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

    /** The folder of the versions of a server. */
    public static function serverDir(string $folder, ?string $workDir = null): string
    {
        return self::hubDir($workDir) . "/servers/$folder";
    }

    /** The folder of a version: what came new with it, its manifest. */
    public static function dirOf(Server $server, int $number, ?string $workDir = null): string
    {
        return self::serverDir($server->folder, $workDir) . "/v$number";
    }

    /** The manifest of a version, null when its folder is gone. */
    public static function manifestOf(Server $server, int $number, ?string $workDir = null): ?Manifest
    {
        return Manifest::load(self::dirOf($server, $number, $workDir) . '/manifest.json');
    }

    /** Where a file of a version lies on the hub. */
    public static function fileOf(Server $server, Manifest $manifest, string $path, ?string $workDir = null): ?string
    {
        $v = $manifest->folderOf($path);
        return $v === null ? null : self::dirOf($server, $v, $workDir) . "/$path";
    }

    /** The server was renamed: its versions move along. */
    public static function renameServer(string $from, string $to): void
    {
        $old = self::serverDir($from);
        $new = self::serverDir($to);
        if ($from !== $to && is_dir($old) && !file_exists($new)) {
            @rename($old, $new);
        }
    }

    /** @return Version|null null: nothing changed since the latest version */
    public function build(Server $server, ?int $userId): ?Version
    {
        @set_time_limit(0);
        return Files::exclusively(self::hubDir($this->workDir), fn() => $this->buildVersion($server, $userId));
    }

    private function buildVersion(Server $server, ?int $userId): ?Version
    {
        $pages = PageChoice::of($this->scope);
        $players = array_values(array_filter(Devices::of($this->scope)->playersOf($server), static fn(Player $p): bool => isset($pages->pages[(int) $p->relationId('node')])));
        if ($players === []) {
            throw new RuntimeException('No player of this server has a page.');
        }
        $latest = Versions::fresh($this->scope)->latest($server);
        $number = (int) ($latest?->number ?? 0) + 1;
        $before = $latest === null ? null : self::manifestOf($server, (int) $latest->number, $this->workDir);
        if ($latest !== null && !$before?->isVersioned()) {
            $this->notes[] = 'v' . (int) $latest->number . ' has the old layout: every file goes into v' . $number . ' (a consolidated version).';
        }

        try {
            $this->hashes = new Files(self::hubDir($this->workDir) . '/hashes.json');
            [$source, $groups] = $this->renderPages($server, $players, $pages);
            $files = $this->collectFiles(array_keys($source['files']), $groups);
            unset($source['files']);
            foreach ($this->clientFiles as $path => $file) {
                $files[$path] = ['file' => $file, 'sha256' => $this->hashes->hash($file), 'size' => (int) filesize($file)];
            }
            if ($this->clientFiles !== []) {
                // one folder for all of them: the client names them by one root each (settings.sysRoot)
                $groups[] = array_keys($this->clientFiles);
            }
            $this->hashes->save();
            $source['families'] = $this->families;
            $folders = Folders::plan($number, array_map(static fn(array $f): string => $f['sha256'], $files), $groups, $this->families, $before);
            return $this->write($server, $number, $source, $files, $folders, $before?->isVersioned() ? $before : null, $latest, $userId, true, $before);
        } finally {
            foreach ($this->temporary as $file) {
                @unlink($file);
            }
        }
    }

    /**
     * A new version with the content of the latest, every file in its own
     * folder — no rendering. Afterwards the older versions hold nothing the
     * newest needs and can be removed.
     */
    public function consolidate(Server $server, ?int $userId): Version
    {
        @set_time_limit(0);
        return Files::exclusively(self::hubDir($this->workDir), fn() => $this->consolidateVersion($server, $userId));
    }

    private function consolidateVersion(Server $server, ?int $userId): Version
    {
        $latest = Versions::fresh($this->scope)->latest($server);
        $manifest = $latest === null ? null : self::manifestOf($server, (int) $latest->number, $this->workDir);
        $source = $latest === null ? null : json_decode((string) @file_get_contents(self::dirOf($server, (int) $latest->number, $this->workDir) . '/source.json'), true);
        if ($manifest === null || !$manifest->isVersioned() || !is_array($source)) {
            throw new RuntimeException('Only a version built since 2026-12-10 can be consolidated: build first.');
        }
        $number = (int) $latest->number + 1;
        $files = [];
        foreach ($manifest->files as $path => $file) {
            if ($path === 'structure.json' || str_starts_with($path, 'layers/') || str_starts_with($path, 'pages/')) {
                continue;   // written again: they carry the addresses
            }
            $at = self::fileOf($server, $manifest, $path, $this->workDir);
            if ($at === null || !is_file($at)) {
                throw new RuntimeException("v{$latest->number} misses $path on the hub.");
            }
            $files[$path] = ['file' => $at, 'sha256' => $file['sha256'], 'size' => (int) $file['size']];
        }
        $folders = Folders::all($number, array_keys($files));
        foreach ((array) ($source['families'] ?? []) as $prefix => $member) {
            $folders->addFamily((string) $prefix, $number);
        }
        $version = $this->write($server, $number, $source, $files, $folders, null, $latest, $userId, false, $manifest);
        if ($version === null) {
            throw new RuntimeException('Nothing to consolidate.');
        }
        return $version;
    }

    /**
     * Writes version `$number`: the files whose folder it is, the layers and
     * the structure with every address in its folder, the manifest.
     *
     * @param array<string, mixed> $source structure, layers (as the site rendered them), families
     * @param array<string, array{file: string, sha256: string, size: int}> $files path => where it is now
     * @param ?Manifest $reuse the version before: unchanged layers, structure and player stay where they are
     * @param ?Manifest $previous the version before, for changes.txt (defaults to `$reuse`)
     * @return Version|null null: the same as the latest version
     */
    private function write(Server $server, int $number, array $source, array $files, Folders $folders, ?Manifest $reuse, ?Version $latest, ?int $userId, bool $generatePlayer, ?Manifest $previous = null): ?Version
    {
        $serverDir = self::serverDir($server->folder, $this->workDir);
        foreach (glob("$serverDir/.build-*", GLOB_ONLYDIR) ?: [] as $stale) {
            if (!is_link($stale) && preg_match('~^\.build-[0-9a-f]{8}$~D', basename($stale))) {
                Files::remove($stale);
            }
        }
        $temp = "$serverDir/.build-" . bin2hex(random_bytes(4));
        Files::ensureDir($temp);
        try {
            $manifest = new Manifest(meta: ['version' => $number]);
            foreach ($files as $path => $file) {
                $v = $folders->files[$path] ?? $number;
                $manifest->add($path, $file['sha256'], $file['size'], $v);
                if ($v === $number) {
                    Files::copy($file['file'], "$temp/$path");
                }
            }
            // generated files: where the version before has the same, they stay there
            $generated = function (string $path, string $content) use ($manifest, $reuse, $number, $temp, $folders): void {
                $sha = hash('sha256', $content);
                $old = $reuse?->files[$path] ?? null;
                $v = $old !== null && $old['sha256'] === $sha && isset($old['v']) ? (int) $old['v'] : $number;
                $manifest->add($path, $sha, strlen($content), $v);
                $folders->add($path, $v);
                if ($v === $number) {
                    Files::write("$temp/$path", $content);
                }
            };
            if ($generatePlayer) {
                $player = dirname(__DIR__, 2) . '/public/player';
                $loader = (string) file_get_contents("$player/index.html");
                $generated('index.html', $loader);
                $generated('player/index.html', $loader);
                $generated('player/player.js', (string) file_get_contents("$player/player.js"));
            }

            $rebase = $this->rebase->withFolders($folders);
            $structure = (array) $source['structure'];
            foreach ((array) $source['layers'] as $node => $raw) {
                $layer = Layer::fromSource((array) $raw);
                $generated("layers/$node.json", self::json($layer->toArray($rebase)));
                $structure['pages'][$node]['layer'] = $manifest->addressOf("layers/$node.json");
            }
            foreach (['css', 'js'] as $kind) {
                $structure['assets'][$kind] = array_values(array_unique(array_map($rebase->address(...), (array) ($structure['assets'][$kind] ?? []))));
            }
            $structure['assets']['meta'] = array_values(array_map($rebase->text(...), (array) ($structure['assets']['meta'] ?? [])));
            // phase 8: the client of the website, every layer as a file, a page file per address (Client)
            if (is_array($source['client'] ?? null) && is_array($source['trees'] ?? null) && $source['trees'] !== []) {
                $structure['client'] = self::clientOf($source['client'], $manifest, $rebase);
                $pageFiles = Client::write(
                    $source['trees'],
                    $structure['pages'],
                    $rebase,
                    static function (string $path, string $content) use ($generated, $manifest): string {
                        $generated($path, $content);
                        return (string) $manifest->addressOf($path);
                    },
                    $this->notes,
                );
                foreach ($pageFiles as $node => $address) {
                    if (isset($structure['pages'][$node])) {
                        $structure['pages'][$node]['page'] = $address;
                    }
                }
            }
            $generated('structure.json', self::json($structure));

            $hash = $manifest->contentHash();
            if ($latest !== null && $latest->manifestHash === $hash) {
                $this->notes[] = 'Nothing changed since v' . (int) $latest->number . '.';
                return null;
            }

            $version = new Version();
            $version->server = $server;
            $version->number = $number;
            $version->manifestHash = $hash;
            $version->files = count($manifest->files);
            $version->size = new BigInt($manifest->size());
            $version->created = new DateTimeImmutable();
            $version->createdBy = $userId !== null && $userId > 0 ? User::withId($userId) : null;

            $manifest->meta = [
                'format' => Manifest::FORMAT,
                'server' => ['id' => (int) $server->id, 'name' => (string) $server->name],
                'version' => $number,
                'created' => $version->created->format(DATE_ATOM),
                'contentHash' => $hash,
                'consolidated' => !$generatePlayer,
            ];
            Files::write("$temp/manifest.json", $manifest->toJson());
            Files::write("$temp/source.json", self::json($source));
            $previous ??= $reuse;
            $text = $manifest->changesText($previous, "v$number", $latest === null ? null : 'v' . (int) $latest->number);
            if (!$generatePlayer) {
                $text = "v$number consolidates v" . (int) $latest?->number . ": every file in v$number, " . self::megabytes($manifest->own()) . ".\n" . $text;
            }
            Files::write("$temp/changes.txt", $text);

            $dir = self::dirOf($server, $number, $this->workDir);
            if (is_dir($dir)) {
                Files::remove($dir);   // left over from a build that was not recorded
            }
            if (!rename($temp, $dir)) {
                throw new RuntimeException("Cannot move the build to $dir");
            }
            $this->scope->save($version);
            return $version;
        } finally {
            Files::remove($temp);
        }
    }

    private static function json(array $data): string
    {
        return (string) json_encode($data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
    }

    private static function megabytes(int $bytes): string
    {
        return $bytes < 1048576 ? ceil($bytes / 1024) . ' KB' : round($bytes / 1048576, 1) . ' MB';
    }

    /**
     * Renders the pages of every player.
     *
     * @param list<Player> $players with a page
     * @return array{0: array<string, mixed>, 1: list<list<string>>} the source (structure, layers, files used), groups of files that share a folder
     */
    private function renderPages(Server $server, array $players, PageChoice $pages): array
    {
        $source = [
            'structure' => ['server' => ['id' => (int) $server->id, 'name' => (string) $server->name], 'start' => null, 'pages' => [], 'urls' => [], 'players' => [], 'assets' => ['css' => [], 'js' => [], 'meta' => []]],
            'layers' => [],
            'files' => [],
            'client' => null,
            'trees' => [],
        ];
        $groups = [];
        $reachOf = [];
        $linked = [];
        [$recording, $token] = Recording::open();
        try {
            foreach ($players as $player) {
                $start = (int) $player->relationId('node');
                $reach = [$start => true];
                foreach (array_keys($pages->pages) as $node) {
                    if ($node !== $start && $pages->isWithin($node, $start)) {
                        $reach[$node] = true;
                    }
                }
                $queue = array_keys($reach);
                while ($queue !== []) {
                    $node = (int) array_shift($queue);
                    $page = $this->render($node, $pages, $recording, $token, $source, $groups);
                    if ($page === null || $player->reach === Player::REACH_PAGE) {
                        continue;
                    }
                    foreach ($page['links'] as $target) {
                        if (!isset($reach[$target])) {
                            $reach[$target] = true;
                            $linked[$target] = true;
                            $queue[] = $target;
                        }
                    }
                }
                $reachOf[(string) $player->key] = array_values(array_filter(array_keys($reach), fn(int $n): bool => ($this->rendered[$n] ?? null) !== null));
            }
        } finally {
            Recording::close($recording);
        }
        if ($linked !== []) {
            $this->notes[] = 'Pages added through links: ' . count($linked) . '.';
        }
        if ($this->unrecorded > 0) {
            $this->notes[] = "Pages that recorded nothing (addresses only from their HTML): {$this->unrecorded}.";
        }
        if ($this->handWritten !== []) {
            $first = array_key_first($this->handWritten);
            $this->notes[] = 'Hand-written addresses (not made by the system): ' . count($this->handWritten) . ", e.g. $first on " . $this->handWritten[$first] . '.';
        }
        $structure = &$source['structure'];
        if ($structure['pages'] === []) {
            throw new RuntimeException('No page of the players could be rendered.');
        }
        // the start page of the version: the page of its first player
        $structure['start'] = $structure['pages'][(int) $players[0]->relationId('node')]['url'] ?? $structure['start'];
        $structure['players'] = $this->players($server, $structure['urls'], $pages, $reachOf);
        unset($structure);
        $source['client'] = $this->clientSource($source);
        if ($source['client'] === null) {
            $source['trees'] = [];
        }
        return [$source, $groups];
    }

    /**
     * Renders a page once and takes it into the source: its layer, the
     * files it uses, the pages it links to.
     *
     * @param array<string, mixed> $source
     * @param list<list<string>> $groups
     * @return array{layer: Layer, links: list<int>}|null null: left out
     */
    private function render(int $node, PageChoice $pages, string $recording, string $token, array &$source, array &$groups): ?array
    {
        if (array_key_exists($node, $this->rendered)) {
            return $this->rendered[$node];
        }
        $this->rendered[$node] = null;
        $url = PageChoice::link($this->scope, $node);
        if ($url === null) {
            $this->notes[] = 'No address: ' . $pages->label($node);
            return null;
        }
        if (!str_starts_with($url, '/') || str_starts_with($url, '//')) {
            $this->notes[] = 'Page belongs to another site: ' . $pages->label($node);
            return null;
        }
        if (isset($source['structure']['urls'][$url])) {
            throw new RuntimeException("Several CMS pages resolve to $url. Give them distinct addresses before building.");
        }
        [$status, $html] = $this->fetch($url, Recording::header($recording, $token, $node));
        if ($status !== 200) {
            $this->notes[] = "Left out ($status): " . $pages->label($node) . " $url";
            return null;
        }
        $layer = Layer::fromHtml($node, $url, $html, $this->rebase);
        $this->takeClient($node, $url, $html, $layer->bodyId, $source);
        $links = [];
        $used = Recording::read($recording, $node);
        if ($used === null) {
            $this->unrecorded++;
        } else {
            foreach ($used['files'] as $path) {
                $source['files'][$path] = $this->recorded[$path] = true;
            }
            foreach ($used['prefixes'] as $prefix) {
                $family = $this->family($prefix);
                foreach ($family as $path) {
                    $source['files'][$path] = $this->recorded[$path] = true;
                }
                if ($family !== []) {
                    $this->families[$prefix] = $family[0];
                    $groups[] = $family;
                }
            }
            // a page it links to - if the link reached what the player shows (not the
            // head: canonical, hreflang, breadcrumb data name pages nobody navigates to)
            foreach ($used['pages'] as $target => $addresses) {
                if ($target !== $node && isset($pages->pages[$target]) && self::shows($layer->body, $addresses)) {
                    $links[] = $target;
                }
            }
            foreach ($this->rebase->paths($html) as $path) {
                if (str_starts_with($path, 'var/') && !isset($this->recorded[$path]) && !$this->inFamily($path, $used['prefixes'])
                    && is_file($this->publicDir . '/' . $path)) {
                    $this->handWritten[$path] ??= $pages->label($node);
                }
            }
        }
        $structure = &$source['structure'];
        $structure['pages'][$node] = ['url' => $url, 'title' => $layer->title, 'parent' => $pages->pages[$node]['parent'] ?: null];
        $structure['urls'][$url] = $node;
        $structure['start'] ??= $url;
        foreach (['css', 'js', 'meta'] as $kind) {
            foreach ($layer->$kind as $item) {
                if (!in_array($item, $structure['assets'][$kind], true)) {
                    $structure['assets'][$kind][] = $item;
                }
            }
        }
        unset($structure);
        $source['layers'][$node] = $layer->toSource();
        // what the HTML addresses besides the recording: project CSS/JS, hand-written addresses
        foreach ($this->rebase->paths($html) as $path) {
            $source['files'][$path] = true;
        }
        return $this->rendered[$node] = ['layer' => $layer, 'links' => $links];
    }

    /** Does the HTML carry one of the addresses (as is, in an attribute, in JSON)? */
    private static function shows(string $html, array $addresses): bool
    {
        foreach ($addresses as $address) {
            if ($address !== '' && (str_contains($html, $address) || str_contains($html, htmlspecialchars($address, ENT_QUOTES))
                    || str_contains($html, str_replace('/', '\/', $address)))) {
                return true;
            }
        }
        return false;
    }

    /**
     * What the page loads of the client of the website, and its layers as
     * the site answers an ajax request for it (phase 8, Client). One page
     * without either and the version is written without the client.
     *
     * @param array<string, mixed> $source
     */
    private function takeClient(int $node, string $url, string $html, string $bodyId, array &$source): void
    {
        if ($this->client === false) {
            return;
        }
        $recipe = Client::recipe($html);
        [$status, $body] = $recipe === null ? [0, ''] : $this->fetch($url, 'X-Requested-With: XMLHttpRequest');
        $commands = $status === 200 ? Client::commands($body) : null;
        $page = $commands === null ? null : Client::page($commands);
        if ($recipe === null || $page === null) {
            $this->client = false;
            $this->notes[] = "Without the client of the website (the player swaps the body): $url "
                . ($recipe === null ? 'does not load it.' : "gave no layers ($status).");
            return;
        }
        $this->client ??= ['settings' => $recipe['settings'], 'bodyId' => $bodyId, 'scripts' => [], 'lazy' => []];
        foreach ($recipe['scripts'] as $src) {
            $this->client['scripts'][$src] = true;
        }
        foreach ($recipe['lazy'] as $info) {
            $this->client['lazy'][(string) $info['id']] ??= $info;
        }
        $source['trees'][$node] = $page;
    }

    /**
     * The client as the source keeps it: the settings without host and
     * folders, every script as a file of public/ (`own`: its address on the
     * site) or as a file of the system, a package or the project (`path` in
     * the version; the file goes into $clientFiles).
     *
     * @param array<string, mixed> $source
     * @return array<string, mixed>|null null: the version has no client
     */
    private function clientSource(array &$source): ?array
    {
        if (!is_array($this->client)) {
            return null;
        }
        $settings = $this->client['settings'];
        $site = trim((string) ($settings['sitePath'] ?? 'public/'), '/');
        $public = rtrim(str_replace('\\', '/', $this->publicDir), '/');
        $projectDir = $site !== '' && str_ends_with($public, '/' . $site) ? substr($public, 0, -strlen($site) - 1) : dirname($public);
        $missing = [];
        $place = function (string $address) use ($settings, $projectDir, &$source, &$missing): ?array {
            if ($this->rebase->isOwn($address)) {
                foreach ($this->rebase->paths($address) as $path) {
                    $source['files'][$path] = true;
                }
                return ['own' => $address];
            }
            $at = Client::locate($address, $settings, $projectDir);
            if ($at === null) {
                return null;   // not ours: the debug tool, another host
            }
            if (!is_file($at['file'])) {
                $missing[] = $address;
                return null;
            }
            $this->clientFiles[$at['path']] = $at['file'];
            return ['path' => $at['path']];
        };
        $scripts = [];
        foreach (array_keys($this->client['scripts']) as $src) {
            $at = $place((string) $src);
            if ($at !== null) {
                $scripts[] = $at;
            }
        }
        $lazy = [];
        foreach ($this->client['lazy'] as $info) {
            $address = Client::lazyAddress($info, $settings);
            $at = $address === null ? null : $place($address);
            if ($at === null) {
                $missing[] = (string) $info['id'];
                continue;
            }
            unset($info['t']);
            $lazy[] = $info + $at;
        }
        if ($missing !== []) {
            $this->notes[] = 'Scripts of the client not found (' . count($missing) . '): ' . implode(', ', array_slice(array_unique($missing), 0, 5)) . '.';
        }
        if ($scripts === []) {
            $this->notes[] = 'Without the client of the website (the player swaps the body): its scripts were not found.';
            return null;
        }
        return [
            'format' => Client::FORMAT,
            'settings' => Client::settings($settings),
            'bodyId' => (string) $this->client['bodyId'],
            'packages' => Client::packages($settings),
            'scripts' => $scripts,
            'lazy' => $lazy,
        ];
    }

    /**
     * The client as structure.json names it: every script with its address
     * in the version, and the roots the loader of the client builds
     * addresses from. The files of the system, the packages and the project
     * share one folder (a group, build()).
     *
     * @param array<string, mixed> $client from clientSource()
     * @return array<string, mixed>
     */
    private static function clientOf(array $client, Manifest $manifest, Rebase $rebase): array
    {
        $folder = null;
        $addressOf = static function (array $entry) use ($manifest, $rebase, &$folder): string {
            if (isset($entry['own'])) {
                return $rebase->address((string) $entry['own']);
            }
            $folder ??= $manifest->folderOf((string) $entry['path']);
            return (string) $manifest->addressOf((string) $entry['path']);
        };
        $scripts = array_map($addressOf, array_values((array) ($client['scripts'] ?? [])));
        $lazy = [];
        foreach ((array) ($client['lazy'] ?? []) as $info) {
            $address = $addressOf((array) $info);
            unset($info['own'], $info['path']);
            $lazy[] = (array) $info + ['address' => $address];
        }
        $root = $folder === null ? '/' : "/v$folder/";
        $packages = [];
        foreach ((array) ($client['packages'] ?? []) as $name) {
            $packages[(string) $name] = $root . Client::PKG . $name . '/';
        }
        return [
            'format' => (int) ($client['format'] ?? Client::FORMAT),
            'settings' => (array) ($client['settings'] ?? []),
            'bodyId' => (string) ($client['bodyId'] ?? ''),
            'roots' => ['sys' => $root . Client::SYS, 'app' => $root . Client::APP, 'packages' => $packages],
            'scripts' => $scripts,
            'lazy' => $lazy,
        ];
    }

    /**
     * The files of a family the client completes itself (`<stem>--` +
     * size): all that are there.
     *
     * @return list<string>
     */
    private function family(string $prefix): array
    {
        $folder = dirname($prefix);
        $start = basename($prefix);
        $dir = $this->publicDir . '/' . $folder;
        $out = [];
        foreach (is_dir($dir) ? (scandir($dir) ?: []) : [] as $name) {
            if ($name !== '.' && $name !== '..' && str_starts_with($name, $start) && is_file("$dir/$name")) {
                $out[] = "$folder/$name";
            }
        }
        return $out;
    }

    /** @param list<string> $prefixes */
    private function inFamily(string $path, array $prefixes): bool
    {
        foreach ($prefixes as $prefix) {
            if (str_starts_with($path, $prefix)) {
                return true;
            }
        }
        return false;
    }

    /**
     * The players of the server, each with the pages it may show.
     *
     * @param array<string, int> $urls
     * @param array<string, list<int>> $reachOf player key => nodes
     * @return array<string, array<string, mixed>> key => player
     */
    private function players(Server $server, array $urls, PageChoice $pages, array $reachOf): array
    {
        $out = [];
        $byNode = array_flip($urls);
        foreach (Devices::of($this->scope)->playersOf($server) as $player) {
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
                'reach' => (string) $player->reach,
                'pages' => $reachOf[(string) $player->key] ?? [],
                'width' => (int) $player->width,
                'height' => (int) $player->height,
                'orientation' => (string) $player->orientation,
                'input' => (string) $player->input,
            ];
        }
        ksort($out, SORT_STRING);
        return $out;
    }

    /**
     * The files of public/ the pages use, and what their stylesheets use
     * (fonts, images), with sha256 and size. A stylesheet and what it refers
     * to relatively become a group: they must lie in one folder.
     *
     * @param list<string> $paths below public/
     * @param list<list<string>> $groups
     * @return array<string, array{file: string, sha256: string, size: int}>
     */
    private function collectFiles(array $paths, array &$groups): array
    {
        $public = rtrim($this->publicDir, '/\\');
        $root = str_replace('\\', '/', realpath($public) ?: $public) . '/';
        $queue = $paths;
        $done = [];
        $out = [];
        while ($queue !== []) {
            $path = ltrim(str_replace('\\', '/', (string) array_shift($queue)), '/');
            if (isset($done[$path]) || preg_match('~(?:^|/)\.|\.(?:php\d*|phtml|phar)$~iD', $path)) {
                continue;
            }
            $done[$path] = true;
            if (!$this->mediaIsPublic($path)) {
                $this->notes[] = "Unavailable to anonymous playback: $path";
                continue;
            }
            $file = "$public/$path";
            if (!is_file($file) && str_starts_with($path, 'var/formats/') && !preg_match('~\s~', $path)) {
                // image formats are made on the first request: ask the site for them
                [$status, $body] = $this->fetch(implode('/', array_map('rawurlencode', explode('/', $path))));
                clearstatcache(true, $file);
                if ($status !== 200) {
                    $this->notes[] = "Missing ($status): $path";
                    continue;
                }
                if (!is_file($file)) {
                    $file = (string) tempnam(sys_get_temp_dir(), 'sig');
                    file_put_contents($file, $body);
                    $this->temporary[] = $file;
                }
            }
            if (!is_file($file)) {
                continue;
            }
            if (!in_array($file, $this->temporary, true)) {
                $real = realpath($file);
                if ($real === false || !str_starts_with(str_replace('\\', '/', $real), $root)) {
                    $this->notes[] = "Outside the public files: $path";
                    continue;
                }
                if (!$this->mediaIsPublic(substr(str_replace('\\', '/', $real), strlen($root)))) {
                    $this->notes[] = "Unavailable to anonymous playback: $path";
                    continue;
                }
            }
            $out[$path] = ['file' => $file, 'sha256' => $this->hashes->hash($file), 'size' => (int) filesize($file)];
            if (str_ends_with(strtolower($path), '.css')) {
                $refs = self::cssReferences((string) file_get_contents($file), dirname($path));
                if ($refs !== []) {
                    $groups[] = [$path, ...$refs];
                }
                foreach ($refs as $ref) {
                    $queue[] = $ref;
                }
            }
        }
        return $out;
    }

    private function mediaIsPublic(string $path): bool
    {
        if (!defined('PAGE_ACL') || !PAGE_ACL || !preg_match('~^var/(?:original|formats)/~i', $path)) {
            return true;
        }
        if (!preg_match('~^var/(?:original/|formats/(?:[^/]+/)?)([0-9]{3})/([0-9]{2,5})/[^/]+$~iD', $path, $parts)) {
            return false;
        }
        $id = (int) ($parts[1] . $parts[2]);
        if (!isset($this->readableMedia[$id])) {
            $node = (MediaNodes::byMediaIds($this->scope, [$id])[$id] ?? null)?->node;
            $this->visitorAcls ??= Identity::anonymous($this->scope)->readAclIds;
            $this->readableMedia[$id] = $node !== null && !$node->isTrashed
                && in_array($node->relationId('acl'), $this->visitorAcls, true);
        }
        return $this->readableMedia[$id];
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

    /**
     * Follow only the CMS's HTTP-to-HTTPS upgrade for the same address.
     * The recording header belongs to the CMS's own renderer.
     *
     * @return array{0: int, 1: string} status, body
     */
    private function fetch(string $url, ?string $header = null): array
    {
        $address = rtrim($this->siteUrl, '/') . '/' . ltrim($url, '/');
        if (!in_array(parse_url($address, PHP_URL_SCHEME), ['http', 'https'], true)) {
            throw new RuntimeException('The CMS address must use HTTP or HTTPS.');
        }
        $curl = curl_init($address);
        curl_setopt_array($curl, [
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => 120,
            // the site renders project scripts only for a browser
            CURLOPT_USERAGENT => 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36 FluxoSignage/1',
            CURLOPT_HTTPHEADER => $header !== null ? [$header] : [],
        ]);
        $ca = getenv('SIGNAGE_CMS_CA_FILE');
        if ($ca !== false && $ca !== '') {
            curl_setopt($curl, CURLOPT_CAINFO, $ca);
        }
        while (true) {
            $body = curl_exec($curl);
            if ($body === false) {
                throw new RuntimeException("Cannot fetch $url: " . curl_error($curl));
            }
            $status = (int) curl_getinfo($curl, CURLINFO_RESPONSE_CODE);
            if ($status < 300 || $status >= 400) {
                return [$status, (string) $body];
            }
            $redirect = (string) curl_getinfo($curl, CURLINFO_REDIRECT_URL);
            if (!self::httpsUpgrade($address, $redirect)) {
                return [$status, ''];
            }
            $address = $redirect;
            curl_setopt($curl, CURLOPT_URL, $address);
        }
    }

    private static function httpsUpgrade(string $from, string $to): bool
    {
        $source = parse_url($from);
        $target = parse_url($to);
        return ($source['scheme'] ?? null) === 'http'
            && ($target['scheme'] ?? null) === 'https'
            && ($source['port'] ?? 80) === 80 && ($target['port'] ?? 443) === 443
            && isset($source['host'], $target['host'])
            && strcasecmp($source['host'], $target['host']) === 0
            && !isset($target['user']) && !isset($target['pass']) && !isset($target['fragment'])
            && ($source['path'] ?? '/') === ($target['path'] ?? '/')
            && ($source['query'] ?? null) === ($target['query'] ?? null);
    }
}
