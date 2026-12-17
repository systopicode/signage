<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

use RuntimeException;
use Systopic\System\Auth\Approval;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Files;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

/** A bounded mailbox for explicit, short-lived site maintenance. */
final class Maintenance
{
    public const MAX_IMAGE = 768 * 1024;
    private const ORDER_SECONDS = 40;
    public const RESULT_SECONDS = 300;
    public const ACTIONS = ['screenshot', 'startDemo', 'endDemo', 'display', 'scrollOn', 'scrollOff', 'pointerOn', 'pointerOff', 'reload', 'play', 'label'];

    public static function matchMode(array $modes, string $width, string $height, string $hz): string
    {
        if (!preg_match('~^[1-9][0-9]{0,4}$~D', $width) || !preg_match('~^[1-9][0-9]{0,4}$~D', $height)
            || !preg_match('~^[1-9][0-9]{0,3}(?:[.,][0-9]{1,3})?$~D', $hz)) {
            return '';
        }
        $rate = (int) round((float) str_replace(',', '.', $hz) * 1000);
        foreach ($modes as $mode) {
            if ($mode['width'] === (int) $width && $mode['height'] === (int) $height && $mode['millihertz'] === $rate) {
                return $mode['key'];
            }
        }
        return '';
    }

    public static function grant(mixed $value): ?array
    {
        $now = time();
        if (!is_array($value) || !is_string($value['id'] ?? null) || !preg_match('~^[0-9a-f]{32}$~D', $value['id'])
            || !is_string($value['player'] ?? null) || !preg_match('~^[0-9]{4}$~D', $value['player'])
            || !is_int($value['until'] ?? null) || $value['until'] <= $now || $value['until'] > $now + 600
            || !is_string($value['key'] ?? null) || !preg_match('~^[0-9a-f]{64}$~D', $value['key'])) {
            return null;
        }
        return array_intersect_key($value, array_flip(['id', 'player', 'until', 'key']));
    }

    public static function remote(mixed $value): ?array
    {
        if (!is_array($value) || !is_string($value['id'] ?? null) || !preg_match('/^[a-f0-9]{32}$/D', $value['id'])
            || !is_string($value['key'] ?? null) || !preg_match('/^[a-f0-9]{64}$/D', $value['key'])) return null;
        return ['id'=>$value['id'], 'key'=>$value['key']] + (($value['canRevoke'] ?? false) === true ? ['canRevoke'=>true] : []);
    }

    /** Diagnostic only. Neither reported fingerprint is a source of trust. */
    public static function unavailable(Player $player): ?string
    {
        $server = $player->server?->reported['projectFingerprint'] ?? null;
        $device = $player->reported['projectFingerprint'] ?? null;
        if ($server === 'missing') return 'SERVER setup incomplete. Install the public project key on the SERVER.';
        if ($device === 'missing') return 'PLAYER setup incomplete. Install the public project key on the PLAYER.';
        if ($server && $device && $server !== $device) return 'The SERVER and PLAYER belong to different projects. Check the installation.';
        return null;
    }

    public static function target(Player $player): ?array
    {
        if (self::unavailable($player)) return null;
        $server = $player->server;
        if (!$server?->contentOnly || !Intake::playerOnline($player) || $server->lastSeen === null
            || time() - $server->lastSeen->getTimestamp() > Intake::ONLINE_SECONDS) {
            return null;
        }
        $grant = self::grant($server->reported['maintenanceGrant'] ?? null);
        $routes = ScreenshotRoutes::validate($server->reported['screenshotRoutes'] ?? null);
        $digest = hash('sha256', (string) $player->key);
        $number = $routes['players'][$digest] ?? null;
        if (!$number) return null;
        if (!$grant || $number !== $grant['player']) {
            $remote = self::remote($server->reported['remoteControl'] ?? null);
            if (!$remote) return null;
            $grant = $remote + ['player'=>$number, 'routine'=>true, 'until'=>PHP_INT_MAX];
        }
        // A stale local key must not make the controls appear ready. Never generate one on a read.
        $secret = @file_get_contents(self::directory($server).'/signing.key');
        return is_string($secret) && strlen($secret) === SODIUM_CRYPTO_SIGN_SECRETKEYBYTES
            && hash_equals($grant['key'], bin2hex(sodium_crypto_sign_publickey_from_secretkey($secret))) ? $grant : null;
    }

    public static function setup(Server $server): string
    {
        $directory = self::directory($server);
        return Files::exclusively($directory, static function () use ($server, $directory): string {
            $secret = self::secret($directory);
            return json_encode(['server' => (int) $server->id,
                'key' => bin2hex(sodium_crypto_sign_publickey_from_secretkey($secret))], JSON_THROW_ON_ERROR);
        });
    }

