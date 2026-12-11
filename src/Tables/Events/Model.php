<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Events;

use DateTimeImmutable;
use Systopic\Db\Schema\Col;
use Systopic\Db\Schema\Index;
use Systopic\Db\TableRow;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Tables\Users\Model as User;

/**
 * An event — `signage_events`. What happened to a server or player: from
 * the reports (online again, version held, active, error) and from the
 * CMS (deliver, activate, roll back, command). The history in Devices and
 * the overview.
 */
final class Model extends TableRow
{
    public const TABLE        = 'events';
    public const TABLE_PREFIX = 'signage';
    public const PREFIX       = 'signage_event';

    public const TYPES = [
        'online' => 'Online',
        'held' => 'Fetched',
        'active' => 'Plays',
        'error' => 'Error',
        'recovered' => 'Error gone',
        'deliver' => 'Deliver',
        'activate' => 'Activate',
        'rollBack' => 'Roll back',
        'consolidate' => 'Consolidate',
        'removeVersions' => 'Versions removed',
        'command' => 'Command',
        'done' => 'Done',
        'failed' => 'Failed',
    ];

    public ?Server $server {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?Player $player {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(length: 32)]
    public ?string $type = '' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(length: 255)]
    public ?string $message = '' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(index: Index::Plain)]
    public ?DateTimeImmutable $created {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Who did it in the CMS; null for what a report told. */
    public ?User $createdBy {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public string $typeLabel { get => self::TYPES[(string) $this->type] ?? (string) $this->type; }
}
