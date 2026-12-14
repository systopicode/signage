<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

use RuntimeException;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Files;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Servers\Model as Server;

/** Short-lived, one-use links for the CMS's own hub. The bearer is kept only in the browser. */
final class Pairing
{
    private const LIFETIME = 600;

    public static function available(Server $server): bool
    {
        return $server->hub?->type === Hub::LOCAL && $server->lastSeen === null
            && str_starts_with(Endpoint::url(), 'https://');
    }

    public static function issue(Server $server): string
    {
        $id = (int) $server->id;
        $directory = self::directory();
        return Files::exclusively($directory, static function () use ($directory, $id): string {
            $path = "$directory/$id.json";
            foreach (glob("$directory/*.json") ?: [] as $old) {
                if (filemtime($old) <= time() - self::LIFETIME) {
                    unlink($old);
                }
            }
            $previous = self::read($path);
            if (($previous['used'] ?? false) && ($previous['until'] ?? 0) > time()) {
                throw new RuntimeException('The link was already used. Wait for the server to check in before trying again.');
            }
            $secret = bin2hex(random_bytes(24));
            Files::write($path, json_encode(['hash' => hash('sha256', $secret), 'until' => time() + self::LIFETIME], JSON_THROW_ON_ERROR));
            return Endpoint::url() . "#$id-$secret";
        });
    }

    public static function redeem(string $code, callable $serverOf): ?array
    {
        if (preg_match('~^([1-9][0-9]{0,9})-([a-f0-9]{48})$~D', $code, $parts) !== 1) {
            return null;
        }
        $directory = self::directory();
        $path = "$directory/{$parts[1]}.json";
        if (!is_file($path)) {
            return null;
        }
        return Files::exclusively($directory, static function () use ($path, $parts, $serverOf): ?array {
            $grant = self::read($path);
            if (($grant['until'] ?? 0) <= time() || ($grant['used'] ?? false)
                || !hash_equals((string) ($grant['hash'] ?? ''), hash('sha256', $parts[2]))) {
                return null;
            }
            $server = $serverOf((int) $parts[1]);
            if ($server === null || !self::available($server)) {
                return null;
            }
            Files::write($path, json_encode(['used' => true, 'until' => $grant['until']], JSON_THROW_ON_ERROR));
            return ['key' => (string) $server->key, 'protocol' => Endpoint::PROTOCOL, 'server' => ['id' => (int) $server->id]];
        });
    }

    private static function read(string $path): array
    {
        $data = is_file($path) ? json_decode((string) file_get_contents($path), true) : null;
        return is_array($data) ? $data : [];
    }

    private static function directory(): string
    {
        return Builder::workDir() . '/pairing';
    }
}
