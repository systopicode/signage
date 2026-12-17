<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Export\Cleanup;
use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\DevServer;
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
use Systopic\Signage\Queries\Activity\Activity;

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
$state = new ServerState($server, array_map(static fn($v): int => (int) $v->number, $versions));
$activeVersion = $state->plays();
$activeNumber = (int) ($server->reported['active'] ?? 0);
$changes = $this->changes($server, $versions);
$manifests = $this->manifests($server, $versions);
// per version: kept, used by another (link), or removable with the versions whose folders it uses
$options = Cleanup::options($server, $versions);
$unused = Cleanup::unused($server, $versions);
$held = \Systopic\Signage\Tables\Servers\Operator::held($server);
$vList = static fn(array $numbers): string => implode(', ', array_map(static fn(int $n): string => "v$n", $numbers));
$latest = $versions[0] ?? null;
$latestManifest = $latest === null ? null : $manifests[(int) $latest->id];
// worth it when the latest still addresses files in older folders
$consolidatable = $latestManifest !== null && $latestManifest->isVersioned() && $latestManifest->own() < array_sum(array_column($latestManifest->files, 'size'));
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
<header class="signageHead">
    <h1><i class="cmsIcon cmsIcon-cube"></i><span title="<?= $e($server->name) ?>"><?= $e($server->name) ?></span></h1>
    <span class="signageState"><?= Signage::serverDot($server) ?><?= $e($canPair ? 'Waiting for connection' : $status) ?></span>
    <?php if ($siteOrigin !== null) { ?>
        <a class="button" href="<?= $e($siteOrigin . '/config/') ?>" target="_blank" rel="noopener"><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span>Open SERVER Config</span></a>
    <?php } ?>
