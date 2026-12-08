<?php

declare(strict_types=1);

namespace Systopic\Signage\Panels\Root\Admin\Signage\Packages;

use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\Packages\Packages;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Packages\Model as Package;
use Systopic\System\Panels\Root\Admin\Panel as CmsPanel;

/**
 * admin/signage/packages — the packages in the pylon, the chosen one with
 * its versions in main (`?package=`; none: all packages).
 */
class Panel extends CmsPanel
{
    public $showSubnavi = false;
    public $icon = 'cmsIcon cmsIcon-cube';
    public bool $pylonBranch = true;

    public Packages $packages {
        get => Packages::of($this->scope);
    }

    public Devices $devices {
        get => Devices::of($this->scope);
    }

    public PageChoice $pages {
        get => PageChoice::of($this->scope);
    }

    public ?Package $package {
        get => $this->packages->package((int) ($this->state->id ?? 0));
    }

    function getDefaultState()
    {
        return (object) ['id' => 0, 'pylonWidth' => 270];
    }

    public function onLoadSelected(): void
    {
        $id = (int) \http::get('package', 0);
        if ($id > 0) {
            $this->state->id = $id;
        } elseif (\http::get('all') !== null) {
            $this->state->id = 0;
        }
    }

    public function link(int $id = 0): string
    {
        return $this->href . ($id > 0 ? "?package=$id" : '?all=1');
    }

    /** Where a package's pages come from, in words. */
    public function sourceLabel(Package $package): string
    {
        $node = $package->relationId('node');
        return $node === null ? 'All pages' : $this->pages->label($node);
    }

    public function redraw(): void
    {
        $this->updateViews(['main', 'pylon']);
        $this->parent?->updateView('pylon');
    }
}
