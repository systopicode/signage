<?php

declare(strict_types=1);

namespace Systopic\Signage\Panels\Root\Admin\Signage\Overview;

use Systopic\Signage\Gui\Problems;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\System\Auth\Session;
use Systopic\System\Panels\Root\Admin\Panel as CmsPanel;

/**
 * admin/signage/overview — what needs a look (offline, errors, not on the
 * latest version, new players), all servers, the latest events. Also the
 * dashboard widget `signage/overview` (`dashboard.tpl.php`).
 */
class Panel extends CmsPanel
{
    public $showSubnavi = false;
    public $icon = 'cmsIcon cmsIcon-list-check';

    public Devices $devices {
        get => Devices::of($this->scope);
    }

    public Problems $problems {
        get => Problems::of($this->devices, Versions::of($this->scope));
    }

    /**
     * The address of a device in Devices; `''` for editors, who do not see
     * Devices (`cmsAdmin` only).
     */
    public function deviceLink(string $kind, int $id): string
    {
        return Session::hasOneRole('cmsAdmin') ? \http::$root . "admin/signage/devices/?$kind=$id" : '';
    }
}
