<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

/**
 * The manifest of a version: every file with sha256 and size. A server
 * compares it with what it has and fetches only what is missing; the
 * content hash (over the files alone) tells two builds of the same state
 * apart from a change.
 */
final class Manifest
{
    /** @param array<string, array{sha256: string, size: int}> $files path => file, sorted */
    public function __construct(public array $files = [], public array $meta = []) {}

    public function add(string $path, string $sha256, int $size): void
    {
        $this->files[$path] = ['sha256' => $sha256, 'size' => $size];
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
     * @return array{added: int, changed: int, removed: int, bytes: int} bytes: what a server holding `$before` has to fetch
     */
    public function diff(?self $before): array
    {
        $old = $before?->files ?? [];
        $have = array_flip(array_column($old, 'sha256'));
        $out = ['added' => 0, 'changed' => 0, 'removed' => 0, 'bytes' => 0];
        $fetched = [];
        foreach ($this->files as $path => $file) {
            if (!isset($old[$path])) {
                $out['added']++;
            } elseif ($old[$path]['sha256'] !== $file['sha256']) {
                $out['changed']++;
            }
            if (!isset($have[$file['sha256']]) && !isset($fetched[$file['sha256']])) {
                $fetched[$file['sha256']] = true;
                $out['bytes'] += (int) $file['size'];
            }
        }
        $out['removed'] = count(array_diff_key($old, $this->files));
        return $out;
    }
}