    /** Only attachment-specific choices reported by the appliance are actionable. */
    public static function usbInputs(mixed $rows, string $role): ?array
    {
        if (!is_array($rows) || !array_is_list($rows) || count($rows)>12) return null;
        $safe = [];
        foreach ($rows as $row) {
            if (!is_array($row) || count($row)!==5 || ($row['role'] ?? null)!==$role
                || !is_string($row['port'] ?? null) || strlen($row['port'])>24
                || !preg_match('/^[0-9]+-[0-9]+(?:[.][0-9]+)*$/D',$row['port'])
                || !is_string($row['model'] ?? null) || !preg_match('/^[a-f0-9]{4}:[a-f0-9]{4}$/D',$row['model'])
                || !is_string($row['instance'] ?? null) || !preg_match('/^[a-f0-9]{64}$/D',$row['instance'])
                || !in_array($row['operation'] ?? null,['Allow USB input','Block USB input'],true)) return null;
            $safe[] = $row;
        }
        return $safe;
    }

    public static function serverControl(Server $server): ?array
    {
        $number = ScreenshotRoutes::validate($server->reported['screenshotRoutes'] ?? null)['server'] ?? null;
        $control = self::remote($server->reported['remoteControl'] ?? null);
        if (!$server->contentOnly || !$control || !$number || !$server->lastSeen
            || time()-$server->lastSeen->getTimestamp() > Intake::ONLINE_SECONDS) return null;
        return $control + ['player'=>$number, 'until'=>PHP_INT_MAX];
    }

    public const REVOKE = 'Disable remote control';

    public static function revoke(Server $server, int $actor, string $binding): string
    {
        $control = self::serverControl($server);
        if (empty($control['canRevoke']) || $control['id'] !== $binding) {
            throw new RuntimeException('Check the current maintenance connection on the SERVER.');
        }
        return self::enqueue($server, null, $control, $actor, 'signage.manage',
            ['role'=>'SERVER', 'operation'=>self::REVOKE]);
    }

    public static function usb(Player|Server $device, int $actor, string $instance, string $operation): string
    {
        $player = $device instanceof Player ? $device : null;
        $server = $player ? $player->server : $device;
        $grant = $player ? self::target($player) : self::serverControl($device);
        if (!$server || !$grant) throw new RuntimeException('USB control unavailable. Check the connection and remote access.');
        $rows = self::usbInputs($device->reported['usbInputs'] ?? null, $player ? 'PLAYER' : 'SERVER');
        foreach ($rows ?? [] as $row) {
            if ($row['instance'] === $instance && $row['operation'] === $operation) {
                return self::enqueue($server, $player, $grant, $actor, 'signage.manage', $row);
            }
        }
        throw new RuntimeException('USB input changed. Refresh the device and check the port.');
    }

    public static function queue(Player $player, int $actor, string $action, array $parameters): string
    {
        $server = $player->server;
        $grant = self::target($player);
        if (in_array($action, ['pointerOn','pointerOff'], true) && !is_bool($player->reported['pointer_visible'] ?? null)) {
            throw new RuntimeException('This PLAYER has not reported mouse pointer control.');
        }
        if (in_array($action, ['scrollOn', 'scrollOff', 'pointerOn', 'pointerOff', 'reload', 'play', 'label'], true)
            && ($player->reported['playback_controls'] ?? false) !== true) {
            throw new RuntimeException('This PLAYER has not reported playback controls.');
        }
        if ($action === 'label') {
            $name = trim((string) $player->name);
            if ($name === '' || mb_strlen($name) > 80 || preg_match('/[\p{C}\p{Zl}\p{Zp}]/u', $name)) {
                throw new RuntimeException('Use a saved PLAYER name with up to 80 printable characters.');
            }
            $parameters = ['name' => $name];
        }
        if ($server === null || $grant === null || !in_array($action, self::ACTIONS, true)) {
            throw new RuntimeException('Open maintenance for this PLAYER in SERVER Config first.');
        }
        return self::enqueue($server, $player, $grant, $actor, $action, $parameters);
    }

    private static function enqueue(Server $server, ?Player $player, array $grant, int $actor, string $action, array $parameters): string
    {
        $dir = self::directory($server);
        return Files::exclusively($dir, static function () use ($dir, $server, $player, $grant, $actor, $action, $parameters): string {
            $now = time();
            if ($grant['until'] <= $now + 5 || !hash_equals($grant['key'],
                bin2hex(sodium_crypto_sign_publickey_from_secretkey($secret = self::secret($dir))))) {
                throw new RuntimeException('The local maintenance window has expired or uses a different signing key.');
            }
            $existing = self::read($dir);
            if (($existing['state'] ?? null) === 'pending' && $existing['expires'] > $now) {
                throw new RuntimeException('This SERVER already has a maintenance request in progress.');
            }
            $id = bin2hex(random_bytes(16));
            $expires = min($now + self::ORDER_SECONDS, $grant['until']);
            $payload = json_encode(['purpose' => 'signage.maintenance', 'actor' => $actor, 'id' => $id, 'server' => (int) $server->id, 'device' => $grant['player'],
                'target' => hash('sha256', (string) ($player ?? $server)->key), 'grant' => $grant['id'], 'action' => $action,
                'parameters' => (object) $parameters, 'issued' => $now, 'expires' => $expires], JSON_THROW_ON_ERROR);
            $reported = $player?->reported ?? [];
            $currentMode = $action === 'display' && isset($reported['display_rotation']) && !empty($reported['display_modes'])
                ? ($reported['preferred_display_mode'] ?? 'auto') : null;
            if (isset($grant['routine']) && $action !== 'signage.manage' && !\Systopic\System\Auth\ApprovalPolicy::routineOrder(
                json_decode($payload, true, 8, JSON_THROW_ON_ERROR), $currentMode)) {
                throw new RuntimeException('Open extended maintenance for this PLAYER in SERVER Config first.');
            }
            Approval::submit($payload, $currentMode);
            self::save($dir, ['id' => $id, 'player' => (int) $player?->id, 'actor' => $actor, 'action' => $parameters['operation'] ?? $action,
                'grant' => $grant['id'], 'state' => 'pending', 'expires' => $expires, 'keep' => $expires + self::RESULT_SECONDS,
                'order' => ['payload' => base64_encode($payload), 'signature' => bin2hex(sodium_crypto_sign_detached($payload, $secret))]]);
            return $id;
        });
    }

