<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use RuntimeException;

/**
 * File work of the hub: the sha256 of a file, remembered by path, size and
 * time (`var/signage/hub/hashes.json`) so a build reads a large file again
 * only when it changed; folders made and removed.
 *
 * There is no store any more (plan §12.3, E11): a file lies in the folder
 * of the version it came with, `servers/<server>/v<n>/<path>`, and later
 * versions address it there.
 */
final class Files
{
    /** @var array<string, array{0: int, 1: int, 2: string}> path => [size, mtime, sha256] */
    private array $hashes = [];
    private bool $dirty = false;

    public function __construct(public readonly string $cacheFile)
    {
        $known = is_file($cacheFile) ? json_decode((string) file_get_contents($cacheFile), true) : null;
        $this->hashes = is_array($known) ? $known : [];
    }

    /** sha256 of a file, from the cache when size and time are the same. */
    public function hash(string $path): string
    {
        clearstatcache(true, $path);
        $size = (int) filesize($path);
        $time = (int) filemtime($path);
        $known = $this->hashes[$path] ?? null;
        if ($known !== null && $known[0] === $size && $known[1] === $time) {
            return $known[2];
        }
        $hash = (string) hash_file('sha256', $path);
        $this->hashes[$path] = [$size, $time, $hash];
        $this->dirty = true;
        return $hash;
    }

    public function save(): void
    {
        if ($this->dirty) {
            self::ensureDir(dirname($this->cacheFile));
            file_put_contents($this->cacheFile, json_encode($this->hashes, JSON_UNESCAPED_SLASHES));
            $this->dirty = false;
        }
    }

    /** A copy of `$source` at `$target`, never a link: a version folder owns its files. */
    public static function copy(string $source, string $target): void
    {
        self::ensureDir(dirname($target));
        if (!copy($source, $target)) {
            throw new RuntimeException("Cannot copy $source to $target");
        }
    }

    public static function write(string $target, string $content): void
    {
        self::ensureDir(dirname($target));
        if (file_put_contents($target, $content) === false) {
            throw new RuntimeException("Cannot write $target");
        }
    }

    public static function ensureDir(string $dir): void
    {
        if (!is_dir($dir) && !mkdir($dir, 0775, true) && !is_dir($dir)) {
            throw new RuntimeException("Cannot create $dir");
        }
    }

    public static function exclusively(string $hub, callable $change): mixed
    {
        self::ensureDir($hub);
        $lock = @fopen("$hub/.versions.lock", 'c');
        if ($lock === false) {
            throw new RuntimeException('Cannot open the version lock.');
        }
        try {
            if (!flock($lock, LOCK_EX | LOCK_NB)) {
                throw new RuntimeException('Another version operation is in progress. Try again when it finishes.');
            }
            return $change();
        } finally {
            fclose($lock);
        }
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
