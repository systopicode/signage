<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

/**
 * What a version carries so that the player runs the client of the website
 * (plan signage-phase8.md): the same scripts, the same layer objects, the
 * same response to a navigation — answered in the browser instead of by PHP.
 *
 *   structure.json  client          settings, the scripts in their order, the
 *                                   classes loaded after them
 *                   pages[n].page   the address of the page file
 *   pages/<address>/page.json       per page: the client data of a response
 *                                   (routes, head, body classes, meta tags)
 *                                   and the layer tree as references
 *   pages/<address>/<view>.json     per layer: its own html, the children
 *                                   left out ("flat")
 *   _sys/, _pkg/<package>/, _app/   the scripts of the system, of the
 *                                   packages and of the project that do not
 *                                   lie in public/
 *
 * A layer is stored once, however many pages show it: the island with its
 * chapters lies in the files of the island, and the page of a lightbox
 * refers to them. Two pages may only differ in the layers one of them has
 * and the other has not (an opened lightbox). Where the html of one layer
 * differs with the page shown, the builder says so and keeps the one of the
 * layer's own page.
 */
final class Client
{
    public const FORMAT = 1;

    public const SYS = '_sys/';
    public const PKG = '_pkg/';
    public const APP = '_app/';

    /** Settings of a page that name the request, the host or the file system: the player sets its own. */
    private const NOT_KEPT = [
        'instance', 'protocol', 'host', 'hostRoot', 'hostUrl', 'root', 'rootUrl', 'projectRoot', 'siteRoot', 'siteUrl',
        'sysRoot', 'sysUrl', 'packageRoots', 'requestRoot', 'requestUrl', 'requestPath', 'sysPath', 'sitePath',
        'fsProjectRoot', 'fsSiteRoot', 'fsSysRoot', 'PUBLIC_VERSIONAPPENDIX', 'debug',
    ];

    /**
     * Live updates of the website (systopic/relay) stay out of a version:
     * its pages change with the next version, not on a signal, and the
     * client data of relay carries a token of the hub of the CMS. The
     * player has its own line to the Centrifugo of its server (player.js).
     */
    private const NOT_KEPT_PACKAGES = ['systopic/relay'];
    private const NOT_KEPT_ROUTES = ['singletons.relay'];

    /**
     * What a rendered page loads, read from its html: the settings, the
     * scripts of the head in their order, the classes the loader adds.
     *
     * @return array{settings: array<string, mixed>, scripts: list<string>, lazy: list<array<string, mixed>>}|null null: not a page of the system client
     */
    public static function recipe(string $html): ?array
    {
        $head = stripos($html, '</head>');
        $html = $head === false ? $html : substr($html, 0, $head);
        if (!preg_match('~\bvar settings = (\{.*?\});\s*</script>~s', $html, $m)) {
            return null;
        }
        $settings = json_decode($m[1], true);
        if (!is_array($settings)) {
            return null;
        }
        $scripts = [];
        if (preg_match_all('~<script\b[^>]*?\bsrc=(["\'])([^"\'\\\\]+)\1~i', $html, $all)) {
            $scripts = array_values(array_unique($all[2]));
        }
        $lazy = [];
        if (preg_match_all('~\bsys\.loader\.addScripts\((\[.*?\])\)\s*;?\s*</script>~s', $html, $all)) {
            foreach ($all[1] as $list) {
                foreach ((array) json_decode($list, true) as $info) {
                    if (is_array($info) && isset($info['id'], $info['root'], $info['src']) && !in_array($info['root'], self::NOT_KEPT_PACKAGES, true)) {
                        $lazy[(string) $info['id']] = $info;
                    }
                }
            }
        }
        return ['settings' => $settings, 'scripts' => $scripts, 'lazy' => array_values($lazy)];
    }

    /**
     * The answer of the site to an ajax request for a page, without the
     * output of the debug tool in front of it (DEV).
     *
     * @return list<array<string, mixed>>|null the commands
     */
    public static function commands(string $body): ?array
    {
        $body = ltrim($body, "\xEF\xBB\xBF \r\n\t");
        if (preg_match('~^/\*sysdebug\.json:(\d+)\*/~', $body, $m)) {
            $rest = substr($body, strlen($m[0]) + (int) $m[1]);
            // the length counts characters in the client; they are bytes as long as the debug data is ASCII
            if (json_decode($rest) === null) {
                $rest = mb_substr(mb_substr($body, mb_strlen($m[0])), (int) $m[1]);
            }
            $body = $rest;
        }
        $commands = json_decode($body, true);
        return is_array($commands) && array_is_list($commands) ? $commands : null;
    }

    /**
     * The client data of a response and, apart, the body layer of the page
     * renderer in it.
     *
     * @param list<array<string, mixed>> $commands
     * @return array{data: list<mixed>, body: array<string, mixed>}|null null: no page was rendered
     */
    public static function page(array $commands): ?array
    {
        foreach ($commands as $command) {
            if (($command['command'] ?? '') !== 'updateClientData' || !is_array($command['data'] ?? null)) {
                continue;
            }
            $data = self::kept($command['data']);
            foreach ($data as $i => $entry) {
                if (is_array($entry) && ($entry['route'] ?? '') === 'singletons.pages.renderer' && is_array($entry['data']['bodyLayer'] ?? null)) {
                    $body = $entry['data']['bodyLayer'];
                    $data[$i]['data']['bodyLayer'] = null;
                    return ['data' => array_values($data), 'body' => $body];
                }
            }
        }
        return null;
    }

