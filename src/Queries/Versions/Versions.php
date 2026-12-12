<?php

declare(strict_types=1);

namespace Systopic\Signage\Queries\Versions;

use Systopic\Db\Schema\Migrations;
use Systopic\Db\Schema\Provisioner;
use Systopic\Db\Schema\Registry;
use Systopic\Db\Scope;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Versions\Model as Version;

/** The versions of every server, kept in the scope until a commit writes the table. */
final class Versions
{
    /** @var array<int, list<Version>> server id => versions, newest first */
    private array $byServer = [];

    public static function of(Scope $scope): self
    {
        return $scope->objectFor(self::class, 'all', static fn() => self::build($scope));
    }

    public static function fresh(Scope $scope): self
    {
        return self::build($scope, cache: false);
    }

    /** The provisioner of the package: adds tables and columns, runs src/Migrations/ when it does. */
    public static function provisioner(Scope $scope): Provisioner
    {
        return new Provisioner($scope->connection, new Migrations(dirname(__DIR__, 2) . '/Migrations', 'Systopic\\Signage\\Migrations'));
    }

    private static function build(Scope $scope, bool $cache = true): self
    {
        Registry::register(Version::class);
        $list = new self();
        foreach ($scope->rows(__DIR__ . '/Versions.sql', [], cache: $cache, provisioner: self::provisioner($scope))->all(Version::class) as $version) {
            $server = $version->relationId('server');
            if ($server !== null) {
                $list->byServer[(int) $server][] = $version;
            }
        }
        return $list;
    }

    /** @return list<Version> newest first */
    public function forServer(Server $server): array
    {
        return $this->byServer[(int) $server->id] ?? [];
    }

    public function latest(Server $server): ?Version
    {
        return $this->forServer($server)[0] ?? null;
    }

    /** Version `$number` of a server. */
    public function version(Server $server, int $number): ?Version
    {
        foreach ($this->forServer($server) as $version) {
            if ((int) $version->number === $number) {
                return $version;
            }
        }
        return null;
    }
}
