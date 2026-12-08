<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Hubs;

use DateTimeImmutable;
use Systopic\Db\Schema\Col;
use Systopic\Db\TableRow;
use Systopic\Db\Type\Text;

/**
 * A hub — `signage_hubs`. The VPN server CMS and servers connect to; it
 * stores versions and forwards them, passes status up and commands down.
 *
 * Secrets (keys of the hub API, WireGuard) do not live here but in
 * `config.local.json` (`packages.signage.hubs.<id>`).
 */
final class Model extends TableRow
{
    public const TABLE        = 'hubs';
    public const TABLE_PREFIX = 'signage';
    public const PREFIX       = 'signage_hub';

    /** `var/signage/` of this CMS; a server downloads from there. For DEV and tests. */
    public const LOCAL  = 'local';
    /** A hub server of ours: WireGuard, store and forward. */
    public const SERVER = 'server';
    /** A hub run by someone else. */
    public const REMOTE = 'remote';

    public const TYPES = [self::LOCAL => 'Local', self::SERVER => 'Server', self::REMOTE => 'Remote'];

    #[Col(length: 120)]
    public ?string $name = '' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(length: 16)]
    public ?string $type = self::LOCAL {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Address of the hub API; empty for a local hub. */
    #[Col(length: 255)]
    public ?string $endpoint = '' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?Text $notes {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** The last answer of the hub. */
    public ?DateTimeImmutable $lastSeen {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public string $typeLabel { get => self::TYPES[(string) $this->type] ?? (string) $this->type; }
}