    /**
     * Client data without the routes a version does not keep
     * (NOT_KEPT_ROUTES); an entry is one object or a list of them.
     *
     * @param list<mixed> $data
     * @return list<mixed>
     */
    private static function kept(array $data): array
    {
        $out = [];
        foreach ($data as $entry) {
            if (is_array($entry) && array_is_list($entry)) {
                $entry = self::kept($entry);
            } elseif (is_array($entry) && in_array($entry['route'] ?? '', self::NOT_KEPT_ROUTES, true)) {
                continue;
            }
            $out[] = $entry;
        }
        return $out;
    }

    /**
     * Where a script of the system, of a package or of the project lies:
     * the path in the version and the file. Null for a file of public/ (it
     * is a file of the site like any other) and for a foreign address.
     *
     * @param array<string, mixed> $settings of the page
     * @return array{path: string, file: string}|null
     */
    public static function locate(string $address, array $settings, string $projectDir): ?array
    {
        $address = (string) preg_replace('~[?#].*$~', '', $address);
        $projectDir = rtrim($projectDir, '/\\');
        $roots = [];
        if (is_string($settings['sysRoot'] ?? null) && $settings['sysRoot'] !== '') {
            $roots[$settings['sysRoot']] = [self::SYS, $projectDir . '/' . trim((string) ($settings['sysPath'] ?? 'vendor/systopic/system/'), '/') . '/'];
        }
        foreach ((array) ($settings['packageRoots'] ?? []) as $name => $root) {
            if (is_string($root) && $root !== '' && preg_match('~^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$~', (string) $name)) {
                $roots[$root] = [self::PKG . $name . '/', "$projectDir/vendor/$name/"];
            }
        }
        if (is_string($settings['projectRoot'] ?? null) && $settings['projectRoot'] !== '') {
            $roots[$settings['projectRoot']] = [self::APP, $projectDir . '/'];
        }
        // the longest root first: the project root holds public/, a package may lie below the system
        uksort($roots, static fn(string $a, string $b): int => strlen($b) <=> strlen($a));
        $site = (string) ($settings['siteRoot'] ?? '');
        if ($site !== '' && str_starts_with($address, $site)) {
            return null;
        }
        foreach ($roots as $root => [$folder, $dir]) {
            if (str_starts_with($address, $root)) {
                $rest = substr($address, strlen($root));
                if ($rest === '' || str_contains($rest, '..') || str_ends_with(strtolower($rest), '.php')) {
                    return null;
                }
                return ['path' => $folder . $rest, 'file' => $dir . $rest];
            }
        }
        return null;
    }

    /** The address a class of the loader is fetched from on the site (loader.js, sys.core.script). */
    public static function lazyAddress(array $info, array $settings): ?string
    {
        $root = match ((string) ($info['root'] ?? '')) {
            'sys' => $settings['sysRoot'] ?? null,
            'app' => $settings['projectRoot'] ?? ($settings['siteRoot'] ?? null),
            default => $settings['packageRoots'][(string) ($info['root'] ?? '')] ?? null,
        };
        return is_string($root) && $root !== '' ? $root . (string) ($info['src'] ?? '') : null;
    }

    /**
     * The packages whose scripts a version may hold (the roots of the loader).
     *
     * @return list<string>
     */
    public static function packages(array $settings): array
    {
        return array_values(array_diff(array_map('strval', array_keys((array) ($settings['packageRoots'] ?? []))), self::NOT_KEPT_PACKAGES));
    }

    /** The settings a version keeps: what does not name the request, the host or a folder. */
    public static function settings(array $settings): array
    {
        return array_diff_key($settings, array_flip(self::NOT_KEPT));
    }

