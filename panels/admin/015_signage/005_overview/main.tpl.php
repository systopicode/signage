<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Overview\Panel $this */

use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Queries\Packages\Packages;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$link = $this->deviceLink(...);
$problems = $this->problems;
$servers = $this->devices->servers();
$packages = Packages::of($this->scope);
?>
<section class="cms signage signageOverview">
    <h1>Overview</h1>
    <?= \message::flush() ?>
    <p class="tagsHint"><?= $problems->serversOnline ?> of <?= $problems->servers ?> server<?= $problems->servers === 1 ? '' : 's' ?> online, <?= $problems->playersOnline ?> of <?= $problems->players ?> player<?= $problems->players === 1 ? '' : 's' ?>.</p>
    <section class="widget is-list">
        <header><h2><?= $problems->list === [] ? 'All is well' : 'Needs a look' ?></h2></header>
        <?php if ($problems->list === []) { ?>
            <main><p class="tagsHint">Every server reports, plays the latest version of its package and sees its players.</p></main>
        <?php } else { ?>
            <div class="tableScroll">
                <table class="hover">
                    <thead><tr><th></th><th>Device</th><th>What</th></tr></thead>
                    <tbody>
                    <?php foreach ($problems->list as $problem) { ?>
                        <tr>
                            <td class="signageDotCell"><i class="cmsIcon <?= $problem['level'] === 'error' ? 'cmsIcon-circle-exclamation is-error' : 'cmsIcon-triangle-exclamation is-warning' ?>" aria-label="<?= $e($problem['level']) ?>"></i></td>
                            <td><?= implode(' ▸ ', array_filter([ActivityView::device($problem['server'], $link), ActivityView::device($problem['player'], $link)])) ?></td>
                            <td data-table-subject><?= $e($problem['text']) ?></td>
                        </tr>
                    <?php } ?>
                    </tbody>
                </table>
            </div>
        <?php } ?>
    </section>
    <section class="widget is-list">
        <header><h2><?= $servers === [] ? 'No servers yet' : 'Servers' ?></h2></header>
        <?php if ($servers !== []) { ?>
            <div class="tableScroll">
                <table class="hover">
                    <thead><tr><th></th><th>Server</th><th>Package</th><th>Plays</th><th>Latest</th><th>Players</th><th>Last report</th></tr></thead>
                    <tbody>
                    <?php foreach ($servers as $server) {
                        $players = $this->devices->playersOf($server);
                        $online = count(array_filter($players, static fn($p): bool => Signage::status($p->lastSeen)[0] === 'is-online'));
                        $latest = $server->package === null ? null : $packages->latest($server->package);
                        ?>
                        <tr>
                            <td class="signageDotCell"><?= Signage::dot($server->lastSeen) ?></td>
                            <td data-table-subject><?= ActivityView::device($server, $link) ?></td>
                            <td><?= $e($server->package?->name ?? '—') ?></td>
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
    <section class="widget is-list">
        <header><h2>Latest events</h2></header>
        <?= ActivityView::events(Activity::events($this->scope), $link, true) ?>
    </section>
</section>