    public static function order(Server $server): ?array
    {
        $dir = self::directory($server);
        if (!is_file("$dir/request.json")) {
            return null;
        }
        return Files::exclusively($dir, static function () use ($dir): ?array {
            $request = self::read($dir);
            if (($request['keep'] ?? 0) <= time()) {
                if (is_file("$dir/request.json")) unlink("$dir/request.json");
                return null;
            }
            if ($request['state'] !== 'pending' || $request['expires'] <= time()) return null;
            $order = $request['order'];
            try {
                $proof = Approval::proof(base64_decode($order['payload'], true));
            } catch (\RuntimeException | \JsonException) {
                return null;
            }
            return $proof === null ? null : $order + ['approval' => $proof];
        });
    }

    public static function complete(Server $server, string $id, bool $ok, string $image): ?array
    {
        $dir = self::directory($server);
        return Files::exclusively($dir, static function () use ($dir, $id, $ok, $image): ?array {
            $request = self::read($dir);
            if (($request['id'] ?? null) !== $id || ($request['state'] ?? '') !== 'pending' || $request['expires'] <= time()) {
                return null;
            }
            if ($ok && $request['action'] === 'screenshot') {
                if (strlen($image) > self::MAX_IMAGE || !str_starts_with($image, "\xff\xd8\xff") || !str_ends_with($image, "\xff\xd9")) {
                    return null;
                }
                $dimensions = @getimagesizefromstring($image);
                if ($dimensions === false || $dimensions[2] !== IMAGETYPE_JPEG || min($dimensions[0], $dimensions[1]) < 1
                    || max($dimensions[0], $dimensions[1]) > 1600) {
                    return null;
                }
                $request['image'] = base64_encode($image);
            } elseif ($image !== '') {
                return null;
            }
            $request['state'] = $ok ? 'applied' : 'failed';
            $request['keep'] = time() + self::RESULT_SECONDS;
            unset($request['order']);
            self::save($dir, $request);
            return $request;
        });
    }

    public static function view(Player|Server $device, int $actor): ?array
    {
        $player = $device instanceof Player ? $device : null;
        $grant = $player ? self::target($player) : self::serverControl($device);
        if (!$grant) return null;
        $request = self::read(self::directory($player ? $player->server : $device));
        if (($request['grant'] ?? null) !== $grant['id']) return null;
        if (($request['actor'] ?? null) !== $actor || ($request['player'] ?? null) !== (int) $player?->id
            || $request['keep'] <= time()) return null;
        if ($request['state'] === 'pending' && $request['expires'] <= time()) $request['state'] = 'expired';
        return $request;
    }

    private static function secret(string $directory): string
    {
        $path = "$directory/signing.key";
        if (!is_file($path)) {
            self::write($path, sodium_crypto_sign_secretkey(sodium_crypto_sign_keypair()));
        }
        $secret = file_get_contents($path);
        if ($secret === false || strlen($secret) !== SODIUM_CRYPTO_SIGN_SECRETKEYBYTES) {
            throw new RuntimeException('The CMS maintenance signing key is unavailable.');
        }
        return $secret;
    }

    private static function directory(Server $server): string
    {
        return Builder::workDir() . '/maintenance/' . (int) $server->id;
    }

    private static function read(string $directory): array
    {
        $raw = @file_get_contents("$directory/request.json");
        $value = $raw === false ? null : json_decode($raw, true);
        return is_array($value) ? $value : [];
    }

    private static function save(string $directory, array $request): void
    {
        self::write("$directory/request.json", json_encode($request, JSON_THROW_ON_ERROR));
    }

    private static function write(string $path, string $value): void
    {
        $tmp = tempnam(dirname($path), '.maintenance-');
        if ($tmp === false) throw new RuntimeException('The maintenance mailbox is unavailable.');
        try {
            if (!chmod($tmp, 0600) || file_put_contents($tmp, $value) !== strlen($value) || !rename($tmp, $path)) {
                throw new RuntimeException('The maintenance mailbox is unavailable.');
            }
        } finally {
            if (is_file($tmp)) unlink($tmp);
        }
    }
}
