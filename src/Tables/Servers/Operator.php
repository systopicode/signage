<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Servers;

use DateTimeImmutable;
use Systopic\Db\Type\Text;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Packages\Model as Package;
use Systopic\Signage\Tables\Versions\Model as Version;

/** What a server can do. Stateless: returns what is to be saved, or a problem. */
final class Operator
{
    public static function create(Hub $hub): Model
    {
        $server = new Model();
        $server->name = 'New server';
        $server->hub = $hub;
        $server->key = self::newKey();
        return $server;
    }

    /** 16 hex characters: the identity at the hub. */
    public static function newKey(): string
    {
        return bin2hex(random_bytes(8));
    }

    /** The server is to fetch `$version`; with auto-activate it plays it as soon as it is checked. */
    public static function deliver(Model $server, Version $version): ?string
    {
        if ($server->relationId('package') !== $version->relationId('package')) {
            return 'This version is not of the package the server plays.';
        }
        $server->deliverVersion = $version;
        if ($server->package?->autoActivate) {
            $server->activateVersion = $version;
        }
        return null;
    }

    /** The server is to play `$version` — one it holds, or it fetches it first. */
    public static function activate(Model $server, Version $version): ?string
    {
        if ($server->relationId('package') !== $version->relationId('package')) {
            return 'This version is not of the package the server plays.';
        }
        if (!in_array((int) $version->number, self::held($server), true)) {
            $server->deliverVersion = $version;
        }
        $server->activateVersion = $version;
        return null;
    }

    /**
     * Back to the newest version it holds below the one it plays.
     *
     * @param callable(int): ?Version $versionOf number => version of its package
     */
    public static function rollBack(Model $server, callable $versionOf): ?string
    {
        $active = (int) ($server->reported['active'] ?? 0);
        $older = array_filter(self::held($server), static fn(int $n): bool => $n < $active);
        $target = $older === [] ? null : $versionOf(max($older));
        if ($target === null) {
            return 'The server holds no older version.';
        }
        $server->activateVersion = $target;
        return null;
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
     * @param callable(int): ?Version $versionOf number => version of its package
     */
    public static function report(Model $server, array $report, callable $versionOf, DateTimeImmutable $now): void
    {
        $server->lastSeen = $now;
        $server->report = new Text((string) json_encode($report, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE));
        $active = (int) ($report['active'] ?? 0);
        $server->activeVersion = $active > 0 ? $versionOf($active) : null;
        $others = array_filter(self::held($server), static fn(int $n): bool => $n !== $active);
        $server->stagedVersion = $others === [] ? null : $versionOf(max($others));
    }

    /**
     * Sets a field from the editor; a string is the problem, nothing was changed then.
     *
     * @param array<int, Hub> $hubs     the hubs it may move to
     * @param array<int, Package> $packages the packages it may play
     */
    public static function assign(Model $server, string $field, string $value, array $hubs, array $packages): ?string
    {
        $value = trim($value);
        switch ($field) {
            case 'name':
                if ($value === '') {
                    return 'A server needs a name.';
                }
                $server->name = mb_substr($value, 0, 120);
                return null;
            case 'hub':
                if (!isset($hubs[(int) $value])) {
                    return 'Choose a hub.';
                }
                $server->hub = $hubs[(int) $value];
                return null;
            case 'package':
                if ($value !== '' && !isset($packages[(int) $value])) {
                    return 'This package does not exist.';
                }
                $package = $value === '' ? null : $packages[(int) $value];
                if ($server->relationId('package') !== ($package === null ? null : (int) $package->id)) {
                    // the versions wanted so far are of the other package
                    $server->deliverVersion = null;
                    $server->activateVersion = null;
                }
                $server->package = $package;
                return null;
            case 'vpnAddress':
                if ($value !== '' && filter_var($value, FILTER_VALIDATE_IP) === false) {
                    return 'The VPN address must be an IP address, e.g. 10.8.0.12.';
                }
                $server->vpnAddress = $value;
                return null;
            case 'notes':
                $server->notes = new Text($value);
                return null;
        }
        return 'Unknown field.';
    }
}
