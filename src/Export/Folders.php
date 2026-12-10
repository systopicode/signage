<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

/**
 * Which version folder each file of a version lies in (plan §12.3): a file
 * that did not change since the version before stays in the folder it came
 * with, a new or changed one goes into the folder of the new version.
 *
 * Files that only work together share a folder: a stylesheet and what it
 * refers to relatively (`url(../fonts/a.woff2)`), and a family the client
 * completes itself (the sizes of a picture, `<stem>--` + size). If one of
 * them changes, all of them move into the new folder.
 */
final class Folders
{
    /** @var array<string, int> path => v */
    public array $files = [];

    /** @var array<string, int> family prefix => v, longest first */
    private array $families = [];

    /**
     * @param array<string, string> $shas path => sha256 of every file of the new version
     * @param list<list<string>> $groups files that must share a folder (families, a stylesheet with its references)
     * @param array<string, string> $familyPrefixes prefix => one of its files (each family is also a group)
     * @param ?Manifest $before the version before (format 2), null: everything goes into the new folder
     */
    public static function plan(int $number, array $shas, array $groups, array $familyPrefixes, ?Manifest $before): self
    {
        $out = new self();
        // union-find over the groups
        $parent = [];
        $find = static function (string $path) use (&$parent, &$find): string {
            if (!isset($parent[$path]) || $parent[$path] === $path) {
                return $parent[$path] = $path;
            }
            return $parent[$path] = $find($parent[$path]);
        };
        foreach ($groups as $group) {
            $group = array_values(array_filter($group, static fn(string $p): bool => isset($shas[$p])));
            for ($i = 1, $n = count($group); $i < $n; $i++) {
                $parent[$find($group[$i])] = $find($group[0]);
            }
        }
        $members = [];
        foreach (array_keys($shas) as $path) {
            $members[$find($path)][] = $path;
        }
        $old = $before !== null && $before->isVersioned() ? $before->files : [];
        foreach ($members as $paths) {
            $folders = [];
            foreach ($paths as $path) {
                $entry = $old[$path] ?? null;
                $folders[] = $entry !== null && $entry['sha256'] === $shas[$path] && isset($entry['v']) ? (int) $entry['v'] : $number;
            }
            // all where they were, and in one folder: they stay; otherwise all move into the new one
            $v = count(array_unique($folders)) === 1 ? $folders[0] : $number;
            foreach ($paths as $path) {
                $out->files[$path] = $v;
            }
        }
        foreach ($familyPrefixes as $prefix => $member) {
            if (isset($out->files[$member])) {
                $out->families[$prefix] = $out->files[$member];
            }
        }
        uksort($out->families, static fn(string $a, string $b): int => strlen($b) <=> strlen($a));
        return $out;
    }

    /** Every file into one folder: a consolidated version. */
    public static function all(int $number, array $paths): self
    {
        $out = new self();
        foreach ($paths as $path) {
            $out->files[$path] = $number;
        }
        return $out;
    }

    /** A generated file (layer, structure, player) the builder adds once it knows its content. */
    public function add(string $path, int $v): void
    {
        $this->files[$path] = $v;
    }

    /** A family prefix to use in addresses (a consolidated version keeps the prefixes of the version it joins). */
    public function addFamily(string $prefix, int $v): void
    {
        $this->families[$prefix] = $v;
        uksort($this->families, static fn(string $a, string $b): int => strlen($b) <=> strlen($a));
    }

    /**
     * The folder of the file an address (the part after the root) names,
     * or null: a page, a file the version does not hold. The address may
     * run on behind the path (a query, the next address of a srcset, the
     * rest of an attribute): the longest known path that ends where a path
     * can end counts.
     */
    public function of(string $rest): ?int
    {
        $path = rawurldecode(html_entity_decode(str_replace('\/', '/', $rest), ENT_QUOTES | ENT_HTML5));
        $cuts = [strlen($path)];
        if (preg_match_all('#[^A-Za-z0-9._~%/+\-]#', $path, $m, PREG_OFFSET_CAPTURE)) {
            foreach ($m[0] as [, $at]) {
                $cuts[] = $at;
            }
        }
        rsort($cuts);
        foreach (array_unique($cuts) as $cut) {
            $candidate = substr($path, 0, $cut);
            if (isset($this->files[$candidate])) {
                return $this->files[$candidate];
            }
        }
        foreach ($this->families as $prefix => $v) {
            if (str_starts_with($path, $prefix)) {
                return $v;
            }
        }
        return null;
    }

    /** @return array<string, int> family prefix => v */
    public function families(): array
    {
        return $this->families;
    }
}
