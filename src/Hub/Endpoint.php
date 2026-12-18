<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

use DateTimeImmutable;
use Systopic\Db\Scope;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Http\Send;
use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\Signage\Tables\Commands\Model as Command;
use Systopic\Signage\Tables\Commands\Operator as CommandOperator;
use Systopic\Signage\Tables\Events\Operator as EventOperator;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Versions\Model as Version;

/**
 * Hub protocol v1 — what the agent on a server speaks (plan §5–§7). The CMS
 * answers it itself for hubs of type `local`; a hub of type `server` (Lars)
 * answers the same towards its servers.
 *
 *   <root>signage/hub/v1/<call>          header X-Signage-Key: <server key>
 *
 *   POST status            body: the report of the agent (below)
 *                          answer: what the server is to do (below)
 *   GET  manifest/<n>      manifest.json of its version n: every file with sha256,
 *                          size and `v` (format 2) — the server plays it at /v<v>/<path>
 *   GET  file/<sha256>     a file of the version it is to hold or play; Range
 *
 * Report:  {"protocol":1, "agent":"0.2.0", "active":2, "versions":[1,2],
 *           "transfer":{"version":3,"files":12,"filesDone":4,"bytes":…,"bytesDone":…}|null,
 *           "error":null|"…", "disk":{"free":…,"total":…},
 *           "players":{"<key>":{"online":true,"url":"/insel_01/","error":null,"time":"…"}},
 *           "unknown":["<key of a player not in the active version>"],
 *           "done":[{"id":12,"ok":true,"message":"…"}]}
 * Answer:  {"protocol":1, "server":{"id":1,"name":"…"},
 *           "deliver":{"version":3,"contentHash":"…","files":336,"size":…}|null,
 *           "activate":3|null, "poll":10,
 *           "versions":[2,3] (what the hub still has; a held version not in it is dropped),
 *           "commands":[{"id":12,"command":"reboot|restart|reload|identify|screenOff|screenOn|stop","player":"<key>"|null,
 *                        "created":<unix time>}]}   (stop: only the DEV daemon, Gui\DevServer)
 *
 * A command goes out with every answer until a report names it in `done`:
 * the agent remembers what it did and does not repeat it.
 *
 * The key is the only credential: the agent sends it over the VPN, or on a
 * LAN for `local`. Unknown key: 403.
 */
final class Endpoint
{
    public const PREFIX = 'signage/hub/v1/';
    public const PROTOCOL = 1;
    /** Seconds between two reports. */
    public const POLL = 10;
    private const MAX_REPORT_BYTES = 1024 * 1024;

    public static function claims(string $path): bool
    {
        return str_starts_with(ltrim($path, '/'), self::PREFIX);
    }

    /** The address an agent is configured with. */
    public static function url(): string
    {
        return rtrim((string) \http::$siteUrl, '/') . '/' . self::PREFIX;
    }

