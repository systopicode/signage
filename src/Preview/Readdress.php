<?php

declare(strict_types=1);

namespace Systopic\Signage\Preview;

/**
 * The opposite of Export\Rebase, for the preview in the CMS: a version
 * addresses everything from the root of its host (`/css/a.css`,
 * `/insel_01/`); played below a path of the CMS those addresses get that
 * path in front (`/projects/x/public/signage/preview/1/3/css/a.css`).
 *
 * Only addresses whose first segment is a name at the root of the version
 * (a folder, a file, the first segment of a page URL) are moved, and only
 * where an address can begin: after a quote, a bracket, `=`, `,`, `;`,
 * `:` or white space. `https://host/css/…` stays as it is.
 */
final class Readdress
{
    private string $pattern;

    /**
     * @param string $base e.g. `/projects/x/public/signage/preview/1/3/`
     * @param list<string> $names the names at the root of the version
     */
    public function __construct(public readonly string $base, array $names)
    {
        $names = array_values(array_unique(array_filter($names, static fn(string $n): bool => $n !== '')));
        usort($names, static fn(string $a, string $b): int => strlen($b) <=> strlen($a));
        $alternatives = implode('|', array_map(static fn(string $n): string => preg_quote($n, '~'), $names));
        $start = <<<'RE'
            (^|[\s"'(=,;:>\[{`])/
            RE;
        $end = <<<'RE'
            (?=[/"'?#)\s,;\\`]|$)
            RE;
        $quote = <<<'RE'
            (?=["'])
            RE;
        // `/` alone (the home page) only right before a closing quote
        $this->pattern = '~' . $start . '(' . ($alternatives === '' ? '' : '(?:' . $alternatives . ')' . $end . '|') . $quote . ')~';
    }

    /**
     * The names at the root of a folder (a version of the old layout; the
     * folder of a server with its `v<n>`), the first segments of the page
     * URLs, and `$extra`.
     */
    public static function namesOf(string $dir, array $urls, array $extra = []): array
    {
        $names = $extra;
        foreach (scandir($dir) ?: [] as $entry) {
            if ($entry !== '.' && $entry !== '..' && $entry !== 'manifest.json') {
                $names[] = $entry;
            }
        }
        foreach ($urls as $url) {
            $first = explode('/', trim((string) $url, '/'))[0];
            if ($first !== '') {
                $names[] = rawurldecode($first);
            }
        }
        return $names;
    }

    /** CSS, JS, HTML, SVG. */
    public function text(string $text): string
    {
        return (string) preg_replace_callback($this->pattern, fn(array $m): string => $m[1] . $this->base . $m[2], $text);
    }

    /** structure.json, layers: every string and key, `"/"` included. */
    public function json(string $json): string
    {
        $data = json_decode($json, true);
        if (!is_array($data)) {
            return $json;
        }
        return (string) json_encode($this->walk($data), JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION);
    }

    private function walk(mixed $value): mixed
    {
        if (is_string($value)) {
            return $value === '/' ? $this->base : $this->text($value);
        }
        if (!is_array($value)) {
            return $value;
        }
        $out = [];
        foreach ($value as $key => $item) {
            $out[is_string($key) ? $this->walk($key) : $key] = $this->walk($item);
        }
        return $out;
    }
}
