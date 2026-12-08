<?php

declare(strict_types=1);

namespace Systopic\Signage\Panels\Root\Admin\Signage\Packages;

use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Manifest;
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

    /** The id of the user acting — for created stamps. */
    public function userId(): ?int
    {
        $id = \Systopic\System\Auth\Session::current()?->id ?? null;
        return $id === null ? null : (int) $id;
    }

    /**
     * What each version changes against the one before it, by version id:
     * `+3 ~1 −0`, and the bytes a server holding the older one fetches.
     *
     * @param list<\Systopic\Signage\Tables\Versions\Model> $versions newest first
     * @return array<int, array{added: int, changed: int, removed: int, bytes: int}|null> null: no manifest
     */
    public function changes(Package $package, array $versions): array
    {
        $workDir = Builder::workDir();
        $manifests = [];
        foreach ($versions as $version) {
            $manifests[(int) $version->id] = Manifest::load(Builder::dirOf($workDir, (int) $package->id, (int) $version->number) . '/manifest.json');
        }
        $out = [];
        $ids = array_keys($manifests);
        foreach ($ids as $i => $id) {
            $before = isset($ids[$i + 1]) ? $manifests[$ids[$i + 1]] : null;
            $out[$id] = $manifests[$id]?->diff($before);
        }
        return $out;
    }

    /**
     * The players a version knows (its structure.json), key => name — to
     * open it as one of them.
     *
     * @return array<string, string>
     */
    public function playersIn(Package $package, \Systopic\Signage\Tables\Versions\Model $version): array
    {
        $file = Builder::dirOf(Builder::workDir(), (int) $package->id, (int) $version->number) . '/structure.json';
        $structure = is_file($file) ? json_decode((string) file_get_contents($file), true) : null;
        $out = [];
        foreach ((array) ($structure['players'] ?? []) as $key => $player) {
            $out[(string) $key] = (string) ($player['name'] ?? $key);
        }
        asort($out, SORT_NATURAL | SORT_FLAG_CASE);
        return $out;
    }

    public function redraw(): void
    {
        $this->updateViews(['main', 'pylon']);
        $this->parent?->updateView('pylon');
    }
}
