<?php

declare(strict_types=1);

namespace Systopic\Signage\Queries\Devices;

use Systopic\Db\Schema\Registry;
use Systopic\Db\Scope;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

/**
 * The device tree: hubs ▸ servers ▸ players, read in one query and kept in
 * the scope until a commit writes one of the tables.
 */
final class Devices
{
    /** @var list<Hub> */
    public array $hubs = [];

    /** @var array<int, list<Server>> hub id => servers */
    private array $servers = [];

    /** @var array<int, list<Player>> server id => players */
    private array $players = [];

    public static function of(Scope $scope): self
    {
        return $scope->objectFor(self::class, 'all', static fn() => self::build($scope));
    }

    private static function build(Scope $scope): self
    {
        foreach ([Hub::class, Server::class, Player::class] as $class) {
            Registry::register($class);
        }
        $rows = $scope->rows(__DIR__ . '/Devices.sql', [], provisioner: \Systopic\Signage\Queries\Versions\Versions::provisioner($scope));
        $tree = new self();
        $seen = [];
        foreach ($rows->records() as $record) {
            $hub = $record[Hub::class] ?? null;
            $server = $record[Server::class] ?? null;
            $player = $record[Player::class] ?? null;
            if ($hub !== null && !isset($seen['h' . $hub->id])) {
                $seen['h' . $hub->id] = true;
                $tree->hubs[] = $hub;
            }
            if ($hub !== null && $server !== null && !isset($seen['s' . $server->id])) {
                $seen['s' . $server->id] = true;
                $tree->servers[(int) $hub->id][] = $server;
            }
            if ($server !== null && $player !== null && !isset($seen['p' . $player->id])) {
                $seen['p' . $player->id] = true;
                $tree->players[(int) $server->id][] = $player;
            }
        }
        return $tree;
    }

    /** @return list<Server> */
    public function serversOf(Hub $hub): array
    {
        return $this->servers[(int) $hub->id] ?? [];
    }

    /** @return list<Player> */
    public function playersOf(Server $server): array
    {
        return $this->players[(int) $server->id] ?? [];
    }

    /** @return list<Player> All assignments included in a server build. */
    public function assignedPlayers(Server $server, PageChoice $pages): array
    {
        return array_values(array_filter($this->playersOf($server),
            static fn(Player $p): bool => isset($pages->pages[(int) $p->relationId('node')])));
    }

    /** @return list<Server> */
    public function servers(): array
    {
        return array_merge([], ...array_values($this->servers));
    }

    /** @return list<Player> */
    public function players(): array
    {
        return array_merge([], ...array_values($this->players));
    }

    public function hub(int $id): ?Hub
    {
        foreach ($this->hubs as $hub) {
            if ((int) $hub->id === $id) {
                return $hub;
            }
        }
        return null;
    }

    public function server(int $id): ?Server
    {
        foreach ($this->servers() as $server) {
            if ((int) $server->id === $id) {
                return $server;
            }
        }
        return null;
    }

    /** The server with this key — how it names itself at the hub. */
    public function serverByKey(string $key): ?Server
    {
        if ($key === '') {
            return null;
        }
        foreach ($this->servers() as $server) {
            if (hash_equals((string) $server->key, $key)) {
                return $server;
            }
        }
        return null;
    }

    public function player(int $id): ?Player
    {
        foreach ($this->players() as $player) {
            if ((int) $player->id === $id) {
                return $player;
            }
        }
        return null;
    }
}
