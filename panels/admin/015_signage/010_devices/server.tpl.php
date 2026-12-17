<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\Signage\Hub\Endpoint as HubEndpoint;
use Systopic\Signage\Hub\ManagedPlayers;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Hub\Pairing;
use Systopic\Signage\Hub\ScreenshotRoutes;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Preview\Server as Preview;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$server = $this->server;
$report = $server->reported;
$mayOperate = Signage::mayOperateDevices();
$siteOrigin = ScreenshotRoutes::applianceOrigin($server);
$players = $this->devices->playersOf($server);
$assignedPlayers = $this->devices->assignedPlayers($server, $this->pages);
$hasAssignments = $assignedPlayers !== [];
[$statusClass, $status] = Signage::serverStatus($server);
$canPair = Pairing::available($server);
$published = $server->activeVersion !== null ? $this->publishedPlayers($server, $server->activeVersion) : [];
$hubs = array_map(static fn($hub): string => (string) $hub->name, $this->hubsById());
$versions = $this->versions->forServer($server);
$deliveryState = new ServerState($server, array_map(static fn($v): int => (int) $v->number, $versions));
$activeVersion = $deliveryState->plays();
$activeNumber = (int) ($server->reported['active'] ?? 0);
$link = $this->link(...);
$previewAvailable = Preview::available();
// keys that said hello to the server but are no player here yet
$known = array_map(static fn($p): string => (string) $p->key, $this->devices->players());
$unknown = array_values(array_diff(array_filter(
    $server->contentOnly ? [] : (array) ($server->reported['unknown'] ?? []),
    static fn($k): bool => is_string($k) && preg_match('~^[A-Za-z0-9_-]{4,32}$~D', $k) === 1,
), $known));
$managed = array_diff_key(ManagedPlayers::candidates($server), array_fill_keys($known, true));
$online = $server->lastSeen !== null && time() - $server->lastSeen->getTimestamp() <= Intake::ONLINE_SECONDS;
$hints = $online && $server->contentOnly ? ManagedPlayers::hints($server->reported['playerHints'] ?? null) : [];
$commandButton = static fn(string $command, string $label, string $confirm, string $class = ''): string => sprintf(
    '<button type="button" data-cms-action class="button %s" data-kind="server" data-object_id="%d" data-on_click="userConfirm" data-action="command" data-command="%s" data-confirm="%s"><i class="cmsIcon cmsIcon-%s" aria-hidden="true"></i><span>%s</span></button>',
    $class, (int) $server->id, $command, htmlspecialchars($confirm, ENT_QUOTES),
    ActivityView::commandIcon($command), htmlspecialchars($label, ENT_QUOTES)
);
// a `local` hub is the CMS itself; other hubs give their own address
$hubUrl = $server->hub?->type === 'local' || trim((string) $server->hub?->endpoint) === '' ? HubEndpoint::url() : (string) $server->hub->endpoint;
?>
<?php $this->withView('serverHeader', function () use ($canPair, $e, $server, $siteOrigin, $status) {
    include __DIR__ . '/serverHeader.tpl.php';
}); ?>
<?php $this->withView('serverPublish', function () use ($canPair, $hasAssignments, $server) {
    include __DIR__ . '/serverPublish.tpl.php';
}); ?>
<?php $this->withView('serverStatus', function () use ($activeNumber, $activeVersion, $canPair, $e, $players, $report, $server, $deliveryState, $status, $statusClass) {
    include __DIR__ . '/serverStatus.tpl.php';
}); ?>
<?php if ($canPair) { ?>
<?php $this->withView('connection', function () use ($e, $server, $mayOperate) {
    include __DIR__ . '/connection.tpl.php';
}); ?>
<?php } ?>
<?php if (!$canPair || $players !== []) { ?>
<section class="widget is-list" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header>
        <h2>PLAYERS</h2>
    </header>
<?php $this->withView('serverPlayers', function () use ($e, $players, $published, $report) {
    include __DIR__ . '/serverPlayers.tpl.php';
}); ?>
    <?php if (!$canPair) { ?>
        <main>
            <?php
            $requests = $online && $server->contentOnly ? Pairing::requests($server->reported['pairRequests'] ?? null) : [];
            $ready = $online && $server->contentOnly ? Pairing::requests($server->reported['pairReady'] ?? null) : [];
            $candidates = array_unique(array_merge($hints, array_map(static fn($id) => "fluxo-$id", array_keys($requests + $ready))));
            if ($candidates) {
                foreach ($candidates as $label) {
                    $device = substr($label, 6);
                    $pending = isset($requests[$device]);
                    $available = isset($ready[$device]);
                    ?>
                    <?php if (($server->reported['factoryAssigned'] ?? false) === true) { ?>
                        <p><strong><?= $e($label) ?></strong> · Unverified</p>
                        <p class="tagsHint">Only factory-assigned PLAYERS connect automatically. Check the assignment with fluxo.</p>
                    <?php } elseif ($mayOperate && ($pending || $available)) { ?>
                        <form class="fieldGrid is-stack" method="put" action="<?= $pending ? 'confirmPlayer' : 'startPlayer' ?>" data-signal>
                            <input type="hidden" name="device" value="<?= $e($device) ?>">
                            <div><strong><?= $e($label) ?></strong> · Unverified</div>
                            <?php if ($pending) { ?>
                                <label class="field"><span>One-time code · <?= $e($label) ?></span>
                                    <input name="code" inputmode="numeric" pattern="[0-9]{8}" maxlength="8" autocomplete="off" required>
                                </label>
                                <button class="button submit">Connect PLAYER</button>
                                <span class="tagsHint">Enter the code within two minutes. The PLAYER connects automatically.</span>
                            <?php } else { ?>
                                <button class="button submit" aria-label="Connect <?= $e($label) ?>">Connect</button>
                                <span class="tagsHint">Read the code on the PLAYER display.</span>
                            <?php } ?>
                        </form>
                    <?php } else { ?>
                        <p><strong><?= $e($label) ?></strong> · Unverified
                            <?php if ($mayOperate) { ?><button type="button" class="button" disabled>Connect</button><?php } ?>
                        </p>
                        <?php if ($mayOperate) { ?><p class="tagsHint">Waiting for the PLAYER. Check the SERVER certificate on the PLAYER and refresh the list.</p><?php } ?>
                    <?php } ?>
                <?php } ?>
            <?php } elseif (!$online) { ?>
                <p class="tagsHint">Waiting for the SERVER to reconnect. Discovery needs a current report.</p>
            <?php } elseif ($server->contentOnly && !isset($server->reported['playerHints'])) { ?>
                <p class="tagsHint">Only registered PLAYERS are reported. Check the PLAYER network in SERVER Config. Discovery by name requires an isolated PLAYER network.</p>
            <?php } elseif ($managed === [] && $unknown === []) { ?>
                <p class="tagsHint">No new PLAYERS in the latest report. Connect the PLAYER and allow up to a minute for discovery.</p>
            <?php } ?>
            <div class="cmsBoxActions is-start">
                <button type="button" class="button submit" data-cms-action data-on_click="discoverPlayers"><i class="cmsIcon cmsIcon-magnifying-glass" aria-hidden="true"></i><span>Check for PLAYERS</span></button>
                <?php if ($mayOperate) { ?>
                    <button type="button" class="button" aria-haspopup="dialog" aria-controls="manual-player-<?= (int)$server->id ?>"
                        onclick="const box=document.getElementById(this.getAttribute('aria-controls')); box.classList.add('cmslightbox'); box.showModal()"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i><span>Add manually</span></button>
                <?php } ?>
            </div>
            <?php if ($mayOperate) { ?>
                <dialog class="cms" onclose="if (!this.open) this.classList.remove('cmslightbox')"
                    id="manual-player-<?= (int)$server->id ?>" data-size="compact" aria-labelledby="manual-title-<?= (int)$server->id ?>">
                    <section class="widget">
                        <header>
                            <h1 id="manual-title-<?= (int)$server->id ?>">Add a kiosk browser</h1>
                            <ul class="barmenu"><li><button type="button" aria-label="Close" onclick="this.closest('dialog').close()" autofocus><i class="cmsIcon cmsIcon-xmark" aria-hidden="true"></i></button></li></ul>
                        </header>
                        <main class="fieldGrid is-stack">
                            <p class="cmsHint"><i class="cmsIcon cmsIcon-sitemap" aria-hidden="true"></i> <?= $e($server->name) ?></p>
                            <div>For a fluxo PLAYER, use <strong>Check for PLAYERS</strong>. For a separate kiosk browser, follow these steps.</div>
                            <ol class="signageSteps">
                                <li>Choose <strong>Create PLAYER</strong> and confirm with your passkey.</li>
                                <li>On the new PLAYER, choose a page under <strong>Screen</strong> and publish it.</li>
                                <li>Under <strong>Manual kiosk setup</strong>, copy the <strong>Kiosk URL</strong> and set it as the browser’s start page.</li>
                            </ol>
                        </main>
                        <footer>
                            <button type="button" data-cms-action class="button submit" data-on_click="addPlayer" data-server_id="<?= (int)$server->id ?>"
                                onclick="this.closest('dialog').close()"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i><span>Create PLAYER</span></button>
                        </footer>
                    </section>
                </dialog>
            <?php } ?>
            <?php if ($this->action === 'discoverPlayers' && $online) { ?>
                <p class="tagsHint" role="status">Last SERVER report <?= $e(ActivityView::when($server->lastSeen)) ?> · <?= count($hints) ?> unverified · <?= count($managed) + count($unknown) ?> ready to add</p>
            <?php } ?>
        </main>
    <?php } ?>
</section>
<?php } ?>
<?php if ($managed !== [] || $unknown !== []) { ?>
    <section class="widget is-list">
        <header><h2>Discovered PLAYERS</h2></header>
        <p class="tagsHint">Add the PLAYERS you want to manage. Then choose a page for each screen.</p>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>PLAYER</th><th></th></tr></thead>
                <tbody>
                <?php foreach ($managed as $key => $player) { ?>
                    <tr>
                        <td data-table-subject><?= $e($player['name']) ?>
                            <?php if ($player['id'] !== '' && $player['name'] !== 'fluxo-' . $player['id']) { ?>
                                <small> · fluxo-<?= $e($player['id']) ?></small>
                            <?php } ?>
                        </td>
                        <td class="rightAlign" data-table-inline><button type="button" class="button submit" data-cms-action data-on_click="addManagedPlayer" data-server_id="<?= (int) $server->id ?>" data-key="<?= $e($key) ?>" aria-label="Add PLAYER <?= $e($player['name']) ?>"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i> Add PLAYER</button></td>
                    </tr>
                <?php } ?>
                <?php foreach ($unknown as $key) { ?>
                    <tr>
                        <td data-table-subject><code><?= $e($key) ?></code></td>
                        <td class="rightAlign" data-table-inline><button type="button" data-cms-action class="button" data-on_click="addUnknownPlayer" data-server_id="<?= (int) $server->id ?>" data-key="<?= $e($key) ?>"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i> Add PLAYER</button></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    </section>
<?php } ?>
<?php $settings = $settingFields = $settingButton = $control = $disabled = $approvals = $serverResult = $remotePlayer = null;
if ($mayOperate && $server->contentOnly && !$canPair) {
    include __DIR__ . '/server-maintenance.tpl.php';
} ?>
<?php $this->withView('serverSettings', function () use ($e, $server, $canPair, $players, $hubs, $mayOperate, $report, $online,
    $settings, $settingFields, $settingButton, $control, $disabled, $approvals, $serverResult, $remotePlayer) {
    include __DIR__.'/serverSettings.tpl.php';
}); ?>
<?php if ($settings) $this->withView('network', function () use ($e, $server, $settingButton, $settingFields, $settings) {
    include __DIR__.'/network.tpl.php';
}); ?>
<?php $this->withView('serverVersions', function () use ($activeNumber, $activeVersion, $e, $mayOperate, $players, $previewAvailable, $server, $deliveryState, $versions) {
    include __DIR__ . '/serverVersions.tpl.php';
}); ?>
<?php $this->withView('serverTerminal', function () use ($e, $hubUrl, $players, $server) {
    include __DIR__ . '/serverTerminal.tpl.php';
}); ?>
<?php $this->withView('serverActivity', function () use ($commandButton, $e, $link, $mayOperate, $players, $server, $statusClass) {
    include __DIR__ . '/serverActivity.tpl.php';
}); ?>
