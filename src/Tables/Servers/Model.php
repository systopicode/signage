<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Servers;

use DateTimeImmutable;
use Systopic\Db\Schema\Col;
use Systopic\Db\Schema\Index;
use Systopic\Db\TableRow;
use Systopic\Db\Type\Text;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Versions\Model as Version;

/**
 * A server — `signage_servers`. The device in the target network (a SERVER
 * with two LAN ports): connected to a hub, it receives its versions,
 * switches to them atomically and serves its players.
 *
 * The server is the package (plan §12, E7): what its players show is built
 * into its versions (`signage_versions`); the server in the CMS is a place,
 * not a device — a spare device takes over with the same key.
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

    /** A new version plays as soon as the server has it checked (else: Activate). */
    public bool $autoActivate = false {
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

    /**
     * Its folder (`var/signage/hub/servers/<folder>/`, DEV `var/signage/dev/<folder>/`):
     * the name as a slug (`dekarium-01`), `server-<id>` without a name.
     */
    public string $folder {
        get {
            $name = strtr(mb_strtolower(trim((string) $this->name)), ['ä' => 'ae', 'ö' => 'oe', 'ü' => 'ue', 'ß' => 'ss']);
            $slug = trim((string) preg_replace('/[^a-z0-9]+/', '-', $name), '-');
            return $slug !== '' ? $slug : 'server-' . (int) $this->id;
        }
    }

    /** Internal single-PLAYER publication target. Never a SERVER credential. */
    public bool $standalone {
        get => str_starts_with((string) $this->key, 'solo-');
    }

    public bool $contentOnly {
        get => $this->standalone || ($this->reported['contentOnly'] ?? false) === true;
    }

    /** The last report, decoded; [] before the first. */
    public array $reported {
        get {
            $data = json_decode((string) ($this->report?->value ?? ''), true);
            return is_array($data) ? $data : [];
        }
    }
}
