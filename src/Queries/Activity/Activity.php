<?php

declare(strict_types=1);

namespace Systopic\Signage\Queries\Activity;

use Systopic\Db\Schema\Provisioner;
use Systopic\Db\Schema\Registry;
use Systopic\Db\Scope;
use Systopic\Signage\Tables\Commands\Model as Command;
use Systopic\Signage\Tables\Events\Model as Event;

/** What happened (events) and what is to happen (commands) at the servers. */
final class Activity
{
    private static function register(): void
    {
        foreach ([Event::class, Command::class] as $class) {
            Registry::register($class);
        }
    }

    /**
     * Before saving events or commands without reading them first: a read
     * that names every column lets the provisioner create the tables and
     * add columns (`save()` alone never does). Once per request.
     */
    public static function prepare(Scope $scope): void
    {
        static $done = false;
        if ($done) {
            return;
        }
        self::eventsOf($scope, 0);
        self::commandsOf($scope, 0);
        $done = true;
    }

    /** @return list<Event> the latest of all, newest first */
    public static function events(Scope $scope, string $type = '', int $server = 0, int $player = 0): array
    {
        self::register();
        return $scope->rows(__DIR__ . '/Events.sql', [
            'allTypes' => (int) ($type === ''), 'eventType' => $type,
            'allServers' => (int) ($server === 0), 'server' => $server,
            'allPlayers' => (int) ($player === 0), 'player' => $player,
        ],
            cache: false, provisioner: new Provisioner($scope->connection))->all(Event::class);
    }

    public static function clearEvents(Scope $scope): void
    {
        self::prepare($scope);
        $scope->connection->run('DELETE FROM signage_events');
        if (class_exists(\Systopic\Relay\Relay::class)) {
            \Systopic\Relay\Relay::touch('signage_events');
        }
    }

    /**
     * @param int|null $playerId null for all devices, zero for server events only
     * @return list<Event> the latest matching events of a server, newest first
     */
    public static function eventsOf(Scope $scope, int $serverId, string $type = '', ?int $playerId = null): array
    {
        self::register();
        return $scope->rows(__DIR__ . '/Events.server.sql', [
            'server' => $serverId, 'allTypes' => (int) ($type === ''), 'eventType' => $type,
            'allDevices' => (int) ($playerId === null), 'serverOnly' => (int) ($playerId === 0),
            'player' => $playerId ?? 0,
        ], cache: false, provisioner: new Provisioner($scope->connection))->all(Event::class);
    }

    /** @return list<Command> open ones first, then the latest */
    public static function commandsOf(Scope $scope, int $serverId): array
    {
        self::register();
        return $scope->rows(__DIR__ . '/Commands.server.sql', ['server' => $serverId], cache: false, provisioner: new Provisioner($scope->connection))->all(Command::class);
    }

    /** @return list<Command> not confirmed yet */
    public static function openCommandsOf(Scope $scope, int $serverId): array
    {
        return array_values(array_filter(self::commandsOf($scope, $serverId), static fn(Command $c): bool => $c->done === null));
    }
}