    public static function handle(string $path): never
    {
        $call = substr(ltrim($path, '/'), strlen(self::PREFIX));
        $method = strtoupper((string) ($_SERVER['REQUEST_METHOD'] ?? 'GET'));
        if (preg_match('~^standalone/([1-9][0-9]{0,9})/$~D', $call, $match)) {
            Standalone::handle((int) $match[1], $method);
        }
        if ($call === 'pair' && $method === 'POST') {
            if (!str_starts_with(self::url(), 'https://')
                || !preg_match('~^application/json(?:;|$)~i', (string) ($_SERVER['CONTENT_TYPE'] ?? ''))) {
                Send::json(['error' => 'pairing requires HTTPS and JSON'], 400);
            }
            $raw = (string) file_get_contents('php://input', false, null, 0, 257);
            $body = strlen($raw) <= 256 ? json_decode($raw, true, 4) : null;
            $code = is_array($body) ? ($body['code'] ?? null) : null;
            try {
                $result = is_string($code)
                    ? Pairing::redeem($code, static fn(int $id): ?Server => Devices::of(Scope::default())->server($id))
                    : null;
            } catch (\RuntimeException) {
                Send::json(['error' => 'pairing busy'], 503);
            }
            if ($result === null) {
                Send::json(['error' => 'invalid or expired pairing link'], 403);
            }
            self::includeControlKey($result, Devices::of(Scope::default())->server($result['server']['id']));
            Send::json($result);
        }
        $key = (string) ($_SERVER['HTTP_X_SIGNAGE_KEY'] ?? '');
        if (preg_match('~^[A-Za-z0-9_-]{16,128}$~D', $key) !== 1) {
            Send::json(['error' => 'unknown server'], 403);
        }
        $scope = Scope::default();
        $server = Devices::of($scope)->serverByKey($key);
        if ($server === null || $server->standalone) {
            Send::json(['error' => 'unknown server'], 403);
        }
        if ($call === 'disconnect' && $method === 'POST') {
            $body = json_decode((string) file_get_contents('php://input', false, null, 0, 257), true, 3);
            $remove = $body['remove'] ?? null;
            if (!str_starts_with(self::url(), 'https://') || !$server->contentOnly
                || !preg_match('~^application/json(?:;|$)~i', (string) ($_SERVER['CONTENT_TYPE'] ?? ''))
                || ($body !== ['disconnect' => true] && (!is_string($remove) || !preg_match('/^[a-f0-9]{32}$/D', $remove)
                    || $body !== ['disconnect'=>true, 'remove'=>$remove]))) {
                Send::json(['error' => 'invalid disconnect request'], 400);
            }
            try {
                if ($remove === null) {
                    Pairing::disconnect($server, static fn(Server $row) => $scope->save($row));
                } elseif (!Maintenance::complete($server, $remove, true, '', static function (array $target) use ($scope, $server): bool {
                    if ($target['id'] !== (int) $server->id || Devices::of($scope)->playersOf($server)) return false;
                    Pairing::disconnect($server, static fn(Server $row) => $scope->remove($row));
                    return true;
                }, true)) {
                    Send::json(['error'=>'Removal no longer available.'], 409);
                }
            } catch (\RuntimeException) {
                Send::json(['error' => 'disconnect unavailable'], 503);
            }
            Send::json(['disconnected' => true]);
        }
        $versions = Versions::of($scope);
        $versionOf = static fn(int $n): ?Version => $versions->version($server, $n);

        if ($method === 'POST' && $server->contentOnly && preg_match('~^maintenance/([0-9a-f]{32})$~D', $call, $id)) {
            $status = $_SERVER['HTTP_X_FLUXO_RESULT'] ?? '';
            if (!in_array($status, ['applied', 'failed'], true)) {
                Send::json(['error' => 'Invalid maintenance result.'], 400);
            }
            $ok = $status === 'applied';
            $body = (string) file_get_contents('php://input', false, null, 0, Maintenance::MAX_IMAGE + 1);
            $result = Maintenance::complete($server, $id[1], $ok, $body, static function (array $target) use ($scope, $server): bool {
                $player = Devices::of($scope)->player($target['id']);
                if (!$player || (int) $player->relationId('server') !== (int) $server->id
                    || !hash_equals($target['digest'], hash('sha256', (string) $player->key))) return false;
                $scope->remove($player);
                return true;
            });
            if ($result === null) Send::json(['error' => 'The maintenance request is no longer available.'], 409);
            $player = Devices::of($scope)->player((int) $result['player']);
            $event = EventOperator::create($ok ? 'done' : 'failed', $result['action'] . ' · ' . $id[1], $server,
                $player?->relationId('server') === (int) $server->id ? $player : null, (int) $result['actor']);
            $scope->save($event);
            // The result itself lives off-table. Wake device views without exposing its contents.
            if (class_exists(\Systopic\Relay\Relay::class)) {
                \Systopic\Relay\Relay::touch('signage_servers', 'signage_players');
            }
            Send::json(['ok' => true]);
        }

        if ($call === 'status' && $method === 'POST') {
            if ((int) ($_SERVER['CONTENT_LENGTH'] ?? 0) > self::MAX_REPORT_BYTES) {
                Send::json(['error' => 'report too large'], 413);
            }
            $raw = (string) file_get_contents('php://input', false, null, 0, self::MAX_REPORT_BYTES + 1);
            if (strlen($raw) > self::MAX_REPORT_BYTES) {
                Send::json(['error' => 'report too large'], 413);
            }
            $report = json_decode($raw, true, 16);
            if (!is_array($report) || !str_starts_with(ltrim($raw), '{')) {
                Send::json(['error' => 'report is no JSON object'], 400);
            }
            $denials = ($report['contentOnly'] ?? null) === true ? ($report['denials'] ?? null) : null;
            $report = self::reportFields($report);
            $now = new DateTimeImmutable();
            Activity::prepare($scope);
            $players = Devices::of($scope)->playersOf($server);
            $open = Activity::openCommandsOf($scope, (int) $server->id);
            ['save' => $save, 'seen' => $seen] = Intake::take($server, $report, $versionOf, $players, $open, $now);
            // what is still open after this report goes out with the answer
            $open = array_values(array_filter($open, static fn(Command $c): bool => $c->done === null));
            // in the order they were given: the agent carries them out one by one
            usort($open, static fn(Command $a, Command $b): int => (int) $a->id <=> (int) $b->id);
            foreach ($open as $command) {
                if ($command->sent === null) {
                    $command->sent = $now;
                    $save[] = $command;
                }
            }
            if ($save !== []) {
                $scope->save(...$save);
            }
            Intake::seen($scope, $seen, $now);
            try {
                $maintenance = $server->contentOnly ? Maintenance::order($server) : null;
            } catch (\RuntimeException) {
                $maintenance = null;
            }
            try {
                $start = $server->contentOnly ? Pairing::takeStart($server, $report) : null;
                $confirmation = $server->contentOnly ? Pairing::takeConfirmation($server, $report) : null;
            } catch (\RuntimeException) {
                $confirmation = null;
            }
            $ack = null;
            if ($server->contentOnly && $denials !== null) {
                try {
                    $ack = SecurityLog::receive((int) $server->id, $denials);
                } catch (\Throwable) {
                    // A storage failure must not block delivery. Retry the pending batch.
                    error_log('Signage access log unavailable for server ' . (int) $server->id);
                }
            }
            Send::json(self::instructions($server, $versions) + [
                'denialsAck' => $ack, 'confirmPlayer' => $confirmation, 'startPlayer' => $start ?? null,
                'commands' => array_map(CommandOperator::forAgent(...), $open), 'maintenance' => $maintenance,
            ]);
        }
        if ($call === 'status' && $method === 'GET') {
            $status = self::instructions($server, $versions);
            self::includeControlKey($status, $server);
            Send::json($status);
        }
        if (in_array($method, ['GET', 'HEAD'], true) && preg_match('~^manifest/(\d+)$~', $call, $m)) {
            $version = $versionOf((int) $m[1]);
            $file = $version === null ? null : Builder::dirOf($server, (int) $version->number) . '/manifest.json';
            if ($file === null || !is_file($file)) {
                Send::json(['error' => 'no such version'], 404);
            }
            Send::text((string) file_get_contents($file), 'application/json');
        }
        if (in_array($method, ['GET', 'HEAD'], true) && preg_match('~^file/([0-9a-f]{64})$~', $call, $m)) {
            $file = self::fileOf($server, $m[1]);
            if ($file === null) {
                Send::json(['error' => 'not a file of a version of this server'], 404);
            }
            Send::file($file, 'application/octet-stream', 'private, no-store');
        }
        Send::json(['error' => 'unknown call'], 404);
    }

