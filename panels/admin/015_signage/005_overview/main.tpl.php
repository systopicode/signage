<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Overview\Panel $this */

use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\Signage\Tables\Events\Model as Event;
use Systopic\System\Auth\Session;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$link = $this->deviceLink(...);
$problems = $this->problems;
$servers = $this->devices->servers();
$versions = Versions::of($this->scope);
$type = $this->state->eventType ?? \http::get('event');
$eventType = is_string($type) && isset(Event::TYPES[$type]) ? $type : '';
$device = $this->state->eventDevice ?? '';
$events = Activity::events($this->scope, $eventType,
    str_starts_with($device, 's') ? (int) substr($device, 1) : 0,
    str_starts_with($device, 'p') ? (int) substr($device, 1) : 0);
$eventDevices = [];
foreach ($servers as $server) {
    if (!$server->standalone) $eventDevices['s' . (int) $server->id] = (string) $server->name;
    foreach ($this->devices->playersOf($server) as $player) {
        $eventDevices['p' . (int) $player->id] = ($server->standalone ? 'Standalone' : $server->name) . ' ▸ ' . $player->name;
    }
}
$servers = array_filter($servers, static fn($s) => !$s->standalone);
?>
<section class="cms signage signageOverview">
    <h1>Overview</h1>
    <?= \message::flush() ?>
    <p class="tagsHint"><?= $problems->serversOnline ?> of <?= $problems->servers ?> SERVER<?= $problems->servers === 1 ? '' : 'S' ?> online, <?= $problems->playersOnline ?> of <?= $problems->players ?> PLAYER<?= $problems->players === 1 ? '' : 'S' ?>.</p>
    <section class="widget is-list">
        <header><h2><?= $problems->list === [] ? 'All is well' : 'Needs a look' ?></h2></header>
        <?php if ($problems->list === []) { ?>
            <main><p class="tagsHint">Every SERVER reports, plays its latest version and sees its PLAYERS.</p></main>
        <?php } else { ?>
            <div class="tableScroll">
                <table class="hover">
                    <thead><tr><th></th><th>Device</th><th>What</th></tr></thead>
                    <tbody>
                    <?php foreach ($problems->list as $problem) { ?>
                        <tr>
                            <td class="signageDotCell"><i class="cmsIcon <?= $problem['level'] === 'error' ? 'cmsIcon-circle-exclamation is-error' : 'cmsIcon-triangle-exclamation is-warning' ?>" aria-label="<?= $e($problem['level']) ?>"></i></td>
                            <td><?= implode(' ▸ ', array_filter([$problem['server']?->standalone ? null : ActivityView::device($problem['server'], $link), ActivityView::device($problem['player'], $link)])) ?></td>
                            <td data-table-subject><?= $e($problem['text']) ?></td>
                        </tr>
                    <?php } ?>
                    </tbody>
                </table>
            </div>
        <?php } ?>
    </section>
    <section class="widget is-list">
        <header><h2><?= $servers === [] ? 'No SERVERS yet' : 'SERVERS' ?></h2></header>
        <?php if ($servers !== []) { ?>
            <div class="tableScroll">
                <table class="hover">
                    <thead><tr><th></th><th>SERVER</th><th>Plays</th><th>Latest</th><th>PLAYERS</th><th>Last report</th></tr></thead>
                    <tbody>
                    <?php foreach ($servers as $server) {
                        $players = $this->devices->playersOf($server);
                        $online = count(array_filter($players, static fn($p): bool => Signage::playerStatus($p)[0] === 'is-online'));
                        $latest = $versions->latest($server);
                        ?>
                        <tr>
                            <td class="signageDotCell"><?= Signage::serverDot($server) ?></td>
                            <td data-table-subject><?= ActivityView::device($server, $link) ?></td>
                            <td><?= $e((new ServerState($server))->plays()) ?></td>
                            <td><?= $latest !== null ? 'v' . (int) $latest->number : '—' ?></td>
                            <td><?= $players === [] ? '—' : "$online / " . count($players) . ' online' ?></td>
                            <td><?= $e(ActivityView::when($server->lastSeen)) ?></td>
                        </tr>
                    <?php } ?>
                    </tbody>
                </table>
            </div>
        <?php } ?>
    </section>
    <section class="widget is-list logList" aria-label="Latest events">
        <header>
            <h2>Latest events</h2>
            <?= ActivityView::eventFilters($eventType, $device, $eventDevices) ?>
            <?php if (Session::isSuperuser()) { ?>
                <button type="button" class="button" data-cms-action data-on_click="userConfirm" data-action="clearLog" data-confirm="Clear Signage activity? Denied access records are kept separately." title="Clear log">
                    <i class="cmsIcon cmsIcon-broom" aria-hidden="true"></i><span>Clear log</span>
                </button>
            <?php } ?>
        </header>
        <?= ActivityView::events($events, $link, true, $eventType !== '' || $device !== '') ?>
    </section>
</section>
