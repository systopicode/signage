<?php

declare(strict_types=1);

namespace Systopic\Signage\Panels\Root\Admin\Signage\Devices;

use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\Packages\Packages;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Panels\Root\Admin\Panel as CmsPanel;

/**
 * admin/signage/devices — the tree hub ▸ server ▸ player in the pylon, the
 * chosen device in main (`?hub=`, `?server=`, `?player=`; none: all servers).
 *
 * Fields save on change: `saveField` with `data-kind`, `data-object_id` of
 * the section and `data-field` of the input, the value as `value`.
 */
class Panel extends CmsPanel
{
    public $showSubnavi = false;
    public $icon = 'cmsIcon cmsIcon-server';
    public bool $pylonBranch = true;

    public const KINDS = ['hub', 'server', 'player'];

    public Devices $devices {
        get => Devices::of($this->scope);
    }

    public Packages $packages {
        get => Packages::of($this->scope);
    }

    public PageChoice $pages {
        get => PageChoice::of($this->scope);
    }

    /** What main shows: 'hub', 'server', 'player' or '' for all. */
    public string $kind {
        get => in_array($this->state->kind ?? '', self::KINDS, true) ? (string) $this->state->kind : '';
    }

    public ?Hub $hub {
        get => $this->kind === 'hub' ? $this->devices->hub((int) $this->state->id) : null;
    }

    public ?Server $server {
        get => $this->kind === 'server' ? $this->devices->server((int) $this->state->id) : null;
    }

    public ?Player $player {
        get => $this->kind === 'player' ? $this->devices->player((int) $this->state->id) : null;
    }

    function getDefaultState()
    {
        return (object) ['kind' => '', 'id' => 0, 'pylonWidth' => 270];
    }

    public function onLoadSelected(): void
    {
        foreach (self::KINDS as $kind) {
            $id = (int) \http::get($kind, 0);
            if ($id > 0) {
                $this->select($kind, $id);
                return;
            }
        }
        if (\http::get('all') !== null) {
            $this->select('', 0);
        }
    }

    /** Show a device in main (and mark it in the tree). */
    public function select(string $kind, int $id): void
    {
        [$this->state->kind, $this->state->id] = [$kind, $id];
    }

    public function link(string $kind = '', int $id = 0): string
    {
        return $this->href . ($kind === '' ? '?all=1' : "?$kind=$id");
    }

    /** The node of the package a server plays; NULL when it plays all pages or none. */
    public function sourceOf(?Server $server): ?int
    {
        $package = $server?->package;
        return $package?->relationId('node');
    }

    /** @return array<int, Hub> */
    public function hubsById(): array
    {
        $out = [];
        foreach ($this->devices->hubs as $hub) {
            $out[(int) $hub->id] = $hub;
        }
        return $out;
    }

    /** @return array<int, Server> */
    public function serversById(): array
    {
        $out = [];
        foreach ($this->devices->servers() as $server) {
            $out[(int) $server->id] = $server;
        }
        return $out;
    }

    /** @return array<int, \Systopic\Signage\Tables\Packages\Model> */
    public function packagesById(): array
    {
        $out = [];
        foreach ($this->packages->packages as $package) {
            $out[(int) $package->id] = $package;
        }
        return $out;
    }

    /** Redraw what shows devices: main, and the tree in the pylon. */
    public function redraw(): void
    {
        $this->updateViews(['main', 'pylon']);
        $this->parent?->updateView('pylon');
    }
}
