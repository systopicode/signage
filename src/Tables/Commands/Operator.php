<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Commands;

use DateTimeImmutable;
use Systopic\Db\Type\Text;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Tables\Users\Model as User;

/** Gives and settles commands; saving is the caller's. */
final class Operator
{
    public const LIFETIME_SECONDS = 300;

    public static function expired(Model $command, DateTimeImmutable $now): bool
    {
        return $command->created === null
            || $now->getTimestamp() - $command->created->getTimestamp() >= self::LIFETIME_SECONDS;
    }

    /** A command for the server, or for a player (`$player` null: all players of the server). */
    public static function create(Server $server, ?Player $player, string $command, ?int $userId): Model|string
    {
        $forPlayer = isset(Model::PLAYER[$command]);
        $forDev = isset(Model::DEV[$command]);
        if (!$forPlayer && !$forDev && !isset(Model::SERVER[$command])) {
            return "Unknown command $command.";
        }
        if ($forDev && !DevServer::emulated($server)) {
            return 'Only a server played on this machine (DEV) knows this command.';
        }
        if ($player !== null && !$forPlayer) {
            return 'This command is for the server, not a player.';
        }
        if ($player !== null && $player->relationId('server') !== (int) $server->id) {
            return 'The player does not belong to this server.';
        }
        $model = new Model();
        $model->server = $server;
        $model->player = $player;
        $model->command = $command;
        $model->created = new DateTimeImmutable();
        $model->createdBy = $userId !== null && $userId > 0 ? User::withId($userId) : null;
        return $model;
    }

    /** What the agent gets for it (hub protocol v1, answer `commands`). */
    public static function forAgent(Model $command): array
    {
        return [
            'id' => (int) $command->id,
            'command' => (string) $command->command,
            'player' => $command->player?->key,
            // unix time: the DEV daemon does not stop for a click from before its start
            'created' => $command->created?->getTimestamp(),
        ];
    }

    /** The agent confirmed it (report `done`). */
    public static function settle(Model $command, bool $ok, string $result, DateTimeImmutable $now): void
    {
        $command->done = $now;
        $command->ok = $ok;
        $command->result = new Text(mb_substr($result, 0, 2000));
    }
}
