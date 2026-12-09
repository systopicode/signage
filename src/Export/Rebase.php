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

    /** One address, moved to the version root. */
    public function address(string $address): string
    {
        foreach ($this->prefixes as $prefix) {
            if (str_starts_with($address, $prefix)) {
                $slash = str_contains($prefix, '\/') ? '\/' : '/';
                return $slash . substr($address, strlen($prefix));
            }
        }
        return $address;
    }

    /** Every address in a text, moved to the version root. */
    public function text(string $text): string
    {
        $map = [];
        foreach ($this->prefixes as $prefix) {
            $map[$prefix] = str_contains($prefix, '\/') ? '\/' : '/';
        }
        return strtr($text, $map);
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
        return array_keys($found);
    }
}
