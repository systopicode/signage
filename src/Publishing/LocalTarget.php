<?php

declare(strict_types=1);

namespace Systopic\Signage\Publishing;

use FilesystemIterator;
use InvalidArgumentException;
use RuntimeException;

/** Publishes a finished export into a private, versioned directory on the CMS host. */
final class LocalTarget
{
    private readonly string $root;

    public function __construct(string $root, string $documentRoot)
    {
        $this->root = self::directory($root);
        $webRoot = self::directory($documentRoot);
        if (self::overlap($this->root, $webRoot)) {
            throw new InvalidArgumentException('The publishing directory must be separate from the web document root.');
        }
    }

    /** Returns the completed release directory. Retrying with identical files is safe. */
    public function publish(string $source, string $site, string $version): string
    {
        self::validateName($site, 'Site');
        self::validateName($version, 'Version');
        $source = self::directory($source);
        if (self::overlap($source, $this->root)) {
            throw new InvalidArgumentException('The finished export and the publishing directory must be separate.');
        }

        $siteDirectory = $this->root . DIRECTORY_SEPARATOR . $site;
        self::makeDirectory($siteDirectory);
        $lockPath = $siteDirectory . DIRECTORY_SEPARATOR . '.publish.lock';
        if (is_link($lockPath)) {
            throw new RuntimeException('The publishing lock must not be a symbolic link.');
        }
        $lock = @fopen($lockPath, 'c');
        if ($lock === false) {
            throw new RuntimeException('Could not open the publishing lock.');
        }

        $stage = null;
        try {
            if (!flock($lock, LOCK_EX)) {
                throw new RuntimeException('Could not lock the publishing directory.');
            }
            $release = $siteDirectory . DIRECTORY_SEPARATOR . $version;
            clearstatcache(true, $release);
            if (is_link($release) || (file_exists($release) && !is_dir($release))) {
                throw new RuntimeException('The release path is occupied by something other than a directory.');
            }
            if (is_dir($release)) {
                $files = self::snapshot($source);
                if (array_filter($files) === []) {
                    throw new InvalidArgumentException('The export does not contain any files.');
                }
                if ($files === self::snapshot($release)) {
                    return $release;
                }
                throw new RuntimeException('This version already contains different files. Choose a new version.');
            }

            $temporary = $siteDirectory . DIRECTORY_SEPARATOR . '.incoming-' . bin2hex(random_bytes(12));
            if (!@mkdir($temporary, 0750)) {
                throw new RuntimeException('Could not create the temporary release directory.');
            }
            $stage = $temporary;
            if (self::copyTree($source, $stage) === 0) {
                throw new InvalidArgumentException('The export does not contain any files.');
            }

            // Same filesystem: consumers can only see the version after the whole tree is in place.
            if (!@rename($stage, $release)) {
                throw new RuntimeException('Could not put the finished release in place.');
            }
            $stage = null;
            return $release;
        } finally {
            try {
                if ($stage !== null) {
                    self::removeTemporaryTree($stage);
                }
            } finally {
                fclose($lock);
            }
        }
    }

    private static function directory(string $path): string
    {
        $resolved = $path === '' ? false : realpath($path);
        if ($resolved === false || !is_dir($resolved)) {
            throw new InvalidArgumentException("Directory does not exist: $path");
        }
        return $resolved;
    }

    private static function overlap(string $left, string $right): bool
    {
        $left = rtrim($left, DIRECTORY_SEPARATOR) . DIRECTORY_SEPARATOR;
        $right = rtrim($right, DIRECTORY_SEPARATOR) . DIRECTORY_SEPARATOR;
        return str_starts_with($left, $right) || str_starts_with($right, $left);
    }

    private static function validateName(string $name, string $label): void
    {
        if (!preg_match('/\A[a-zA-Z0-9][a-zA-Z0-9._-]{0,126}\z/', $name)) {
            throw new InvalidArgumentException("$label must be a single name containing letters, digits, dots, underscores or hyphens.");
        }
    }

    private static function makeDirectory(string $path): void
    {
        if (is_link($path) || (!is_dir($path) && !@mkdir($path, 0750) && !is_dir($path))) {
            throw new RuntimeException("Could not use the release directory: $path");
        }
    }

    private static function copyTree(string $source, string $destination): int
    {
        $count = 0;
        foreach (new FilesystemIterator($source, FilesystemIterator::SKIP_DOTS) as $entry) {
            $name = $entry->getFilename();
            $path = $entry->getPathname();
            $target = $destination . DIRECTORY_SEPARATOR . $name;
            if ($entry->isLink()) {
                throw new InvalidArgumentException("Symbolic links are not supported in a release: $path");
            }
            if ($entry->isDir()) {
                self::makeDirectory($target);
                $count += self::copyTree($path, $target);
                continue;
            }
            if (!$entry->isFile() || !@copy($path, $target) || !@chmod($target, 0640)) {
                throw new RuntimeException("Could not copy the release file: $path");
            }
            ++$count;
        }
        return $count;
    }

    /** @return array<string, string|null> Regular files by SHA-256, directories by null. */
    private static function snapshot(string $directory): array
    {
        $entries = [];
        foreach (new FilesystemIterator($directory, FilesystemIterator::SKIP_DOTS) as $entry) {
            $name = $entry->getFilename();
            $path = $entry->getPathname();
            if ($entry->isLink()) {
                throw new InvalidArgumentException("Symbolic links are not supported in a release: $path");
            }
            if ($entry->isDir()) {
                $entries[$name] = null;
                foreach (self::snapshot($path) as $child => $hash) {
                    $entries[$name . '/' . $child] = $hash;
                }
                continue;
            }
            $digest = $entry->isFile() ? @hash_file('sha256', $path) : false;
            if ($digest === false) {
                throw new RuntimeException("Could not read the release file: $path");
            }
            $entries[$name] = $digest;
        }
        ksort($entries, SORT_STRING);
        return $entries;
    }

    private static function removeTemporaryTree(string $directory): void
    {
        foreach (new FilesystemIterator($directory, FilesystemIterator::SKIP_DOTS) as $entry) {
            $path = $entry->getPathname();
            if ($entry->isDir() && !$entry->isLink()) {
                self::removeTemporaryTree($path);
            } elseif (!@unlink($path)) {
                throw new RuntimeException("Could not remove the temporary file: $path");
            }
        }
        if (!@rmdir($directory)) {
            throw new RuntimeException("Could not remove the temporary directory: $directory");
        }
    }
}
