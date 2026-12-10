<?php

declare(strict_types=1);

namespace Systopic\Signage\Migrations;

use Systopic\Db\Connection;
use Systopic\Db\Schema\Migration;

/**
 * The server is the package (plan §12, E7, 2026-12-09): a version belongs to
 * a server. The versions of a package go to the server that played it (the
 * first, if several did). `signage_packages`, `signage_version_package_id`
 * and `signage_server_package_id` stay until `db audit` drops them.
 */
final class VersionServer extends Migration
{
    public const ON_CREATE = 'signage_versions.signage_version_server_id';

    public function run(Connection $connection): void
    {
        if (!self::hasColumn($connection, 'signage_versions', 'signage_version_package_id')
            || !self::hasColumn($connection, 'signage_servers', 'signage_server_package_id')) {
            return;
        }
        $connection->exec(
            'UPDATE signage_versions v
             JOIN (SELECT signage_server_package_id AS package, MIN(signage_server_id) AS server
                   FROM signage_servers WHERE signage_server_package_id IS NOT NULL
                   GROUP BY signage_server_package_id) s ON s.package = v.signage_version_package_id
             SET v.signage_version_server_id = s.server
             WHERE v.signage_version_server_id IS NULL'
        );
    }

    public static function hasColumn(Connection $connection, string $table, string $column): bool
    {
        return (int) $connection->value(
            'SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ? AND COLUMN_NAME = ?',
            [$table, $column]
        ) > 0;
    }
}
