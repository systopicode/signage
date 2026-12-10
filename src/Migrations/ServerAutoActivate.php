<?php

declare(strict_types=1);

namespace Systopic\Signage\Migrations;

use Systopic\Db\Connection;
use Systopic\Db\Schema\Migration;

/** *Activate: As soon as staged* moves from the package to the server that played it (VersionServer). */
final class ServerAutoActivate extends Migration
{
    public const ON_CREATE = 'signage_servers.signage_server_auto_activate';

    public function run(Connection $connection): void
    {
        if (!VersionServer::hasColumn($connection, 'signage_servers', 'signage_server_package_id')
            || !VersionServer::hasColumn($connection, 'signage_packages', 'signage_package_auto_activate')) {
            return;
        }
        $connection->exec(
            'UPDATE signage_servers s
             JOIN signage_packages p ON p.signage_package_id = s.signage_server_package_id
             SET s.signage_server_auto_activate = p.signage_package_auto_activate'
        );
    }
}
