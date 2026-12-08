<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use RuntimeException;

/**
 * The files of all versions, once each: `var/signage/store/<sha256>`. A
 * version links its files from here (a hard link, a copy where links do
 * not work), so ten versions of three gigabytes of video cost three.
 *
 * The hash of a file is remembered by path, size and time
 * (`store/hashes.json`): a build reads a large file again only when it
 * changed.
 */
final class Store
{
    /** @var array<string, array{0: int, 1: int, 2: string}> path => [size, mtime, sha256] */
    private array $hashes = [];
    private bool $dirty = false;

    public function __construct(public readonly string $dir)
    {
        if (!is_dir($dir) && !mkdir($dir, 0775, true) && !is_dir($dir)) {
            throw new RuntimeException("Cannot create the store $dir");
        }
        $known = is_file("$dir/hashes.json") ? json_decode((string) file_get_contents("$dir/hashes.json"), true) : null;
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

    /** Puts a file into the store (once) and links it to `$target`. @return string its sha256 */
    public function place(string $source, string $target): string
    {
        $hash = $this->hash($source);
        $stored = "$this->dir/$hash";
        if (!is_file($stored)) {
            $part = "$stored.part";
            if (!copy($source, $part) || !rename($part, $stored)) {
                @unlink($part);
                throw new RuntimeException("Cannot store $source");
            }
        }
        self::ensureDir(dirname($target));
        if (!@link($stored, $target) && !copy($stored, $target)) {
            throw new RuntimeException("Cannot place $target");
        }
        return $hash;
    }

    /** Content the builder made (a layer, structure.json): into the store (once), linked to `$target`. @return string its sha256 */
    public function placeContent(string $content, string $target): string
    {
        $hash = hash('sha256', $content);
        $stored = "$this->dir/$hash";
        if (!is_file($stored)) {
            $part = "$stored.part";
            if (file_put_contents($part, $content) === false || !rename($part, $stored)) {
                @unlink($part);
                throw new RuntimeException("Cannot store $target");
            }
        }
        self::ensureDir(dirname($target));
        if (!@link($stored, $target) && !copy($stored, $target)) {
            throw new RuntimeException("Cannot place $target");
        }
        return $hash;
    }

    public function save(): void
    {
        if ($this->dirty) {
            file_put_contents("$this->dir/hashes.json", json_encode($this->hashes, JSON_UNESCAPED_SLASHES));
            $this->dirty = false;
        }
    }

    public static function ensureDir(string $dir): void
    {
        if (!is_dir($dir) && !mkdir($dir, 0775, true) && !is_dir($dir)) {
            throw new RuntimeException("Cannot create $dir");
        }
    }
}
