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
        return !$server->standalone && $server->hub?->type === Hub::LOCAL && $server->lastSeen === null
            && str_starts_with(Endpoint::url(), 'https://');
    }

    public static function disconnect(Server $server, callable $save): void
    {
        if ($server->hub?->type !== Hub::LOCAL || !$server->contentOnly) {
            throw new RuntimeException('Only a managed SERVER can disconnect.');
        }
        $directory = self::directory();
        Files::exclusively($directory, static function () use ($directory, $server, $save): void {
            $id = (int) $server->id;
            foreach (["$directory/$id.json", "$directory/players/$id/start.json", "$directory/players/$id/confirm.json"] as $file) {
                if (is_file($file) && !unlink($file)) {
                    throw new RuntimeException('Could not clear previous pairing requests.');
                }
            }
            $server->key = \Systopic\Signage\Tables\Servers\Operator::newKey();
            $server->lastSeen = null;
            $server->report = null;
            $save($server);
        });
    }

    public static function issue(Server $server, ?string &$short = null): string
    {
        $id = (int) $server->id;
        $directory = self::directory();
        return Files::exclusively($directory, static function () use ($directory, $id, &$short): string {
            $path = "$directory/$id.json";
            foreach (glob("$directory/*.json") ?: [] as $old) {
                if (filemtime($old) <= time() - self::LIFETIME) {
                    unlink($old);
                }
            }
            $previous = self::read($path);
            if (($previous['used'] ?? false) && ($previous['until'] ?? 0) > time()) {
                throw new RuntimeException('The link was already used. Wait for the SERVER to check in before trying again.');
            }
            $secret = bin2hex(random_bytes(24));
            $digits = sprintf('%012d', random_int(0, 999999999999));
            $short = "$id-$digits";
            Files::write($path, json_encode(['short' => password_hash($digits, PASSWORD_DEFAULT), 'tries' => 5, 'hash' => hash('sha256', $secret), 'until' => time() + self::LIFETIME], JSON_THROW_ON_ERROR));
            return Endpoint::url() . "#$id-$secret";
        });
    }

    public static function redeem(string $code, callable $serverOf): ?array
    {
        if (preg_match('~^([1-9][0-9]{0,9})-([a-f0-9]{48}|[0-9]{12})$~D', $code, $parts) !== 1) {
            return null;
        }
        $directory = self::directory();
        $path = "$directory/{$parts[1]}.json";
        if (!is_file($path)) {
            return null;
        }
        return Files::exclusively($directory, static function () use ($path, $parts, $serverOf): ?array {
            $grant = self::read($path);
            if (($grant['until'] ?? 0) <= time() || ($grant['used'] ?? false)) {
                return null;
            }
            if (strlen($parts[2]) === 12) {
                if (($grant['tries'] ?? 0) <= 0) return null;
                if (!password_verify($parts[2], $grant['short'])) {
                    --$grant['tries'];
                    Files::write($path, json_encode($grant, JSON_THROW_ON_ERROR));
                    return null;
                }
            } elseif (!hash_equals((string) ($grant['hash'] ?? ''), hash('sha256', $parts[2]))) {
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

    public static function requests(mixed $requests): array
    {
        $valid = [];
        foreach (array_slice(is_array($requests) ? $requests : [], 0, 32, true) as $device => $token) {
            if (preg_match('~^[0-9]{4}$~D', (string) $device) && is_string($token) && preg_match('~^[a-f0-9]{32}$~D', $token)) {
                $valid[$device] = $token;
            }
        }
        return $valid;
    }

    public static function start(Server $server, string $device): void
    {
        $id = self::requests($server->reported['pairReady'] ?? null)[$device] ?? null;
        if (!$server->contentOnly || !$id || !$server->lastSeen
            || time() - $server->lastSeen->getTimestamp() > Intake::ONLINE_SECONDS
            || isset(self::requests($server->reported['pairRequests'] ?? null)[$device])) {
            throw new RuntimeException('PLAYER unavailable.');
        }
        $dir = self::directory() . '/players/' . (int) $server->id;
        Files::exclusively($dir, static function () use ($dir, $device, $id): void {
            $file = "$dir/start.json";
            if ((self::read($file)['until'] ?? 0) > time()) throw new RuntimeException('Request pending.');
            Files::write($file, json_encode(compact('device','id') + ['until'=>time()+60], JSON_THROW_ON_ERROR));
            chmod($file, 0600);
        });
    }

    public static function takeStart(Server $server, array $report): ?array
    {
        $dir = self::directory() . '/players/' . (int) $server->id;
        $file = "$dir/start.json";
        if (!is_file($file)) return null;
        return Files::exclusively($dir, static function () use ($report, $file): ?array {
            $order = self::read($file);
            if (!$order || !unlink($file) || $order['until'] <= time()
                || (self::requests($report['pairReady'] ?? null)[$order['device']] ?? null) !== $order['id']) return null;
            return $order;
        });
    }

    public static function confirm(Server $server, string $device, string $code): void
    {
        $token = self::requests($server->reported['pairRequests'] ?? null)[$device] ?? null;
        if (!$server->contentOnly || !$token || !preg_match('~^[0-9]{8}$~D', $code)
            || !$server->lastSeen || time() - $server->lastSeen->getTimestamp() > Intake::ONLINE_SECONDS) {
            throw new RuntimeException('Request a new code in PLAYER Config.');
        }
        $dir = self::directory() . '/players/' . (int) $server->id;
        Files::exclusively($dir, static function () use ($dir, $device, $token, $code): void {
            $file = "$dir/confirm.json";
            if ((self::read($file)['until'] ?? 0) > time()) {
                throw new RuntimeException('Waiting for the previous confirmation. Try again shortly.');
            }
            Files::write($file, json_encode(['device' => $device, 'id' => $token, 'until' => time()+40,
                'proof' => hash('sha256', "$token:$code")], JSON_THROW_ON_ERROR));
            chmod($file, 0600);
        });
    }

    public static function takeConfirmation(Server $server, array $report): ?array
    {
        $dir = self::directory() . '/players/' . (int) $server->id;
        $file = "$dir/confirm.json";
        if (!is_file($file)) return null;
        return Files::exclusively($dir, static function () use ($report, $file): ?array {
            $order = self::read($file);
            if (!$order || !unlink($file) || $order['until'] <= time()
                || ($report['pairRequests'][$order['device']] ?? null) !== $order['id']) return null;
            return $order;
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
