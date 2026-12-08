<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

use DateTimeImmutable;
use Systopic\Db\Scope;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Manifest;
use Systopic\Signage\Http\Send;
use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\Packages\Packages;
use Systopic\Signage\Tables\Commands\Model as Command;
use Systopic\Signage\Tables\Commands\Operator as CommandOperator;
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
 *   GET  manifest/<n>      manifest.json of version n of its package
 *   GET  file/<sha256>     a file of the version it is to hold or play; Range
 *
 * Report:  {"protocol":1, "agent":"0.2.0", "active":2, "versions":[1,2],
 *           "transfer":{"version":3,"files":12,"filesDone":4,"bytes":…,"bytesDone":…}|null,
 *           "error":null|"…", "disk":{"free":…,"total":…},
 *           "players":{"<key>":{"online":true,"url":"/insel_01/","error":null,"time":"…"}},
 *           "unknown":["<key of a player not in the active version>"],
 *           "done":[{"id":12,"ok":true,"message":"…"}]}
 * Answer:  {"protocol":1, "server":{"id":1,"name":"…"}, "package":{"id":1,"name":"…"}|null,
 *           "deliver":{"version":3,"contentHash":"…","files":336,"size":…}|null,
 *           "activate":3|null, "poll":10,
 *           "commands":[{"id":12,"command":"reboot|restart|reload|identify|screenOff|screenOn","player":"<key>"|null}]}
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
        $scope = Scope::default();
        $server = Devices::of($scope)->serverByKey((string) ($_SERVER['HTTP_X_SIGNAGE_KEY'] ?? ''));
        if ($server === null) {
            Send::json(['error' => 'unknown server'], 403);
        }
        $method = strtoupper((string) ($_SERVER['REQUEST_METHOD'] ?? 'GET'));
        $packages = Packages::of($scope);
        $package = $server->package;
        $versionOf = static fn(int $n): ?Version => $package === null ? null : $packages->version($package, $n);

        if ($call === 'status' && $method === 'POST') {
            $report = json_decode((string) file_get_contents('php://input'), true);
            if (!is_array($report)) {
                Send::json(['error' => 'report is no JSON object'], 400);
            }
            $now = new DateTimeImmutable();
            Activity::prepare($scope);
            $players = Devices::of($scope)->playersOf($server);
            $open = Activity::openCommandsOf($scope, (int) $server->id);
            $save = Intake::take($server, $report, $versionOf, $players, $open, $now);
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
            $scope->save(...$save);
            Send::json(self::instructions($server) + ['commands' => array_map(CommandOperator::forAgent(...), $open)]);
        }
        if ($call === 'status' && $method === 'GET') {
            Send::json(self::instructions($server));
        }
        if (preg_match('~^manifest/(\d+)$~', $call, $m)) {
            $version = $versionOf((int) $m[1]);
            $file = $version === null ? null : self::dirOf($version) . '/manifest.json';
            if ($file === null || !is_file($file)) {
                Send::json(['error' => 'no such version'], 404);
            }
            Send::text((string) file_get_contents($file), 'application/json');
        }
        if (preg_match('~^file/([0-9a-f]{64})$~', $call, $m)) {
            $file = self::fileOf($server, $m[1]);
            if ($file === null) {
                Send::json(['error' => 'not a file of a version of this server'], 404);
            }
            Send::file($file, 'application/octet-stream', 'private, max-age=86400');
        }
        Send::json(['error' => 'unknown call'], 404);
    }

    /** @return array<string, mixed> */
    public static function instructions(Server $server): array
    {
        $deliver = $server->deliverVersion;
        return [
            'protocol' => self::PROTOCOL,
            'server' => ['id' => (int) $server->id, 'name' => (string) $server->name],
            'package' => $server->package === null ? null : ['id' => (int) $server->package->id, 'name' => (string) $server->package->name],
            'deliver' => $deliver === null ? null : [
                'version' => (int) $deliver->number,
                'contentHash' => (string) $deliver->manifestHash,
                'files' => (int) $deliver->files,
                'size' => (int) ($deliver->size?->value ?? 0),
            ],
            'activate' => $server->activateVersion === null ? null : (int) $server->activateVersion->number,
            'poll' => self::POLL,
        ];
    }

    /**
     * The file with this sha256, if it belongs to a version the server is to
     * hold or play: from the store, else from the version folder (versions
     * built before 2026-12-08 have their generated files only there).
     */
    private static function fileOf(Server $server, string $sha256): ?string
    {
        foreach ([$server->deliverVersion, $server->activateVersion] as $version) {
            if ($version === null) {
                continue;
            }
            $dir = self::dirOf($version);
            foreach (Manifest::load("$dir/manifest.json")?->files ?? [] as $path => $file) {
                if ($file['sha256'] !== $sha256) {
                    continue;
                }
                $stored = Builder::workDir() . "/store/$sha256";
                if (is_file($stored)) {
                    return $stored;
                }
                return is_file("$dir/$path") ? "$dir/$path" : null;
            }
        }
        return null;
    }

    private static function dirOf(Version $version): string
    {
        return Builder::dirOf(Builder::workDir(), (int) $version->relationId('package'), (int) $version->number);
    }
}
