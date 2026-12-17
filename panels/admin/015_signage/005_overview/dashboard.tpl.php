<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Overview\Panel $this */

use Systopic\Signage\Gui\Activity;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\System\Auth\Session;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$status = $this->problems;
$overview = \http::$root . 'admin/signage/overview/';
$devices = Session::hasOneRole('cmsAdmin') ? \http::$root . 'admin/signage/devices/?all=1' : '';
$issues = count($status->list);
$limit = 4;
?>
<header><h2><i class="cmsIcon cmsIcon-monitor-play"></i>Signage</h2></header>
<?php if (!$status->servers) { ?>
    <main><p class="hint">No SERVERS connected yet.</p></main>
<?php } else { ?>
    <div class="dashFigures">
        <a class="ajax" href="<?= $e($overview) ?>">
            <i class="cmsIcon cmsIcon-sitemap" aria-hidden="true"></i>
            <strong><?= $status->serversOnline ?> / <?= $status->servers ?></strong>
            <span>SERVERS online</span>
        </a>
        <a class="ajax" href="<?= $e($devices ?: $overview) ?>">
            <i class="cmsIcon cmsIcon-monitor-play" aria-hidden="true"></i>
            <strong><?= $status->playersOnline ?> / <?= $status->players ?></strong>
            <span>PLAYERS online</span>
        </a>
    </div>
    <main>
        <dl class="dashFacts">
            <dt>Playback confirmed</dt>
            <dd><?= $status->assigned ? "$status->confirmed of $status->assigned assigned" : 'No pages assigned' ?></dd>
            <dt>Last SERVER report</dt>
            <dd><?= $e(Activity::when($status->lastReport)) ?></dd>
            <?php if ($issues) { ?>
                <dt>Needs attention</dt>
                <dd><a class="ajax" href="<?= $e($overview) ?>"><?= $issues ?> <?= $issues === 1 ? 'issue' : 'issues' ?></a></dd>
            <?php } ?>
        </dl>
    </main>
    <ul class="dashList">
        <?php if ($issues) { ?>
            <?php foreach (array_slice($status->list, 0, $limit) as $problem) {
                $player = $problem['player'];
                $server = $problem['server'];
                $href = $this->deviceLink($player ? 'player' : 'server', (int) ($player ?? $server)->id);
                $label = $player ? ($server->standalone ? "$player->name · Standalone" : "$player->name · $server->name") : $server->name;
                ?>
                <li><a class="ajax" href="<?= $e($href ?: $overview) ?>">
                    <i class="cmsIcon <?= $problem['level'] === 'error' ? 'cmsIcon-circle-exclamation is-error' : 'cmsIcon-triangle-exclamation is-warning' ?>" aria-label="<?= $e($problem['level']) ?>"></i>
                    <span><strong><?= $e($label) ?></strong><small><?= $e(mb_strimwidth($problem['text'], 0, 100, '…')) ?></small></span>
                </a></li>
            <?php } ?>
        <?php } else { ?>
            <?php foreach (array_slice(array_filter($this->devices->servers(), static fn($s) => !$s->standalone), 0, $limit) as $server) {
                $deliveryState = new ServerState($server);
                $data = DeviceMetrics::validated($server->reported);
                $detail = ['Active ' . $deliveryState->plays()];
                if (isset($data['temperatureC'])) $detail[] = $data['temperatureC'] . ' °C';
                if (isset($data['disk'])) $detail[] = round(100 * $data['disk']['used'] / $data['disk']['total']) . '% disk used';
                ?>
                <li><a class="ajax" href="<?= $e($this->deviceLink('server', (int) $server->id) ?: $overview) ?>">
                    <i class="cmsIcon cmsIcon-sitemap" aria-hidden="true"></i>
                    <span><strong><?= $e($server->name) ?></strong><small><?= $e(implode(' · ', $detail)) ?></small></span>
                </a></li>
            <?php } ?>
        <?php } ?>
    </ul>
<?php } ?>
<footer>
    <a class="ajax button" href="<?= $e($overview) ?>"><i class="cmsIcon cmsIcon-list-check"></i><span><?= $issues > $limit ? "All $issues issues" : 'Overview' ?></span></a>
    <?php if ($devices) { ?>
        <a class="ajax button" href="<?= $e($devices) ?>"><i class="cmsIcon cmsIcon-monitor-play"></i><span>Devices</span></a>
    <?php } ?>
</footer>
