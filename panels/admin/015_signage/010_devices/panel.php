<?php

declare(strict_types=1);

namespace Systopic\Signage\Panels\Root\Admin\Signage\Devices;

use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\Publication;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Gui\Activity;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Manifest;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Versions\Model as Version;
use Systopic\System\Panels\Root\Admin\Panel as CmsPanel;

/**
 * admin/signage/devices — the tree hub ▸ server ▸ player in the pylon, the
 * chosen device in main (`?hub=`, `?server=`, `?player=`; none: all servers).
 *
 * Fields save on change: `saveField` with `data-kind`, `data-object_id` of
 * the section and `data-field` of the input, the value as `value`.
 *
 * A server is its own package: Build exports the pages of its players as
 * its next version, Deliver hands a version to the server.
 */
class Panel extends CmsPanel
{
    public $showSubnavi = false;
    public $icon = 'cmsIcon cmsIcon-sitemap';
    public bool $pylonBranch = true;
    // Relay watches whole tables. Only replace widgets whose own markup changed.
    public bool $compareRenderedViews = true;
    public ?string $pairingCode = null;
    public ?string $standaloneLink = null;
    public ?string $pairingLink = null;
    public ?string $screenshotOrder = null;
    public string $advancedGroup = '';

    public const KINDS = ['hub', 'server', 'player'];
    public const DEFAULT_TREE_WIDTH = 230;

    public Devices $devices {
        get => Devices::of($this->scope);
    }

    public Versions $versions {
        get => Versions::of($this->scope);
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
        get {
            $row = $this->kind === 'server' ? $this->devices->server((int) $this->state->id) : null;
            return $row?->standalone ? null : $row;
        }
    }

    public ?Player $player {
        get => $this->kind === 'player' ? $this->devices->player((int) $this->state->id) : null;
    }

    function getDefaultState()
    {
        return (object) [
            'kind' => '', 'id' => 0, 'treeWidth' => self::DEFAULT_TREE_WIDTH,
            'closedHubs' => [], 'openServers' => [], 'treeInitialized' => false,
            'eventType' => '', 'eventDevice' => '',
        ];
    }

    public function onLoadSelected(): void
    {
        if (empty($this->state->treeInitialized)) {
            $this->state->treeInitialized = true;
            if ($this->state->closedHubs === [] && $this->state->openServers === []) {
                $latest = null;
                foreach ($this->devices->servers() as $server) {
                    if ($server->lastSeen !== null && ($latest === null || $latest->lastSeen < $server->lastSeen)) {
                        $latest = $server;
                    }
                }
                if ($latest !== null) {
                    $this->state->openServers = [(int) $latest->id];
                }
            }
        }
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

    /**
     * Show a device in main (and mark it in the tree). Another device than
     * before redraws both: a link of the tree is a GET, and without that the
     * diff keeps the views of the device shown before.
     */
    public function select(string $kind, int $id): void
    {
        $changed = (string) ($this->state->kind ?? '') !== $kind || (int) ($this->state->id ?? 0) !== $id;
        [$this->state->kind, $this->state->id] = [$kind, $id];
        if ($changed) {
            $this->advancedGroup = '';
            $this->state->eventType = $this->state->eventDevice = '';
            $this->revealSelection();
            $this->redraw();
        }
    }

    public function revealSelection(): void
    {
        $server = $this->server ?? $this->player?->server;
        $hub = $server?->hub ?? $this->hub;
        if ($hub !== null) {
            $this->state->closedHubs = array_values(array_diff($this->state->closedHubs, [(int) $hub->id]));
        }
        if ($server !== null && !in_array((int) $server->id, $this->state->openServers, true)) {
            $this->state->openServers[] = (int) $server->id;
        }
    }

    public function link(string $kind = '', int $id = 0): string
    {
        return $this->href . ($kind === '' ? '?all=1' : "?$kind=$id");
    }

    /** @return array<string, string> event filter choices for the selected server */
    public function eventDevices(Server $server): array
    {
        $devices = ['server' => 'SERVER only'];
        foreach ($this->devices->playersOf($server) as $player) {
            $devices['p' . (int) $player->id] = (string) $player->name;
        }
        return $devices;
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
            if (!$server->standalone) $out[(int) $server->id] = $server;
        }
        return $out;
    }

    /**
     * What each version changes against the one before it, by version id:
     * `+3 ~1 −0`, and the bytes a server holding the older one fetches.
     *
     * @param list<Version> $versions newest first
     * @return array<int, array{added: int, changed: int, removed: int, bytes: int}|null> null: no manifest
     */
    public function changes(Server $server, array $versions): array
    {
        $manifests = $this->manifests($server, $versions);
        $out = [];
        $ids = array_keys($manifests);
        foreach ($ids as $i => $id) {
            $before = isset($ids[$i + 1]) ? $manifests[$ids[$i + 1]] : null;
            $out[$id] = $manifests[$id]?->diff($before);
        }
        return $out;
    }

