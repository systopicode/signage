<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Versions;

use DateTimeImmutable;
use Systopic\Db\Schema\Col;
use Systopic\Db\Schema\Index;
use Systopic\Db\Type\BigInt;
use Systopic\Db\TableRow;
use Systopic\Signage\Tables\Packages\Model as Package;
use Systopic\System\Tables\Users\Model as User;

/**
 * A version — `signage_versions`. One build of a package: immutable, its
 * files listed with sha256 in the manifest under
 * `var/signage/<package>/<number>/`.
 */
final class Model extends TableRow
{
    public const TABLE        = 'versions';
    public const TABLE_PREFIX = 'signage';
    public const PREFIX       = 'signage_version';

    public ?Package $package {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Counts up per package, from 1. */
    #[Col(unsigned: true)]
    public int $number = 0 {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** sha256 of manifest.json: the same hash is the same content. */
    #[Col(length: 64, index: Index::Plain)]
    public ?string $manifestHash {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    #[Col(unsigned: true)]
    public int $files = 0 {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    /** Bytes of all files. */
    public ?BigInt $size {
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

    public ?DateTimeImmutable $released {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }

    public ?User $releasedBy {
        get => $this->__get__(__PROPERTY__);
        set => $this->__set__(__PROPERTY__, $value);
    }
}
