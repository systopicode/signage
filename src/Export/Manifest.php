<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

/**
 * The manifest of a version: every file with sha256, size and `v`, the
 * version whose folder holds it (format 2, plan §12.3). The version plays
 * it at `/v<v>/<path>`; a file that did not change since the version before
 * stays where it is. A server compares the manifest with what it has and
 * fetches only what is missing; the content hash (over the files alone)
 * tells two builds of the same state apart from a change.
 *
 * Format 1 (before 2026-12-10) had no `v`: every file lay in the folder of
 * its own version, at the root of the host.
 */
final class Manifest
{
    public const FORMAT = 2;

    /** What the version is made of besides the files of the site: written by the builder. */
    public const GENERATED = ['structure.json', 'index.html', 'player/index.html', 'player/player.js'];

    /** @param array<string, array{sha256: string, size: int, v?: int}> $files path => file, sorted */
    public function __construct(public array $files = [], public array $meta = []) {}

    public function add(string $path, string $sha256, int $size, ?int $v = null): void
    {
        $this->files[$path] = ['sha256' => $sha256, 'size' => $size] + ($v === null ? [] : ['v' => $v]);
    }

    /** Format 2: every file names its folder. */
    public function isVersioned(): bool
    {
        return (int) ($this->meta['format'] ?? 1) >= self::FORMAT;
    }

    public function number(): int
    {
        return (int) ($this->meta['version'] ?? 0);
    }

    /** The folder a file lies in: `v<n>`; format 1: the version's own. */
    public function folderOf(string $path): ?int
    {
        $file = $this->files[$path] ?? null;
        return $file === null ? null : (int) ($file['v'] ?? $this->number());
    }

    /** The address a version plays a file at. */
    public function addressOf(string $path): ?string
    {
        $v = $this->folderOf($path);
        return $v === null ? null : "/v$v/$path";
    }

    /** The folders of other versions it takes files from; none: a complete version. @return list<int> */
    public function basedOn(): array
    {
        $n = $this->number();
        $out = [];
        foreach (array_keys($this->files) as $path) {
            $out[(int) $this->folderOf((string) $path)] = true;
        }
        unset($out[$n]);
        $out = array_keys($out);
        sort($out);
        return $out;
    }

    /** Bytes in the version's own folder: what came new with it. */
    public function own(): int
    {
        $n = $this->number();
        return array_sum(array_map(static fn(array $f): int => (int) $f['size'], array_filter($this->files, static fn(array $f): bool => (int) ($f['v'] ?? $n) === $n)));
    }

    /**
     * What a server writes as `current.json` when it plays this version, and
     * what the loader (`player/index.html`) reads: where the structure and
     * the script of the player lie.
     *
     * @return array{version: int, structure: ?string, player: ?string}
     */
    public function current(): array
    {
        return [
            'version' => $this->number(),
            'structure' => $this->addressOf('structure.json'),
            'player' => $this->addressOf('player/player.js'),
        ];
    }

    /** sha256 over the files: the same for the same content, whoever built it when. */
    public function contentHash(): string
    {
        ksort($this->files, SORT_STRING);
        return hash('sha256', (string) json_encode($this->files, JSON_UNESCAPED_SLASHES));
    }

    public function size(): int
    {
        return array_sum(array_column($this->files, 'size'));
    }

    public function toJson(): string
    {
        ksort($this->files, SORT_STRING);
        return (string) json_encode($this->meta + ['files' => $this->files], JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT);
    }

    public static function load(string $file): ?self
    {
        $data = is_file($file) ? json_decode((string) file_get_contents($file), true) : null;
        if (!is_array($data) || !is_array($data['files'] ?? null)) {
            return null;
        }
        $files = $data['files'];
        unset($data['files']);
        return new self($files, $data);
    }

    /**
     * What changed from `$before` to this one.
     *
     * `bytes`: what a server holding `$before` has to fetch. Format 2: every
     * file not at the same address (`v<k>/<path>`) in `$before` — the agent
     * keeps nothing of format 1. Format 1: every content it does not have.
     *
     * @return array{added: int, changed: int, removed: int, bytes: int}
     */
    public function diff(?self $before): array
    {
        $old = $before?->files ?? [];
        $have = [];
        if (!$this->isVersioned()) {
            $have = array_flip(array_column($old, 'sha256'));
        } elseif ($before?->isVersioned()) {
            foreach (array_keys($old) as $path) {
                $have['v' . $before->folderOf((string) $path) . "/$path"] = true;
            }
        }
        $out = ['added' => 0, 'changed' => 0, 'removed' => 0, 'bytes' => 0];
        $fetched = [];
        foreach ($this->files as $path => $file) {
            if (!isset($old[$path])) {
                $out['added']++;
            } elseif ($old[$path]['sha256'] !== $file['sha256']) {
                $out['changed']++;
            }
            $key = $this->isVersioned() ? 'v' . $this->folderOf((string) $path) . "/$path" : $file['sha256'];
            if (!isset($have[$key]) && !isset($fetched[$file['sha256']])) {
                $fetched[$file['sha256']] = true;
                $out['bytes'] += (int) $file['size'];
            }
        }
        $out['removed'] = count(array_diff_key($old, $this->files));
        return $out;
    }

    /** What changed from `$before`, for people: `changes.txt` beside a version. */
    public function changesText(?self $before, string $label, ?string $beforeLabel): string
    {
        $old = $before?->files ?? [];
        $diff = $this->diff($before);
        $lines = [$beforeLabel === null
            ? "$label: the first version, " . count($this->files) . ' files'
            : "$label against $beforeLabel: +{$diff['added']} new, ~{$diff['changed']} changed, -{$diff['removed']} removed, "
                . ($diff['bytes'] < 1048576 ? ceil($diff['bytes'] / 1024) . ' KB' : round($diff['bytes'] / 1048576, 1) . ' MB') . ' to fetch', ''];
        foreach ($this->files as $path => $file) {
            if (!isset($old[$path])) {
                $lines[] = "+ $path";
            } elseif ($old[$path]['sha256'] !== $file['sha256']) {
                $lines[] = "~ $path";
            }
        }
        foreach (array_keys(array_diff_key($old, $this->files)) as $path) {
            $lines[] = "- $path";
        }
        return implode("\n", $before === null ? [$lines[0]] : $lines) . "\n";
    }
}
