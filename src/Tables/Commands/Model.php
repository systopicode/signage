<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Commands;

use DateTimeImmutable;
use Systopic\Db\Schema\Col;
use Systopic\Db\TableRow;
use Systopic\Db\Type\Text;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Tables\Users\Model as User;

/**
 * A command — `signage_commands`. Given in the CMS, handed to the agent of
 * the server with its next report (hub protocol v1, `commands`), confirmed
 * with the report after (`done`). For a player the agent passes it on over
 * Centrifugo.
 */
final class Model extends TableRow
{
    public const TABLE        = 'commands';
    public const TABLE_PREFIX = 'signage';
    public const PREFIX       = 'signage_command';

    /** For the server, what it does itself. */
    public const SERVER = ['reboot' => 'Reboot', 'restart' => 'Restart services'];
    /** For a server played on this machine (Gui\DevServer::emulated): server/dev/dev-server-daemon.py ends. */
    public const DEV = ['stop' => 'Stop DEV server'];
    /** For a player (or all players of the server): passed on over Centrifugo. */
    public const PLAYER = ['reload' => 'Reload', 'identify' => 'Identify', 'screenOff' => 'Screen off', 'screenOn' => 'Screen on'];

    public ?Server $server {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** null: the server, or all of its players for a player command. */
    public ?Player $player {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(length: 32)]
    public ?string $command = '' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?DateTimeImmutable $created {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?User $createdBy {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Handed to the agent. */
    public ?DateTimeImmutable $sent {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Confirmed by the agent. */
    public ?DateTimeImmutable $done {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public bool $ok = false {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?Text $result {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public string $label { get => self::SERVER[(string) $this->command] ?? self::DEV[(string) $this->command] ?? self::PLAYER[(string) $this->command] ?? (string) $this->command; }
}
