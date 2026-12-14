<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

/**
 * Moves addresses from the application root of the CMS to the root of a
 * version: `https://host/projects/x/public/css/a.css` and
 * `/projects/x/public/css/a.css` both become `/css/a.css`. A version is
 * always served at the root of its host.
 *
 * It also lists the files of `public/` an address points at — what the
 * version has to carry.
 */
final class Rebase
{
    /** @var list<string> prefixes that stand for the root, longest first */
    private array $prefixes;

    public function __construct(
        /** e.g. `/projects/x/public/` */
        public readonly string $root,
        /** e.g. `https://host/projects/x/public/` */
        public readonly string $siteUrl,
    ) {
        $url = rtrim($siteUrl, '/') . '/';
        $other = str_starts_with($url, 'https://') ? 'http://' . substr($url, 8) : 'https://' . substr($url, 7);
        $prefixes = [$url, $other, rtrim($root, '/') . '/'];
        // the same in JSON (`\/projects\/x\/`)
        foreach ($prefixes as $prefix) {
            $prefixes[] = str_replace('/', '\/', $prefix);
        }
        usort($prefixes, static fn(string $a, string $b): int => strlen($b) <=> strlen($a));
        $this->prefixes = array_values(array_unique($prefixes));
    }

    /** Does the address belong to the application (and not to the system or another host)? */
    public function isOwn(string $address): bool
    {
        foreach ($this->prefixes as $prefix) {
            if (str_starts_with($address, $prefix)) {
                return true;
            }
        }
        return false;
    }

    /**
     * The same, and every file of the version goes into the folder it lies
     * in: `/projects/x/public/css/a.css` → `/v7/css/a.css` (plan §12.3).
     * Addresses of pages and of files the version does not hold only move
     * to the root.
     */
    public function withFolders(Folders $folders): self
    {
        $copy = clone $this;
        $copy->folders = $folders;
        return $copy;
    }

    private ?Folders $folders = null;

    /** One address, moved to the version root. */
    public function address(string $address): string
    {
        foreach ($this->prefixes as $prefix) {
            if (str_starts_with($address, $prefix)) {
                $slash = str_contains($prefix, '\/') ? '\/' : '/';
                $rest = substr($address, strlen($prefix));
                return $slash . $this->folder($rest, $slash) . $rest;
            }
        }
        return $address;
    }

    /** Every address in a text, moved to the version root. */
    public function text(string $text): string
    {
        if ($this->folders === null) {
            $map = [];
            foreach ($this->prefixes as $prefix) {
                $map[$prefix] = str_contains($prefix, '\/') ? '\/' : '/';
            }
            return strtr($text, $map);
        }
        // only the prefix is replaced; what follows it is looked at, not taken (a srcset holds several)
        $alternatives = implode('|', array_map(static fn(string $p): string => preg_quote($p, '~'), $this->prefixes));
        $pattern = '~(?:' . $alternatives . ')(?=((?:\\\\/|[^"\'<>\\\\]){0,1024}))~';
        return (string) preg_replace_callback($pattern, function (array $m): string {
            $slash = str_contains($m[0], '\/') ? '\/' : '/';
            return $slash . $this->folder($m[1], $slash);
        }, $text);
    }

    /** `v7/` for an address of a file the version holds, else nothing. */
    private function folder(string $rest, string $slash): string
    {
        $v = $this->folders?->of($rest);
        return $v === null ? '' : "v$v$slash";
    }

    /**
     * The paths below `public/` that a text addresses: `css/a.css`,
     * `var/formats/000/01/x--1mp.webp`. Query and fragment are dropped;
     * whether a path is a file decides the caller.
     *
     * An address ends at a space, a comma or a bracket (`srcset`, CSS). But
     * uploaded names can hold spaces, and a script string carries them as
     * they are (`'…/1935_Film in_der_Not.mp4'`): up to the closing quote is
     * a second candidate. Candidates that are no file the caller drops.
     *
     * @return list<string>
     */
    public function paths(string $text): array
    {
        $found = [];
        foreach ($this->prefixes as $prefix) {
            if (str_contains($prefix, '\/')) {
                continue;
            }
            $quoted = preg_quote($prefix, '~');
            foreach (['~' . $quoted . '([^"\'\s<>()?#,\\\\]+)~', '~' . $quoted . '([^"\'<>()?#\\\\]+)~'] as $pattern) {
                if (preg_match_all($pattern, $text, $matches)) {
                    foreach ($matches[1] as $path) {
                        $found[rawurldecode(html_entity_decode(trim($path), ENT_QUOTES | ENT_HTML5))] = true;
                    }
                }
            }
        }
        return array_map('strval', array_keys($found));
    }
}