    /** Retain the report fields used by the CMS and discard unexpected values. */
    private static function reportFields(array $report): array
    {
        $fields = [];
        foreach (['protocol', 'active'] as $name) {
            if (is_int($report[$name] ?? null)) {
                $fields[$name] = $report[$name];
            }
        }
        foreach (['contentOnly', 'stopped'] as $name) {
            if (is_bool($report[$name] ?? null)) {
                $fields[$name] = $report[$name];
            }
        }
        foreach (['agent', 'error', 'time'] as $name) {
            if (is_string($report[$name] ?? null)) {
                $fields[$name] = mb_substr($report[$name], 0, 512);
            }
        }
        $fingerprint = $report['projectFingerprint'] ?? null;
        if (is_string($fingerprint) && preg_match('/^(missing|[0-9a-f]{64})$/D', $fingerprint)) {
            $fields['projectFingerprint'] = $fingerprint;
        }
        if (($fields['contentOnly'] ?? false) && isset($report['usbInputs'])) {
            $fields['usbInputs'] = Maintenance::usbInputs($report['usbInputs'], 'SERVER');
        }
        if (($fields['contentOnly'] ?? false) && is_string($report['vpnAddress'] ?? null)
            && ($report['vpnAddress'] === '' || filter_var($report['vpnAddress'], FILTER_VALIDATE_IP, FILTER_FLAG_IPV4))) {
            $states = $report['vpnAddress'] === '' ? ['inactive'] : ['connected', 'disconnected'];
            if (in_array($report['wireguard'] ?? null, $states, true)) {
                $fields['wireguard'] = $report['wireguard'];
            }
            $fields['vpnAddress'] = $report['vpnAddress'];
        }
        $fields += DeviceMetrics::validated($report);
        if (is_array($report['transfer'] ?? null)) {
            $fields['transfer'] = array_filter($report['transfer'], 'is_int');
        }
        foreach (['versions' => 'is_int', 'unknown' => 'is_string', 'done' => 'is_array', 'players' => 'is_array'] as $name => $type) {
            if (is_array($report[$name] ?? null)) {
                $fields[$name] = array_filter($report[$name], $type);
            }
        }
        if (($fields['contentOnly'] ?? false) && is_array($report['managedPlayers'] ?? null)) {
            if (($report['factoryAssigned'] ?? false) === true) $fields['factoryAssigned'] = true;
            if (isset($report['pairReady'])) $fields['pairReady'] = Pairing::requests($report['pairReady']);
            if (isset($report['pairRequests'])) $fields['pairRequests'] = Pairing::requests($report['pairRequests']);
            $fields['managedPlayers'] = ManagedPlayers::validated($report['managedPlayers']);
            if (is_array($report['playerHints'] ?? null)) {
                $fields['playerHints'] = ManagedPlayers::hints($report['playerHints']);
            }
        }
        if (($fields['contentOnly'] ?? false) && ($routes = ScreenshotRoutes::validate($report['screenshotRoutes'] ?? null)) !== null) {
            $fields['screenshotRoutes'] = $routes;
        }
        if (($fields['contentOnly'] ?? false) && ($remote = Maintenance::remote($report['remoteControl'] ?? null))) {
            $fields['remoteControl'] = $remote;
        }
        if (($fields['contentOnly'] ?? false) && ($grant = Maintenance::grant($report['maintenanceGrant'] ?? null)) !== null) {
            $fields['maintenanceGrant'] = $grant;
        }
        return $fields;
    }

