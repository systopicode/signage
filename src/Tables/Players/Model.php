<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Players;

use DateTimeImmutable;
use Systopic\Db\Schema\Col;
use Systopic\Db\Schema\Index;
use Systopic\Db\TableRow;
use Systopic\Db\Type\Text;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Tables\Nodes\Model as Node;

/**
 * A player — `signage_players`. A kiosk browser that drives a display over
 * HDMI, with touch or other input over USB. It hangs on a server and on a
 * page: the page's URL is its start URL, written into the structure file of
 * every version (`signage_player_node_id`).
 */
final class Model extends TableRow
{
    public const TABLE        = 'players';
    public const TABLE_PREFIX = 'signage';
    public const PREFIX       = 'signage_player';

    public const LANDSCAPE = 'landscape';
    public const PORTRAIT  = 'portrait';
    public const ORIENTATIONS = [self::LANDSCAPE => 'Landscape', self::PORTRAIT => 'Portrait'];

    public const INPUTS = ['none' => 'None', 'touch' => 'Touch'];

    /** How far it may navigate — what of the site goes into the version for it (plan §12.2). */
    public const REACH_LINKS = 'links';
    public const REACH_PAGE  = 'page';
    public const REACHES = [self::REACH_LINKS => 'Its page, below, and what they link to', self::REACH_PAGE => 'Only its page and the pages below'];

    #[Col(length: 120)]
    public ?string $name = '' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?Server $server {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** The page it shows first; its URL is the start URL. */
    public ?Node $node {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** How far it may navigate: REACH_LINKS or REACH_PAGE. */
    #[Col(length: 16)]
    public ?string $reach = self::REACH_LINKS {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Identifies the player in the kiosk URL (`/player/?key=`). */
    #[Col(length: 32, index: Index::Unique)]
    public ?string $key {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(unsigned: true)]
    public int $width = 1920 {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(unsigned: true)]
    public int $height = 1080 {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(length: 16)]
    public ?string $orientation = self::LANDSCAPE {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(length: 16)]
    public ?string $input = 'touch' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?Text $notes {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** The last status message of the player, passed on by its server. */
    public ?DateTimeImmutable $lastSeen {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Reported by its server: {online, url, error, time} as the player last told it (JSON). */
    public ?Text $report {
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

    public bool $isPortrait {
        get {
            $rotation = $this->server?->contentOnly ? ($this->reported['rotation'] ?? null) : null;
            $orientation = is_string($rotation) ? explode(' ', $rotation, 2)[0] : null;
            return match ($orientation) {
                'Portrait' => true,
                'Landscape' => false,
                default => $this->orientation === self::PORTRAIT,
            };
        }
    }
}
