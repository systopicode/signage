<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Packages;

use Systopic\Db\Schema\Col;
use Systopic\Db\TableRow;
use Systopic\Db\Type\Text;
use Systopic\System\Tables\Nodes\Model as Node;

/**
 * A package — `signage_packages`. What is exported: the pages below a node,
 * or all pages when there is none. Every build is a version (`signage_versions`).
 */
final class Model extends TableRow
{
    public const TABLE        = 'packages';
    public const TABLE_PREFIX = 'signage';
    public const PREFIX       = 'signage_package';

    #[Col(length: 120)]
    public ?string $name = '' {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** The source: the pages below this node. NULL is all pages. */
    public ?Node $node {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** A server switches to a new version as soon as it is staged. */
    public bool $autoActivate = false {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?Text $notes {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }
}