    // Only during authenticated pairing or a local administrator's explicit opt-in.
    private static function includeControlKey(array &$response, ?Server $server): void
    {
        if (!$server?->contentOnly || ($_SERVER['HTTP_X_FLUXO_CONTROL'] ?? '') !== '1') return;
        try {
            $response['server']['controlKey'] = json_decode(Maintenance::setup($server), true, 4, JSON_THROW_ON_ERROR)['key'];
        } catch (\RuntimeException | \JsonException) {
            error_log('Signage control key unavailable for SERVER '.(int)$server->id);
        }
    }

    /** @return array<string, mixed> */
    public static function instructions(Server $server, ?Versions $versions = null): array
    {
        $deliver = $server->deliverVersion;
        $signed = PublicationApproval::required($server);
        $proof = $signed && $deliver ? PublicationApproval::proof($server) : null;
        $activate = $server->activateVersion;
        if ($signed) {
            // Legacy agents must not act on an unsigned instruction either.
            if (!$proof) $deliver = null;
            if (!$proof || json_decode(base64_decode($proof['payload']),true)['action']!=='publish') $activate = null;
        }
        return [
            // the versions the hub still has: the agent drops the others it holds
            'versions' => $versions === null ? null : array_map(static fn(Version $v): int => (int) $v->number, $versions->forServer($server)),
            'protocol' => self::PROTOCOL,
            'server' => ['id' => (int) $server->id, 'name' => (string) $server->name],
            'publicationApproval' => $proof,
            'deliver' => $deliver === null ? null : [
                'version' => (int) $deliver->number,
                'contentHash' => (string) $deliver->manifestHash,
                'files' => (int) $deliver->files,
                'size' => (int) ($deliver->size?->value ?? 0),
            ],
            'activate' => $activate === null ? null : (int) $activate->number,
            'poll' => self::POLL,
        ];
    }

    /**
     * The file with this sha256, if it belongs to a version the server is to
     * hold or play: from the version folder it lies in (manifest `v`).
     */
    private static function fileOf(Server $server, string $sha256): ?string
    {
        foreach ([$server->deliverVersion, $server->activateVersion] as $version) {
            $manifest = $version === null ? null : Builder::manifestOf($server, (int) $version->number);
            foreach ($manifest?->files ?? [] as $path => $file) {
                if ($file['sha256'] === $sha256) {
                    $at = Builder::fileOf($server, $manifest, (string) $path);
                    return $at !== null && is_file($at) ? $at : null;
                }
            }
        }
        return null;
    }
}
