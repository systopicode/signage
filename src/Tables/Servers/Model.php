<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Servers;

use DateTimeImmutable;
use Systopic\Db\Schema\Col;
use Systopic\Db\Schema\Index;
use Systopic\Db\TableRow;
use Systopic\Db\Type\Text;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Packages\Model as Package;
use Systopic\Signage\Tables\Versions\Model as Version;

/**
 * A server — `signage_servers`. The device in the target network (a NanoPi
 * with two LAN ports): connected to a hub, it receives the versions of its
 * package, switches to them atomically and serves its players.
 */
final class Model extends TableRow
{
    public const TABLE        = 'servers';
    public const TABLE_PREFIX = 'signage';
    public const PREFIX       = 'signage_server';

    #[Col(length: 120)]
    public ?string $name = '' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?Hub $hub {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** What the server plays. One package per server. */
    public ?Package $package {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Its identity at the hub; set when the server is created. */
    #[Col(length: 32, index: Index::Unique)]
    public ?string $key {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Address in the VPN. */
    #[Col(length: 64)]
    public ?string $vpnAddress = '' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?Text $notes {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Wanted: the version the server is to hold (fetch and check). Set by *Deliver*. */
    public ?Version $deliverVersion {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Wanted: the version the server is to play. Set by *Activate*, *Roll back*, or *Deliver* with auto-activate. */
    public ?Version $activateVersion {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Reported: the version the server plays. */
    public ?Version $activeVersion {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Reported: the newest complete, checked version it holds besides the active one. */
    public ?Version $stagedVersion {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Reported: the last status message of the agent as it came (JSON, hub protocol v1). */
    public ?Text $report {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** The last status message that came through the hub. */
    public ?DateTimeImmutable $lastSeen {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** The last report, decoded; [] before the first. */
    public array $reported {
        get {
            $data = json_decode((string) ($this->report?->value ?? ''), true);
            return is_array($data) ? $data : [];
        }
    }
}
