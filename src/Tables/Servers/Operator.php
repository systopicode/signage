<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Servers;

use DateTimeImmutable;
use Systopic\Signage\Hub\PublicationApproval;
use Systopic\Db\Type\Text;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Versions\Model as Version;

/** What a server can do. Stateless: returns what is to be saved, or a problem. */
final class Operator
{
    public static function create(Hub $hub): Model
    {
        $server = new Model();
        $server->name = 'New SERVER';
        $server->hub = $hub;
        $server->key = self::newKey();
        return $server;
    }

    /** 32 hex characters: the identity at the hub. */
    public static function newKey(): string
    {
        return bin2hex(random_bytes(16));
    }

    /** The server is to fetch `$version`; with auto-activate it plays it as soon as it is checked. */
    public static function deliver(Model $server, Version $version, bool $stageOnly = false): ?string
    {
        if ($version->relationId('server') !== (int) $server->id) {
            return 'This version is not one of this SERVER.';
        }
        $play = !$stageOnly && $server->autoActivate;
        if ($error = PublicationApproval::request($server, $version, $play)) return $error;
        $server->deliverVersion = $version;
        // A delivery must never inherit an earlier request to start playback.
        $server->activateVersion = $play ? $version : null;
        return null;
    }

    /** The server is to play `$version` — one it holds, or it fetches it first. */
    public static function activate(Model $server, Version $version): ?string
    {
        if ($version->relationId('server') !== (int) $server->id) {
            return 'This version is not one of this SERVER.';
        }
        if ($error = PublicationApproval::request($server,$version,true)) return $error;
        if (PublicationApproval::required($server) || !in_array((int) $version->number, self::held($server), true)) {
            $server->deliverVersion = $version;
        }
        $server->activateVersion = $version;
        return null;
    }

    /** @param ?list<int> $known version numbers still available in the CMS */
    public static function rollbackNumber(Model $server, ?array $known): ?int
    {
        $active = (int) ($server->reported['active'] ?? 0);
        $held = self::held($server);
        $available = $known === null ? $held : ($server->contentOnly ? $known : array_intersect($held, $known));
        $older = array_filter($available, static fn(int $n): bool => $n < $active);
        return $older === [] ? null : max($older);
    }

    /** @return list<int> the versions the server reported to hold, complete and checked */
    public static function held(Model $server): array
    {
        return array_values(array_map('intval', (array) ($server->reported['versions'] ?? [])));
    }

    /**
     * A status message of the agent (hub protocol v1): last seen, the
     * version it plays, the newest it holds besides.
     *
     * @param array<string, mixed> $report
     * @param callable(int): ?Version $versionOf number => version of the server
     */
    public static function report(Model $server, array $report, callable $versionOf, DateTimeImmutable $now): void
    {
        $server->lastSeen = $now;
        // Player details and command results have their own bounded storage.
        unset($report['players'], $report['done']);
        $server->report = new Text((string) json_encode($report, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE));
        $active = (int) ($report['active'] ?? 0);
        $server->activeVersion = $active > 0 ? $versionOf($active) : null;
        $others = array_filter(self::held($server), static fn(int $n): bool => $n !== $active);
        $server->stagedVersion = $others === [] ? null : $versionOf(max($others));
    }

    /**
     * Sets a field from the editor; a string is the problem, nothing was changed then.
     *
     * @param array<int, Hub> $hubs the hubs it may move to
     */
    public static function assign(Model $server, string $field, string $value, array $hubs): ?string
    {
        $value = trim($value);
        switch ($field) {
            case 'name':
                if ($value === '') {
                    return 'A SERVER needs a name.';
                }
                $server->name = mb_substr($value, 0, 120);
                return null;
            case 'hub':
                if (!isset($hubs[(int) $value])) {
                    return 'Choose a hub.';
                }
                $server->hub = $hubs[(int) $value];
                return null;
            case 'autoActivate':
                $server->autoActivate = $value === '1';
                return null;
            case 'notes':
                $server->notes = new Text($value);
                return null;
        }
        return 'Unknown field.';
    }
}