</header>
<?php if ($hasAssignments && !$canPair) { ?>
<section class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header><h2>Publish</h2><?= Field::publicationRefresh() ?></header>
    <main>
        <?= Field::livePublication('server-'.(int)$server->id, $this->publicationStatus($server, null), refreshInHeader: true) ?>
    </main>
</section>
<?php } ?>
<?php if (!$canPair) {
    $connected = $statusClass === 'is-online';
    $delivery = $connected ? $state->progress() : null;
    $onlinePlayers = count(array_filter($players, static fn($player) => Intake::playerOnline($player)));
?>
<section class="widget">
    <header><h2>SERVER status</h2></header>
    <main class="fieldGrid is-stack">
        <div class="fieldGrid signageMetrics">
            <?= Field::connection($statusClass, $status) ?>
            <div class="field"><span>PLAYERS online</span><div><?= $connected ? $onlinePlayers . ' of ' . count($players) : 'Unavailable' ?></div></div>
            <div class="field"><span><?= $connected ? 'Active content version' : 'Last reported content version' ?></span>
                <div><?= $activeNumber > 0 ? $e($activeVersion) : 'No active version reported' ?></div>
            </div>
            <div class="field"><span>CMS delivery</span><div><?= $e(($delivery['tone'] ?? '') === 'done' ? 'Version confirmed' : ($delivery['label'] ?? 'Unavailable')) ?></div>
                <?php if ($delivery && in_array($delivery['tone'], ['busy', 'error'], true)) { ?><small><?= $e($delivery['note']) ?></small><?php } ?>
            </div>
        </div>
        <?= Field::deviceMetrics($report, $connected, DeviceMetrics::deviceId($report)) ?>
        <?php if ($server->lastSeen !== null) { ?>
            <div class="field"><span>Last contact</span><time datetime="<?= $e($server->lastSeen->format(DATE_ATOM)) ?>"><?= $e(ActivityView::when($server->lastSeen)) ?></time></div>
        <?php } ?>
    </main>
</section>
<?php } ?>
<?php if ($canPair) { ?>
<?php include __DIR__ . '/connection.tpl.php'; ?>
<?php } ?>
<?php if (!$canPair || $players !== []) { ?>
<section class="widget is-list" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header>
        <h2>PLAYERS</h2>
    </header>
    <?php if ($players !== []) { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>PLAYER</th><th>Software version</th><th>Assigned page</th><th>Playback</th><th>Device health</th></tr></thead>
                <tbody>
                <?php foreach ($players as $player) {
                    $playerLink = $this->link('player', (int) $player->id);
                    $assignment = $published[(string) $player->key] ?? null;
                    $publishedNode = $assignment['node'] ?? null;
                    $node = $player->relationId('node');
                    $assignedPage = $this->pages->label($node);
                    $reportedPage = $this->reportedPage($player, $assignment);
                    $version = $player->reported['version'] ?? null;
                    [$playbackClass, $playbackLabel] = Signage::playbackStatus($player, isset($publishedNode) ? (int) $publishedNode : null);
                    ?>
                    <tr>
                        <td data-table-subject><?= Signage::playerDot($player) ?> <a class="ajax" href="<?= $e($playerLink) ?>"><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-monitor-play' ?>"></i> <?= $e($player->name) ?></a>
                            <?php if (($number = DeviceMetrics::deviceId($report, (string) $player->key)) !== null) { ?><br><small class="nowrap" title="Device ID">fluxo-<?= $e($number) ?></small><?php } ?>
                        </td>
                        <td data-table-summary><?= Field::softwareVersion($player->reported) ?></td>
                        <td data-table-preview-only<?= $node !== null && $assignedPage !== $reportedPage ? ' data-table-summary' : '' ?>>
                            <?php if ($node !== null) { ?><span data-table-mobile-only>Assigned </span><?= $e($assignedPage) ?><?php } else { ?>—<?php } ?>
                        </td>
                        <td <?= $node === null ? 'data-table-inline' : 'data-table-summary data-table-preview-only' ?>>
                            <?php if ($node === null) { ?>
                                <a class="button submit ajax" href="<?= $e($playerLink) ?>" data-focus-id="assignment-<?= (int) $player->id ?>" aria-label="Choose a page for <?= $e($player->name) ?>"><i class="cmsIcon cmsIcon-file" aria-hidden="true"></i><span>Choose a page</span></a>
                            <?php } else { ?>
                                <?= Signage::playbackIcon($playbackClass) ?> <strong><?= $e($playbackLabel) ?></strong>
                                <?php if ($reportedPage !== null) { ?>
                                    <small> · <?= $playbackClass === 'playing' ? '' : 'Last reported ' ?><?= $e($reportedPage) ?><?= $version !== null ? ' · v' . (int) $version : '' ?></small>
                                <?php } ?>
                            <?php } ?>
                        </td>
                        <td><?= Field::playerHealth($player->reported, Intake::playerOnline($player)) ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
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
                            <p class="cmsHint"><i class="cmsIcon cmsIcon-cube" aria-hidden="true"></i> <?= $e($server->name) ?></p>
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
<?php $settings = null;
if ($mayOperate && $server->contentOnly && !$canPair) {
    $remotePlayer = null;
    include __DIR__ . '/server-maintenance.tpl.php';
} ?>
<details class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="server-settings"<?= $this->advancedGroup === 'server-settings' ? ' open' : '' ?>>
    <summary><h2>SERVER settings</h2></summary>
    <main class="cmsBoxSplit">
        <section class="widget">
            <header><h3>CMS settings</h3></header>
            <main class="fieldGrid is-stack">
                <?php if (!$canPair) { ?>
                    <?= Field::text('Display name in CMS', 'name', $server->name) ?>
                <?php } ?>
                <?= Field::select('Hub', 'hub', $server->relationId('hub'), $hubs) ?>
            </main>
        </section>
        <section class="widget">
            <header><h3>Device settings</h3></header>
            <main class="fieldGrid is-stack">
                <?php $deviceId = DeviceMetrics::deviceId($report); ?>
                <div class="cmsBoxSplit">
                    <?= Field::readonly('Device ID', $deviceId ? 'fluxo-'.$deviceId : 'Not reported') ?>
                    <?= Field::readonly('VPN address', DeviceMetrics::vpnAddress($report)) ?>
                </div>
                <?php if ($settings) { ?>
                    <form class="fieldGrid is-stack" method="put" action="configureServer" data-signal>
                        <?php $settingFields('Save SERVER name'); ?>
                        <label class="field"><span>Device name</span>
                            <input name="name" maxlength="80" value="<?= $e($settings['name']) ?>">
                            <?php if ($deviceId) { ?><small>Renaming keeps the address fluxo-<?= $e($deviceId) ?>.local.</small><?php } ?>
                        </label>
                        <div class="cmsBoxActions is-start"><?php $settingButton('Save device name'); ?></div>
                    </form>
                <?php } elseif ($server->contentOnly) { ?>
                    <?= Field::readonly('Device name', $report['remoteControl']['settings']['name'] ?? 'Not reported') ?>
                    <?php if ($mayOperate && !$canPair) { ?>
                        <small class="tagsHint"><?= !$online ? 'Connect the SERVER to change device settings.'
                            : (!$control || $disabled ? 'Enable remote control in SERVER Config to manage device settings.'
                            : (!$approvals ? 'Set up approvals in Sign-in &amp; Security to change device settings.'
                            : 'This SERVER has not reported its device settings yet.')) ?></small>
                    <?php } ?>
                <?php } ?>
                <?php if ($mayOperate && $server->contentOnly && !$canPair) include __DIR__.'/usb.tpl.php'; ?>
            </main>
        </section>
    </main>
    <footer>
        <button type="button" data-cms-action class="button" data-focus-id="remove-server-<?= (int) $server->id ?>"
            <?= $players !== [] ? 'disabled title="Remove its PLAYERS first"' : 'data-on_click="userConfirm" data-action="remove" data-confirm="Remove this SERVER?"' ?>><i class="cmsIcon cmsIcon-trash" aria-hidden="true"></i><span>Remove from CMS</span></button>
    </footer>
</details>
<?php if ($settings) include __DIR__.'/network.tpl.php'; ?>
<details class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="versions"<?= $this->advancedGroup === 'versions' ? ' open' : '' ?>>
    <summary><h2>Versions</h2></summary>
    <main class="fieldGrid is-stack">
        <?php if ($mayOperate) { ?>
            <?= Field::select('Playback after verification', 'autoActivate', $server->autoActivate ? '1' : '0',
                ['0' => 'Wait for Activate', '1' => 'Play after verification'], '',
                'Applies to Publish all and Deliver. With Wait for Activate, the current version keeps playing until you select Activate in the SERVER step.') ?>
        <?php } ?>
        <?php if ($server->contentOnly) { ?>
            <p class="tagsHint">Roll back restores an older version from the CMS. The current version plays while the SERVER downloads and checks the files it needs.</p>
        <?php } ?>
        <div class="cmsBoxActions is-start">
            <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="build"
                data-confirm="Build a new version of this SERVER? It exports the pages of its PLAYERS. The first build copies all media and can take minutes." title="Prepare a version to preview before publishing"<?= $players === [] ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-hammer" aria-hidden="true"></i><span>Build version</span></button>
            <?php if (($n = $state->activatable()) !== null) { ?>
                <button type="button" data-cms-action class="button submit" data-on_click="userConfirm" data-action="activate" data-number="<?= $n ?>" data-confirm="Play v<?= $n ?> on this SERVER now? All PLAYERS on this SERVER reload."><i class="cmsIcon cmsIcon-play" aria-hidden="true"></i><span>Activate v<?= $n ?></span></button>
            <?php } ?>
            <?php if (($n = $state->rollBackTo()) !== null) { ?>
                <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="rollBack" data-number="<?= $n ?>"
                    data-focus-id="rollback-<?= (int) $server->id ?>" data-confirm="Restore v<?= $n ?> for all PLAYERS on this SERVER? The SERVER downloads any missing files and switches playback once the version is verified."><i class="cmsIcon cmsIcon-rotate-left" aria-hidden="true"></i><span>Roll back to v<?= $n ?></span></button>
            <?php } ?>
            <?php if ($consolidatable) { ?>
                <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="consolidate"
                    data-confirm="Make v<?= (int) $latest->number + 1 ?>: the content of v<?= (int) $latest->number ?>, every file in its own folder (copied, nothing rendered)? Deliver it; then the older versions can be removed." title="The latest again, every file in its own folder, so that the older versions can go"><i class="cmsIcon cmsIcon-rectangle-history" aria-hidden="true"></i><span>Consolidate</span></button>
            <?php } ?>
            <?php if ($unused !== []) { ?>
                <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="removeUnused"
                    data-confirm="<?= $e('Remove ' . $vList($unused) . ' from the CMS history? These versions will no longer be available for rollback.') ?>" title="Remove saved versions that playback and upcoming deliveries do not need"><i class="cmsIcon cmsIcon-trash" aria-hidden="true"></i><span>Remove unused</span></button>
            <?php } ?>
        </div>
        <?php if ($versions === []) { ?>
            <p class="tagsHint">No versions yet.</p>
        <?php } else { ?>
            <div class="tableScroll">
                <table class="hover">
                    <thead><tr><th scope="col">Version</th><th scope="col">Status</th><th scope="col">Built</th><th scope="col">Content</th><th scope="col">Changes</th><?php if ($previewAvailable) { ?><th scope="col">Preview</th><?php } ?><th scope="col">Actions</th></tr></thead>
                    <tbody>
                    <?php foreach ($versions as $version) {
                        $n = (int) $version->number;
                        $isActive = $activeVersion === "v$n";
                        $change = $changes[(int) $version->id] ?? null;
                        $manifest = $manifests[(int) $version->id] ?? null;
                        $based = $manifest?->basedOn() ?? [];
                        $onServer = in_array($n, $held, true);
                        $requested = $n === (int) ($server->deliverVersion?->number ?? 0);
                        $fetching = $n === (int) ($server->reported['transfer']['version'] ?? 0); ?>
                        <tr>
                            <td data-table-subject><strong>v<?= $n ?></strong></td>
                            <td data-table-summary>
                                <?php if ($isActive) { ?><strong>Active</strong>
                                <?php } elseif ($onServer) { ?>Ready on server
                                <?php } elseif ($fetching) { ?>Downloading
                                <?php } elseif ($requested) { ?>Queued
                                <?php } else { ?>In CMS<?php } ?>
                            </td>
                            <td><div>
                                <?php if ($version->created !== null) { ?><time class="nowrap" datetime="<?= $e($version->created->format(DATE_ATOM)) ?>"><?= $e(ActivityView::when($version->created)) ?></time><?php } else { ?>—<?php } ?>
                                <?php if ($version->createdBy !== null) { ?><br><small><?= $e($version->createdBy->name) ?></small><?php } ?>
                            </div></td>
                            <td><div><?= (int) $version->files ?> files · <?= $e(\str::formatbytes((int) ($version->size?->value ?? 0))) ?>
                                <?php if ($based !== []) { ?><br><small>Reuses files from <?= $e($vList($based)) ?></small><?php } ?></div></td>
                            <td>
                                <?php if ($change === null) { ?>—
                                <?php } else { ?>
                                    <div>
                                        <span title="Added, changed and removed files"><?= $e("+{$change['added']} ~{$change['changed']} −{$change['removed']}") ?></span><br>
                                        <small title="Size of new and changed files compared with the previous version"><?= $e(\str::formatbytes($change['bytes'])) ?> changed</small>
                                    </div>
                                <?php } ?>
                            </td>
                            <?php if ($previewAvailable) { ?>
                                <td class="signageOpen">
                                    <?php if ($change !== null) {
                                        $start = Preview::baseOf((int) $server->id, $n) . 'player/'; ?>
                                        <a href="<?= $e($start) ?>" target="_blank" rel="noopener noreferrer" title="The start page of the version">Start</a>
                                        <?php foreach ($this->playersIn($server, $version) as $key => $name) { ?>
                                            · <a href="<?= $e($start . '?key=' . rawurlencode($key)) ?>" target="_blank" rel="noopener noreferrer" title="As PLAYER <?= $e($name) ?>"><?= $e($name) ?></a>
                                        <?php } ?>
                                    <?php } else { echo '—'; } ?>
                                </td>
                            <?php } ?>
                            <td class="icons" data-table-inline><ul>
                                <?php $confirm = $server->autoActivate
                                    ? "Deliver v$n for all PLAYERS on this SERVER? It plays it as soon as it is checked."
                                    : "Deliver v$n for all PLAYERS on this SERVER? It fetches it; Activate plays it."; ?>
                                <?php if ($server->contentOnly && $n < $activeNumber && !$requested) { ?>
                                    <li><button type="button" data-cms-action class="button" data-number="<?= $n ?>" aria-label="Restore v<?= $n ?>" data-focus-id="restore-v<?= $n ?>"
                                        data-on_click="userConfirm" data-action="rollBack" data-confirm="Restore v<?= $n ?> for all PLAYERS on this SERVER? The SERVER verifies the content before switching playback."><i class="cmsIcon cmsIcon-rotate-left" aria-hidden="true"></i><span>Restore</span></button></li>
                                <?php } elseif (!$isActive && !$onServer && !$requested) { ?>
                                    <li><button type="button" data-cms-action class="button" data-number="<?= $n ?>"
                                        data-on_click="userConfirm" data-action="deliver" data-confirm="<?= $e($confirm) ?>"><i class="cmsIcon cmsIcon-download" aria-hidden="true"></i><span>Deliver</span></button></li>
                                <?php } ?>
                                <?php $option = $options[$n] ?? ['state' => 'kept', 'why' => '']; ?>
                                <?php if ($option['state'] === 'used') { ?>
                                    <li><button type="button" class="button icononly" disabled aria-label="v<?= $n ?> is used by <?= $e($vList($option['by'])) ?>"
                                        title="<?= $e('Used by ' . $vList($option['by']) . ': removing that one removes this one too') ?>"><i class="cmsIcon cmsIcon-link"></i></button></li>
                                <?php } elseif ($option['state'] === 'remove') {
                                    $with = $option['with'];
                                    $confirm = 'Remove v' . $n . ($with !== [] ? ' and ' . $vList($with) . ' (it uses their files)' : '') . ' from the CMS history? The removed versions will no longer be available for rollback.'; ?>
                                    <li><button type="button" data-cms-action class="button icononly" data-number="<?= $n ?>" aria-label="Remove v<?= $n ?>"
                                        data-on_click="userConfirm" data-action="removeVersion" data-confirm="<?= $e($confirm) ?>"
                                        title="<?= $e('Remove v' . $n . ($with !== [] ? ' with ' . $vList($with) : '')) ?>"><i class="cmsIcon cmsIcon-trash"></i></button></li>
                                <?php } ?>
                            </ul></td>
                        </tr>
                    <?php } ?>
                    </tbody>
                </table>
            </div>
        <?php } ?>
    </main>
</details>
<details class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="server-terminal">
    <summary><h2>Terminal setup</h2></summary>
    <main class="fieldGrid is-stack">
        <h3>fluxo SERVER</h3>
        <?php if (str_starts_with($hubUrl, 'https://')) { ?>
            <p class="tagsHint">For a SERVER that needs terminal setup, run <code>sudo fluxo-server cms-connect</code> and paste this line at the prompt.</p>
            <pre class="signageCode"><?= $e((string) json_encode(['hub' => $hubUrl, 'key' => (string) $server->key], JSON_UNESCAPED_SLASHES)) ?></pre>
        <?php } else { ?>
            <p class="tagsHint">Configure an HTTPS hub address to connect a fluxo SERVER.</p>
        <?php } ?>
        <h3>Separate DEV SERVER</h3>
        <p class="tagsHint">On the DEV host, run this from <code>vendor/systopic/signage/server/</code>.</p>
        <pre class="signageCode"><?= $e('bash install.sh --hub ' . $hubUrl . ' --key ' . $server->key) ?></pre>
        <?php if (DevServer::applies($server)) { ?>
            <h3>On this machine</h3>
            <p class="tagsHint">Run a local test SERVER with Python 3, or use <em>Start</em> under Activity. Press Ctrl+C to stop the command.</p>
            <pre class="signageCode"><?= $e(DevServer::command($server)) ?></pre>
            <?php if ($players !== []) { ?>
                <p class="tagsHint">Open the test PLAYERS in a separate browser window.</p>
                <pre class="signageCode"><?= $e(implode("\n", array_map(static fn($p): string => DevServer::playerUrl($server, $p), $players))) ?></pre>
                <p class="tagsHint">Append <code>&amp;debug=1</code> to a PLAYER URL to open its debug tools.</p>
            <?php } ?>
        <?php } ?>
    </main>
</details>
<details class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="activity"<?= $this->advancedGroup === 'activity' ? ' open' : '' ?>>
    <summary><h2>Activity</h2></summary>
    <main class="fieldGrid is-stack">
        <div>
            <h3>Commands</h3>
            <?php if ($mayOperate && !$server->contentOnly && DevServer::emulated($server)) { ?>
                <?php // played on this machine by server/dev/dev-server-daemon.py: start here, restart and stop are commands to it ?>
                <?php if ($statusClass === 'is-online') { ?>
                    <?= $commandButton('restart', 'Restart', 'Restart the DEV SERVER on this machine (agent and web SERVER of the PLAYERS)? It starts anew with the current code; its PLAYERS reconnect.') ?>
                    <?= $commandButton('stop', 'Stop', 'Stop the DEV SERVER on this machine (agent and web SERVER of the PLAYERS)?') ?>
                <?php } else { ?>
                    <button type="button" data-cms-action class="button" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-on_click="startDev"
                        title="Start the DEV SERVER on this machine, without a console (output: <?= $e(DevServer::logFile($server)) ?>)"><i class="cmsIcon cmsIcon-play" aria-hidden="true"></i><span>Start</span></button>
                <?php } ?>
            <?php } elseif ($mayOperate && !$server->contentOnly) { ?>
                <?= $commandButton('restart', 'Restart services', 'Restart the web SERVER and Centrifugo on this SERVER? Its PLAYERS reconnect.') ?>
                <?= $commandButton('reboot', 'Reboot', 'Reboot this SERVER? Its PLAYERS lose the connection for a minute or two.') ?>
            <?php } ?>
            <?php if ($mayOperate && $players !== [] && !$server->contentOnly) { ?>
                <?= $commandButton('identify', 'Identify all', 'Show name and key on every screen of this SERVER for 15 seconds?') ?>
                <?= $commandButton('reload', 'Reload all', 'Reload every PLAYER of this SERVER?') ?>
            <?php } ?>
            <?= ActivityView::commands(Activity::commandsOf($this->scope, (int) $server->id), $link) ?>
        </div>
        <?php $this->withView('events'); ?>
        <?php if ($server->contentOnly && \Systopic\System\Auth\Session::isSuperuser()) $this->withView('denials'); ?>
    </main>
</details>
