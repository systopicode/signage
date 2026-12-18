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
        $settings = self::settings($value['settings'] ?? null);
        return ['id'=>$value['id'], 'key'=>$value['key']] + ($settings === null ? [] : ['settings'=>$settings]) + (($value['canRevoke'] ?? false) === true ? ['canRevoke'=>true] : []);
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
                || !(in_array($row['operation'] ?? null,['Allow USB input','Block USB input'],true)
                    || ($role === 'PLAYER' && $row['port'] === '6-1' && $row['model'] === '1a40:0201'
                        && in_array($row['operation'] ?? null,['Allow PLAYER USB hub','Block PLAYER USB hub'],true)))) return null;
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

    private static function settings(mixed $data): ?array
    {
        if (!is_array($data) || !is_string($data['name'] ?? null) || strlen($data['name'])>320) return null;
        $result = ['name'=>$data['name']];
        foreach (['feeds'=>8,'websites'=>32,'verified'=>32,'internet'=>256] as $key=>$limit) {
            if (!is_array($data[$key] ?? null) || count($data[$key])>$limit) return null;
            $result[$key] = [];
            foreach ($data[$key] as $row) {
                if ($key==='verified') {
                    if (!is_array($row) || !is_string($row['player'] ?? null) || !preg_match('/^[0-9]{4}$/D',$row['player'])
                        || !is_string($row['fingerprint'] ?? null) || !preg_match('/^[a-f0-9]{64}$/D',$row['fingerprint'])) return null;
                    $result[$key][] = ['player'=>$row['player'],'fingerprint'=>$row['fingerprint']];
                    continue;
                }
                if (!is_array($row)) return null;
                if ($key==='internet') {
                    if (!is_string($row['instance'] ?? null) || !preg_match('/^[a-f0-9]{64}$/D',$row['instance'])
                        || !is_string($row['address'] ?? null) || !filter_var($row['address'],FILTER_VALIDATE_IP,FILTER_FLAG_IPV4)) return null;
                    $result[$key][] = ['instance'=>$row['instance'],'address'=>$row['address']];
                    continue;
                }
                if (!is_string($row['host'] ?? null) || !preg_match('/^[a-z0-9.-]{1,253}$/Di',$row['host'])) return null;
                if ($key==='feeds') {
                    if (!is_string($row['name'] ?? null) || !preg_match('/^[a-z][a-z0-9-]{0,31}$/D',$row['name'])
                        || !is_int($row['minutes'] ?? null)) return null;
                    $result[$key][] = ['host'=>$row['host'],'name'=>$row['name'],'minutes'=>$row['minutes'],'failed'=>($row['failed'] ?? false)===true];
                } else {
                    if (!is_string($row['player'] ?? null) || !preg_match('/^[0-9]{4}$/D',$row['player'])) return null;
                    $result[$key][] = ['host'=>$row['host'],'player'=>$row['player'],'stale'=>($row['stale'] ?? false)===true];
                }
            }
        }
        return $result;
    }

    public static function configure(Server $server, int $actor, string $binding, string $operation, array $input): string
    {
        $control = self::serverControl($server);
        $settings = $control['settings'] ?? null;
        if (!$settings || $control['id'] !== $binding) throw new RuntimeException('Refresh the SERVER connection.');
        $fields = match ($operation) {
            'Save SERVER name', 'Remove feed' => ['name'],
            'Save feed' => ['name','url','minutes'],
            'Set PLAYER website' => ['player','url','hosts','fingerprint'],
            'Remove PLAYER website' => ['player'],
            'Revoke internet access' => ['instance','address'],
            'End extended maintenance' => ['player','window'],
            default => throw new RuntimeException('Unknown SERVER setting.'),
        };
        $params = ['role'=>'SERVER','operation'=>$operation];
        foreach ($fields as $field) {
            if (!is_string($input[$field] ?? null)) throw new RuntimeException('Check the SERVER settings.');
            $params[$field] = trim($input[$field]);
        }
        if (isset($params['minutes'])) {
            $params['minutes'] = filter_var($params['minutes'],FILTER_VALIDATE_INT);
            if ($params['minutes'] < 5 || $params['minutes'] > 1440) throw new RuntimeException('Enter 5 to 1440 minutes.');
        }
        if (isset($params['url'])) {
            $url = parse_url($params['url']);
            if (($url['scheme']??'')!=='https' || empty($url['host']) || isset($url['user']) || isset($url['fragment'])
                || ($url['port']??443)!==443 || filter_var($url['host'], FILTER_VALIDATE_IP)
                || !filter_var($params['url'],FILTER_VALIDATE_URL)) throw new RuntimeException('Enter a public HTTPS URL without credentials.');
        }
        if (isset($params['hosts'])) {
            $params['hosts'] = preg_replace('/\s+/', ' ', $params['hosts']);
            if (!in_array(['player'=>$params['player'],'fingerprint'=>$params['fingerprint']],$settings['verified'],true)) throw new RuntimeException('Refresh the list of verified PLAYERS.');
        }
        if (isset($params['window'])) {
            $window = self::grant($server->reported['maintenanceGrant'] ?? null);
            if (!$window || $window['id']!==$params['window'] || $window['player']!==$params['player']) throw new RuntimeException('The maintenance window changed.');
        }
        if (isset($params['instance']) && !in_array(['instance'=>$params['instance'],'address'=>$params['address']],$settings['internet'],true)) {
            throw new RuntimeException('Refresh the device list.');
        }
        if (strlen(json_encode($params, JSON_THROW_ON_ERROR)) > 1080) throw new RuntimeException('Shorten the URL or host list.');
        return self::enqueue($server, null, $control, $actor, 'signage.manage', $params);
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
        $rows = self::view($device, $actor)['values']['usbInputs']
            ?? self::usbInputs($device->reported['usbInputs'] ?? null, $player ? 'PLAYER' : 'SERVER');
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
            $name = trim((string) ($parameters['name'] ?? $player->name));
            if ($name === '' || mb_strlen($name) > 80 || preg_match('/[\p{C}\p{Zl}\p{Zp}]/u', $name)) {
                throw new RuntimeException('Use a PLAYER name with up to 80 printable characters.');
            }
            $parameters = ['name' => $name];
        }
        if ($server === null || $grant === null || !in_array($action, self::ACTIONS, true)) {
            throw new RuntimeException(self::unavailable($player) ?? 'Remote control unavailable. Check the PLAYER connection and SERVER remote control status.');
        }
        return self::enqueue($server, $player, $grant, $actor, $action, $parameters);
    }

    public static function disconnect(Player|Server $device, int $actor): string
    {
        $player = $device instanceof Player ? $device : null;
        $server = $player ? $player->server : $device;
        $control = self::serverControl($server);
        if (!$control) throw new RuntimeException('Connect the SERVER and enable remote control before disconnecting.');
        $params = ['role'=>'SERVER', 'operation'=>'Remove and disconnect '.($player ? 'PLAYER' : 'SERVER')];
        if ($player) {
            $number = DeviceMetrics::deviceId($server->reported, (string) $player->key);
            $matches = array_values(array_filter($control['settings']['verified'] ?? [],
                static fn(array $row): bool => $row['player'] === $number));
            if (count($matches) !== 1) throw new RuntimeException('Check for PLAYERS and verify this device before disconnecting.');
            $params += $matches[0];
        }
        return self::enqueue($server, null, $control, $actor, 'signage.remove', $params,
            ['id'=>(int) $device->id, 'digest'=>hash('sha256', (string) $device->key)]);
    }

    private static function enqueue(Server $server, ?Player $player, array $grant, int $actor, string $action, array $parameters, ?array $removal = null): string
    {
        $dir = self::directory($server);
        return Files::exclusively($dir, static function () use ($dir, $server, $player, $grant, $actor, $action, $parameters, $removal): string {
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
            $reported = $player?->reported ?? [];
            $validatedMode = null;
            if ($action === 'display') {
                $modes = array_column($reported['display_modes'] ?? [], 'key');
                $mode = $parameters['mode'] ?? null;
                if (!$modes || !is_string($mode) || ($mode !== 'auto' && !in_array($mode, $modes, true))
                    || (array_key_exists('rotation', $parameters) && (!isset($reported['display_rotation'])
                        || !in_array($parameters['rotation'], ['0','1','2','3'], true)))
                    || array_diff(array_keys($parameters), ['mode', 'rotation'])) {
                    throw new RuntimeException('Choose a supported PLAYER output mode.');
                }
                $validatedMode = $mode;
            } elseif (!in_array($action, ['label', 'signage.manage', 'signage.remove'], true) && $parameters !== []) {
                throw new RuntimeException('Unexpected PLAYER command parameters.');
            }
            $payload = json_encode(['purpose' => 'signage.maintenance', 'actor' => $actor, 'id' => $id, 'server' => (int) $server->id, 'device' => $grant['player'],
                'target' => hash('sha256', (string) ($player ?? $server)->key), 'grant' => $grant['id'], 'action' => $action,
                'parameters' => (object) $parameters, 'issued' => $now, 'expires' => $expires], JSON_THROW_ON_ERROR);
            Approval::submit($payload, $validatedMode);
            // Keep only the settings needed to reconcile the separate command and status events.
            $expected = match ($action) {
                'pointerOn', 'pointerOff' => ['pointer_visible' => $action === 'pointerOn'],
                'scrollOn', 'scrollOff' => ['page_scrolling' => $action === 'scrollOn'],
                // Linux resolves automatic selection to the actual connector mode.
                'display' => ($parameters['mode'] === 'auto' ? [] : ['preferred_display_mode' => $parameters['mode']])
                    + (isset($parameters['rotation']) ? ['display_rotation' => (int)$parameters['rotation']] : []),
                'label' => ['label' => $parameters['name']],
                'signage.manage' => match ($parameters['operation'] ?? null) {
                    'Save SERVER name' => ['serverName' => $parameters['name']],
                    'Allow USB input', 'Block USB input', 'Allow PLAYER USB hub', 'Block PLAYER USB hub' =>
                        ['usb:'.$parameters['instance'] => strtr($parameters['operation'], ['Allow '=>'Block ', 'Block '=>'Allow '])],
                    default => [],
                },
                default => [],
            };
            // A second interaction can arrive before the first status report.
            $confirmed = ($existing['grant'] ?? null) === $grant['id']
                && $existing['player'] === (int)$player?->id && $existing['actor'] === $actor
                ? ($existing['confirmed'] ?? []) : [];
            self::save($dir, ['confirmed' => $confirmed, 'expected' => $expected, 'id' => $id, 'removal' => $removal, 'player' => (int) $player?->id, 'actor' => $actor, 'action' => $parameters['operation'] ?? $action,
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

    public static function complete(Server $server, string $id, bool $ok, string $image, ?callable $remove = null, bool $disconnect = false): ?array
    {
        $dir = self::directory($server);
        return Files::exclusively($dir, static function () use ($dir, $id, $ok, $image, $remove, $disconnect, $server): ?array {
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
                    // Native PLAYER frames up to DCI 4K in either orientation.
                    || max($dimensions[0], $dimensions[1]) > 4096
                    || $dimensions[0] * $dimensions[1] > 4096 * 2160) {
                    return null;
                }
                $request['image'] = base64_encode($image);
            } elseif ($image !== '') {
                return null;
            }
            if ($disconnect && ($request['action'] !== 'Remove and disconnect SERVER' || empty($request['removal']))) return null;
            if ($ok && isset($request['removal'])) {
                $payload = base64_decode($request['order']['payload'], true);
                $order = json_decode($payload, true, 8, JSON_THROW_ON_ERROR);
                if (!$remove || $order['action'] !== 'signage.remove' || $disconnect !== ($request['action'] === 'Remove and disconnect SERVER')
                    || $order['id'] !== $id || $order['server'] !== (int) $server->id
                    || !hash_equals($order['target'], hash('sha256', (string) $server->key))
                    || Approval::proof($payload) === null || !$remove($request['removal'])) return null;
            }
            if ($ok) {
                // Successful execution releases the controls. Bridge only the telemetry delay.
                foreach ($request['expected'] ?? [] as $field => $value) {
                    // Older pending orders stored just the USB instance. Do not infer access from it.
                    if ($field === 'usbInputs') continue;
                    $request['confirmed'][$field] = [$value, time() + self::ORDER_SECONDS];
                }
                if ($request['action'] === 'display' && !isset($request['expected']['preferred_display_mode'])) {
                    unset($request['confirmed']['preferred_display_mode']);
                }
                unset($request['expected']);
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
        $request['values'] = [];
        $resolved = [];
        $reported = $device->reported;
        foreach ($request['confirmed'] ?? [] as $field => [$value, $until]) {
            if (str_starts_with($field, 'usb:')) {
                // A replacement on the same port never inherits a decision.
                $rows = $request['values']['usbInputs'] ?? self::usbInputs($reported['usbInputs'] ?? null, $player ? 'PLAYER' : 'SERVER');
                $index = array_search(substr($field, 4), array_column($rows ?? [], 'instance'), true);
                if ($index !== false && $until > time() && $rows[$index]['operation'] !== $value) {
                    $rows[$index]['operation'] = $value;
                    $request['values']['usbInputs'] = $rows;
                    continue;
                }
            } else {
                $actual = $field === 'serverName' ? ($grant['settings']['name'] ?? null) : ($reported[$field] ?? null);
                if ($until > time() && $actual !== $value) {
                    $request['values'][$field] = $value;
                    continue;
                }
            }
            $resolved[$field] = [$value, $until];
        }
        if ($resolved) {
            // Retire each confirmed field independently so later local edits win.
            $dir = self::directory($player ? $player->server : $device);
            try {
                Files::exclusively($dir, static function () use ($dir, $request, $resolved) {
                    $current = self::read($dir);
                    if (($current['id'] ?? null) !== $request['id']) return;
                    foreach ($resolved as $field => $entry) {
                        if (($current['confirmed'][$field] ?? null) === $entry) unset($current['confirmed'][$field]);
                    }
                    self::save($dir, $current);
                });
            } catch (RuntimeException) {
                // A concurrent write wins. A subsequent render can reconcile again.
            }
        }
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
