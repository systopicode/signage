<?php

declare(strict_types=1);

namespace Systopic\Signage\Queries\Packages;

use Systopic\Db\Schema\Provisioner;
use Systopic\Db\Schema\Registry;
use Systopic\Db\Scope;
use Systopic\Signage\Tables\Packages\Model as Package;
use Systopic\Signage\Tables\Versions\Model as Version;

/** The packages and their versions, kept in the scope until a commit writes one of the tables. */
final class Packages
{
    /** @var list<Package> */
    public array $packages = [];

    /** @var array<int, list<Version>> package id => versions, newest first */
    private array $versions = [];

    public static function of(Scope $scope): self
    {
        return $scope->objectFor(self::class, 'all', static fn() => self::build($scope));
    }

    private static function build(Scope $scope): self
    {
        foreach ([Package::class, Version::class] as $class) {
            Registry::register($class);
        }
        $rows = $scope->rows(__DIR__ . '/Packages.sql', [], provisioner: new Provisioner($scope->connection));
        $list = new self();
        $seen = [];
        foreach ($rows->records() as $record) {
            $package = $record[Package::class] ?? null;
            $version = $record[Version::class] ?? null;
            if ($package === null) {
                continue;
            }
            if (!isset($seen['p' . $package->id])) {
                $seen['p' . $package->id] = true;
                $list->packages[] = $package;
            }
            if ($version !== null && !isset($seen['v' . $version->id])) {
                $seen['v' . $version->id] = true;
                $list->versions[(int) $package->id][] = $version;
            }
        }
        return $list;
    }

    public function package(int $id): ?Package
    {
        foreach ($this->packages as $package) {
            if ((int) $package->id === $id) {
                return $package;
            }
        }
        return null;
    }

    /** @return list<Version> newest first */
    public function versionsOf(Package $package): array
    {
        return $this->versions[(int) $package->id] ?? [];
    }

    public function latest(Package $package): ?Version
    {
        return $this->versionsOf($package)[0] ?? null;
    }

    /** Version `$number` of a package. */
    public function version(Package $package, int $number): ?Version
    {
        foreach ($this->versionsOf($package) as $version) {
            if ((int) $version->number === $number) {
                return $version;
            }
        }
        return null;
    }
}