    /**
     * The manifests of the versions, by version id (read once per request).
     *
     * @param list<Version> $versions
     * @return array<int, ?Manifest> null: no manifest
     */
    public function manifests(Server $server, array $versions): array
    {
        $out = [];
        foreach ($versions as $version) {
            $id = (int) $version->id;
            $this->manifestCache[$id] ??= Builder::manifestOf($server, (int) $version->number) ?? false;
            $out[$id] = $this->manifestCache[$id] ?: null;
        }
        return $out;
    }

    /** @var array<int, Manifest|false> */
    private array $manifestCache = [];

    /**
     * The players a version knows (its structure.json, in whichever folder
     * it lies), key => name — to open it as one of them.
     *
     * @return array<string, string>
     */
    public function playersIn(Server $server, Version $version): array
    {
        $out = [];
        foreach ($this->publishedPlayers($server, $version) as $key => $player) {
            $out[(string) $key] = (string) ($player['name'] ?? $key);
        }
        asort($out, SORT_NATURAL | SORT_FLAG_CASE);
        return $out;
    }

    /** @return array<string, array<string, mixed>> */
    public function publishedPlayers(Server $server, Version $version): array
    {
        return Publication::players($server, $version);
    }

    /** A reported address can differ from the assignment, including after a new publication. */
    public function reportedPage(Player $player, ?array $published): ?string
    {
        $report = $player->reported;
        $url = $report['url'] ?? null;
        if (!is_string($url) || $url === '') {
            return null;
        }
        $path = parse_url($url, PHP_URL_PATH);
        if (!is_string($path) || $path === '') {
            return null;
        }
        if (isset($published['node'], $report['version']) && ($published['url'] ?? null) === $path
            && (int) $report['version'] === (int) $player->server?->activeVersion?->number) {
            return $this->pages->label((int) $published['node']);
        }
        return $path;
    }

    public function publicationStatus(Server $server, ?Player $player): string
    {
        $state = (new ServerState($server))->progress();
        if ($server->standalone) {
            $state['standalone'] = true;
        }
        $active = $state['active'];
        $updating = static fn(Player $p): bool => $state['tone'] === 'done' && Intake::catchingUp($p, $active);
        $version = $server->activeVersion;
        $structure = $version ? Publication::structure($server, $version) : [];
        $targets = $player ? [$player] : $this->devices->playersOf($server);
        $changes = Publication::changedPages($targets, $this->pages, $structure, $version?->created);
        $tone = $changes ? 'warning' : 'done';
        $node = null;
        if ($player) {
            $node = $player->relationId('node');
            $selected = $this->pages->pages[$node] ?? null;
            if (!$selected) $node = null;
            $published = $structure['players'][(string)$player->key] ?? null;
            $page = ['file', 'CMS · Assigned page', $selected['label'] ?? 'No page assigned',
                $selected ? Field::lastSaved($selected) : '', $selected ? $tone : 'idle'];
            [$class,$label] = Signage::playbackStatus($player, isset($published['node']) ? (int)$published['node'] : null);
            $confirmed = Intake::confirms($player, $active);
            $screen = ['monitor-play', 'PLAYER · '.$player->name, $confirmed ? "Playing v$active" : $label,
                $this->reportedPage($player, $published) ?: 'No confirmed playback',
                $class === 'error' ? 'error' : ($confirmed ? 'done' : ($updating($player) ? 'busy' : 'idle'))];
        } else {
            $assigned = $this->devices->assignedPlayers($server,$this->pages);
            $total = count($assigned);
            $playing = count(array_filter($assigned, static fn($p) => Intake::confirms($p, $active)));
            $waiting = count(array_filter($assigned, $updating));
            $page = ['file', 'CMS', $changes ? 'Unpublished changes' : 'No pending changes',
                $total.' of '.count($targets).' PLAYERS assigned', $total ? $tone : 'idle'];
            $screen = ['monitor-play', 'PLAYER playback', "$playing of $total confirmed",
                $waiting ? "$waiting updating to v$active" : ($active ? "On v$active" : 'No confirmed playback'),
                $waiting ? 'busy' : ($total && $playing === $total ? 'done' : 'idle')];
        }
        $mayOperate = Publication::allowed();
        $actions = $mayOperate ? Field::publishActions($server, $player, $node) : '';
        return ($player ? '' : Field::changedPages($changes, $active, $mayOperate))
            . Field::progress($state, (string)$server->name, $page, $screen, $mayOperate, (int)$server->id, $actions);
    }

    /** Start a CMS diff even for file-based commands without a database write. */
    public function redraw(): void
    {
        $this->updateView('deviceMessages');
    }
}
