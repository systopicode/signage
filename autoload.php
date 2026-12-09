<?php

declare(strict_types=1);

/**
 * systopic/signage — loaded by composer (autoload.files). Tells the system
 * what the package brings; see .cursor/plans/signage.plan.md.
 */

use Systopic\Db\Schema\Registry;
use Systopic\System\Sys\Packages;

// the root its panels' JS/CSS load from
Packages::addLib('systopic/signage', __DIR__);

// panels/admin/015_signage — hubs, servers, players, packages
Packages::addPanels('systopic/signage', 'Systopic\Signage\Panels');

// signage/preview/<package>/<number>/ — a version played in the browser of the CMS
Packages::addFrontend(new \Systopic\Signage\Frontend());

// signage_hubs, signage_servers, signage_players, signage_packages, signage_versions
Registry::addTables(__DIR__ . '/src/Tables', 'Systopic\Signage\Tables');
