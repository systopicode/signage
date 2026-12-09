<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Events;

use DateTimeImmutable;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Tables\Users\Model as User;

/** Makes events; saving is the caller's. */
final class Operator
{
    public static function create(string $type, string $message, ?Server $server, ?Player $player = null, ?int $userId = null): Model
    {
        $event = new Model();
        $event->type = $type;
        $event->message = mb_substr($message, 0, 255);
        $event->server = $server;
        $event->player = $player;
        $event->created = new DateTimeImmutable();
        $event->createdBy = $userId !== null && $userId > 0 ? User::withId($userId) : null;
        return $event;
    }
}