    /**
     * Writes the layers of the pages as files and the page files that refer
     * to them.
     *
     * @param array<int|string, array{data: list<mixed>, body: array<string, mixed>}> $pages node => page(), as the site rendered it
     * @param array<int|string, array{url: string}> $known the pages of the version (structure.json `pages`)
     * @param callable(string, string): string $write (path, content) → the address of the file in the version
     * @param list<string> $notes what the editor should know
     * @return array<int|string, string> node => address of its page file
     */
    public static function write(array $pages, array $known, Rebase $rebase, callable $write, array &$notes): array
    {
        // 1. every layer once: (node that opened it, view) => html per page that shows it
        $layers = [];
        foreach ($pages as $target => $page) {
            self::walk($page['body'], static function (array $layer) use (&$layers, $target): void {
                $key = self::keyOf($layer);
                if ($key !== null) {
                    $layers[$key]['html'][$target] = (string) ($layer['html'] ?? '');
                    $layers[$key]['name'] ??= (string) ($layer['data']['debugName'] ?? '') . ':' . (string) ($layer['data']['viewName'] ?? '');
                }
            });
        }
        $address = [];
        $differing = [];
        foreach ($layers as $key => $layer) {
            [$node, $view] = explode("\t", (string) $key, 2);
            $own = $layer['html'][$node] ?? null;
            $html = $own ?? reset($layer['html']);
            if (count(array_unique($layer['html'])) > 1) {
                $kept = $own !== null ? $node : array_key_first($layer['html']);
                $differing[] = $layer['name'] . ' (kept: ' . ($known[$kept]['url'] ?? "page $kept") . ')';
            }
            $address[$key] = $write(
                self::folderOf($node, $known) . self::fileOf($view),
                self::json(['node' => ctype_digit($node) ? (int) $node : $node, 'view' => $view, 'html' => $rebase->text((string) $html)]),
            );
        }
        if ($differing !== []) {
            $notes[] = 'Layers whose html differs with the page shown (' . count($differing) . '): ' . implode('; ', array_slice($differing, 0, 5))
                . (count($differing) > 5 ? '; …' : '') . '. The PLAYER shows the kept one on every page.';
        }

        // 2. per page: the client data and the tree as references
        $out = [];
        foreach ($pages as $target => $page) {
            $data = $page['data'];
            foreach ($data as $i => $entry) {
                if (is_array($entry) && ($entry['route'] ?? '') === 'singletons.pages.renderer') {
                    $renderer = (array) $entry['data'];
                    if (is_array($renderer['headLayer'] ?? null)) {
                        $renderer['headLayer'] = self::inline($renderer['headLayer'], $rebase);
                    }
                    if (is_string($renderer['metadata'] ?? null)) {
                        $renderer['metadata'] = $rebase->text($renderer['metadata']);
                    }
                    $renderer['serverRendered'] = false;
                    $data[$i]['data'] = $renderer;
                }
            }
            $out[$target] = $write(
                self::folderOf((string) $target, $known) . 'page.json',
                self::json([
                    'format' => self::FORMAT,
                    'node' => (int) $target,
                    'url' => (string) ($known[$target]['url'] ?? ''),
                    'data' => $data,
                    'tree' => self::reference($page['body'], $address, $rebase),
                ]),
            );
        }
        return $out;
    }

    /** `node \t view` of a layer a page opened; null for an empty slot and for a layer without a page. */
    private static function keyOf(array $layer): ?string
    {
        $data = (array) ($layer['data'] ?? []);
        $path = (string) ($data['panelPath'] ?? '');
        if (($data['result'] ?? false) !== true || $path === '') {
            return null;
        }
        $node = substr($path, (int) strrpos('.' . $path, '.'));
        return $node === '' ? null : $node . "\t" . (string) ($data['viewName'] ?? '');
    }

    /** @param callable(array<string, mixed>): void $each */
    private static function walk(array $layer, callable $each): void
    {
        $each($layer);
        foreach ((array) ($layer['childLayers'] ?? []) as $child) {
            if (is_array($child)) {
                self::walk($child, $each);
            }
        }
    }

    /**
     * A layer of the tree of a page: its data and where its html lies; an
     * empty slot carries what little it has itself.
     *
     * @param array<string, string> $address keyOf() => address
     */
    private static function reference(array $layer, array $address, Rebase $rebase): array
    {
        $key = self::keyOf($layer);
        $out = ['data' => (array) ($layer['data'] ?? [])];
        if ($key !== null && isset($address[$key])) {
            $out['file'] = $address[$key];
        } else {
            $out['html'] = $rebase->text((string) ($layer['html'] ?? ''));
        }
        $out['children'] = [];
        foreach ((array) ($layer['childLayers'] ?? []) as $child) {
            if (is_array($child)) {
                $out['children'][] = self::reference($child, $address, $rebase);
            }
        }
        return $out;
    }

    /** A layer kept whole in the page file (the head: small, and every page has its own). */
    private static function inline(array $layer, Rebase $rebase): array
    {
        $layer['html'] = $rebase->text((string) ($layer['html'] ?? ''));
        $layer['childLayers'] = array_values(array_map(
            static fn(array $child): array => self::inline($child, $rebase),
            array_filter((array) ($layer['childLayers'] ?? []), 'is_array'),
        ));
        return $layer;
    }

    /** `pages/insel_02/jakob/` for a page of the version, `pages/_node/<n>/` for a node without an address in it. */
    private static function folderOf(string $node, array $known): string
    {
        $url = $known[$node]['url'] ?? null;
        if (!is_string($url) || $url === '' || str_contains($url, '..')) {
            return 'pages/_node/' . preg_replace('~[^A-Za-z0-9_-]~', '_', $node) . '/';
        }
        $path = trim($url, '/');
        return 'pages/' . ($path === '' ? '' : $path . '/');
    }

    private static function fileOf(string $view): string
    {
        $name = (string) preg_replace('~[^A-Za-z0-9_-]~', '_', $view);
        // page.json is the page file
        return ($name === '' ? '_' : ($name === 'page' ? 'page_' : $name)) . '.json';
    }

    private static function json(array $data): string
    {
        return (string) json_encode($data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
    }
}
