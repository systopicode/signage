<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\Signage\Hub\Maintenance;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Hub\ScreenshotRoutes;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Tables\Players\Model as Player;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$player = $this->player;
$server = $player->server;
[$statusClass, $status] = Signage::playerStatus($player);
$servers = array_map(static fn($s): string => (string) $s->name, $this->serversById());
$pages = $this->pages;
$node = $player->relationId('node');
$active = $server?->activeVersion;
$seen = $player->reported;
$published = $active !== null ? ($this->publishedPlayers($server, $active)[(string) $player->key] ?? null) : null;
$publishedNode = $published['node'] ?? null;
[$playbackClass, $playbackLabel] = Signage::playbackStatus($player, isset($publishedNode) ? (int) $publishedNode : null);
$screenshot = ScreenshotRoutes::forPlayer($player);
$playerConfig = $screenshot === null ? null : substr($screenshot, 0, -strlen('#screenshot'));
$origin = ScreenshotRoutes::applianceOrigin($server);
$mayOperate = Signage::mayOperateDevices();
$actor = $mayOperate ? Signage::userId() : null;
$approvalLink = $actor === null ? null : \Systopic\System\Auth\Approval::reviewUrl();
$grant = $approvalLink === null ? null : Maintenance::target($player);
$routine = isset($grant['routine']);
$maintenance = $actor === null || $grant === null ? null : Maintenance::view($player, $actor);
$displayModes = $seen['display_modes'] ?? [];
$rotation = $seen['display_rotation'] ?? null;
$reportedTurn = $rotation ?? (['normal'=>0, 'right'=>1, 'inverted'=>2, 'left'=>3][strtolower($seen['rotation'] ?? '')] ?? null);
$modeKey = $seen['preferred_display_mode'] ?? 'auto';
$resolution = 'auto';
$rates = ['auto'=>['auto'=>'Automatic']];
foreach ($displayModes as $mode) {
    $size = $mode['width'].'x'.$mode['height'];
    $hz = rtrim(rtrim(number_format($mode['millihertz'] / 1000, 3, '.', ''), '0'), '.');
    $rates[$size][$mode['key']] = $hz.' Hz';
    if ($mode['key'] === $modeKey) $resolution = $size;
}
$controls = $actor !== null && $server?->contentOnly && ($seen['playback_controls'] ?? false);
$busy = $grant === null || $grant['until'] <= time() + 5 || ($maintenance['state'] ?? '') === 'pending';
$commandButton = static fn(string $command, string $label, string $confirm = ''): string => sprintf(
    '<button type="button" data-cms-action class="button" data-kind="player" data-object_id="%d" %s data-command="%s"><i class="cmsIcon cmsIcon-%s" aria-hidden="true"></i><span>%s</span></button>',
    (int) $player->id,
    $confirm === '' ? 'data-on_click="command"' : 'data-on_click="userConfirm" data-action="command" data-confirm="' . htmlspecialchars($confirm, ENT_QUOTES) . '"',
    $command, ActivityView::commandIcon($command), htmlspecialchars($label, ENT_QUOTES)
);
// The player in a window of this machine, while the DEV server runs: to open and, for another browser, to copy.
$dev = $server !== null && !$server->contentOnly && DevServer::applies($server) ? DevServer::playerUrl($server, $player) : null;
$open = static fn(string $url, string $icon, string $label): string => sprintf(
    '<a class="button icononly" href="%1$s" target="_blank" rel="noopener" title="%3$s" aria-label="%3$s"><i class="cmsIcon %2$s" aria-hidden="true"></i></a>'
    . '<button type="button" class="button transparent icononly signageCopy" data-copy="%1$s" title="Copy the link: %3$s" aria-label="Copy the link: %3$s"><i class="cmsIcon cmsIcon-copy" aria-hidden="true"></i></button>',
    htmlspecialchars($url, ENT_QUOTES), $icon, htmlspecialchars($label, ENT_QUOTES)
);
?>
<header class="signageHead">
    <h1><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-monitor-play' ?>"></i><span title="<?= $e($player->name) ?>"><?= $e($player->name) ?></span></h1>
    <span class="signageState"><?= Signage::playerDot($player) ?><?= $e($status) ?></span>
    <?php if ($playerConfig !== null) { ?>
        <a class="button" href="<?= $e($playerConfig) ?>" target="_blank" rel="noopener"><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span>Open PLAYER Config</span></a>
    <?php } ?>
</header>
<?php if ($server !== null) { ?>
<section class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>">
    <header><h2>Publish</h2></header>
    <main>
        <?= Field::livePublication('player-'.(int)$player->id, $this->publicationStatus($server, $player)) ?>
    </main>
</section>
<?php } ?>
<section class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>">
    <header>
        <h2>Screen</h2>
        <?php if ($node !== null) { ?>
            <button type="button" class="button" data-cms-action data-on_click="checkStatus"><i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Check playback</span></button>
        <?php } ?>
        <?php if ($server !== null && !$server->contentOnly && $mayOperate) { ?>
            <?= $commandButton('identify', 'Identify') ?>
            <?= $commandButton('reload', 'Reload') ?>
            <?= ($seen['screen'] ?? '') === 'off'
                ? $commandButton('screenOn', 'Screen on')
                : $commandButton('screenOff', 'Screen off', 'Turn this screen black until Screen on?') ?>
        <?php } ?>
    </header>
    <main class="fieldGrid is-stack">
        <p class="cmsHint" role="status"><?= Signage::playbackIcon($playbackClass) ?><strong><?= $e($playbackLabel) ?></strong></p>
        <?= Field::connection($statusClass, $status) ?>
        <?php if ($server === null && ($reportedPage = $this->reportedPage($player, null)) !== null) { ?>
            <div class="field"><span>Last reported on screen</span>
                <div><?= $e($reportedPage) ?><?= !empty($seen['version']) ? ' · v' . (int) $seen['version'] : '' ?></div>
            </div>
        <?php } ?>
        <?= Field::deviceMetrics($seen, $statusClass === 'is-online', DeviceMetrics::deviceId($server?->reported ?? [], (string) $player->key)) ?>
        <?php if ($player->lastSeen !== null) { ?>
            <div class="field"><span>Last contact</span><time datetime="<?= $e($player->lastSeen->format(DATE_ATOM)) ?>"><?= $e(ActivityView::when($player->lastSeen)) ?></time></div>
        <?php } ?>
        <?php if (!empty($seen['error'])) { ?><?= Field::readonly('Playback error', $seen['error']) ?><?php } ?>
        <?php if ($mayOperate || !empty($seen['url'])) { ?>
            <div class="cmsBoxSplit">
                <?php if ($mayOperate) {
                    $searchUrl = $this->href . 'searchAssignmentPages';
                    include __DIR__ . '/assignment.tpl.php';
                } ?>
                <?php if (!empty($seen['url'])) { ?><?= Field::readonly('Reported address', $seen['url']) ?><?php } ?>
            </div>
        <?php } ?>
    </main>
    <?php if ($dev !== null) { ?>
        <footer>
            <?= $open($dev, 'cmsIcon-eye', 'Open the PLAYER on the DEV SERVER') ?>
            <?= $open($dev . '&debug=1', 'cmsIcon-bug', 'Open the PLAYER on the DEV SERVER with the debug tool') ?>
        </footer>
    <?php } ?>
</section>
<?php if ($server?->contentOnly && $actor !== null) {
    $remotePlayer = $player;
    include __DIR__ . '/maintenance.tpl.php';
} ?>
<details class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>" data-advanced_group="player-settings"<?= $this->advancedGroup === 'player-settings' ? ' open' : '' ?>>
    <summary><h2>PLAYER settings</h2></summary>
    <main class="cmsBoxSplit">
        <section class="widget">
            <header><h3>CMS settings</h3></header>
            <main class="fieldGrid is-stack">
                <?= Field::text('Display name in CMS', 'name', $player->name) ?>
                <?= Field::select('SERVER', 'server', $player->relationId('server'), $servers) ?>
            </main>
        </section>
        <?php if ($server?->contentOnly) { ?>
            <section class="widget">
                <header><h3>Device settings</h3></header>
                <main class="fieldGrid is-stack">
                    <?php $deviceId = DeviceMetrics::deviceId($server->reported, (string)$player->key); ?>
                    <?= Field::readonly('Device ID', $deviceId ? 'fluxo-'.$deviceId : 'Not reported') ?>
                    <?php if ($controls && $grant) { ?>
                        <form class="fieldGrid is-stack" method="put" action="maintenanceLabel">
                            <label class="field"><span>Device name</span>
                                <input name="deviceName" value="<?= $e($seen['label'] ?? '') ?>" required maxlength="80"<?= $busy || $routine ? ' disabled' : '' ?>>
                            </label>
                            <?php if ($routine) { ?>
                                <small class="tagsHint">To rename this PLAYER, open extended maintenance in SERVER Config.</small>
                            <?php } ?>
                            <div class="cmsBoxActions is-start">
                                <button type="submit" class="button submit" data-operation="label"<?= $busy || $routine ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-<?= $routine ? 'lock' : 'check' ?>" aria-hidden="true"></i><span>Save device name</span></button>
                            </div>
                        </form>
                    <?php } else { ?>
                        <?= Field::readonly('Device name', $seen['label'] ?? 'Not reported') ?>
                    <?php } ?>
                    <?php if ($actor !== null) include __DIR__.'/usb.tpl.php'; ?>
                </main>
            </section>
        <?php } ?>
    </main>
    <footer>
        <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="remove" data-focus-id="remove-player-<?= (int) $player->id ?>"
            data-confirm="Remove this PLAYER from the CMS? This deletes the assignment. The device stays paired with the SERVER and can keep playing the active version."><i class="cmsIcon cmsIcon-trash" aria-hidden="true"></i><span>Remove from CMS</span></button>
    </footer>
</details>
<details class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>" data-advanced_group="player-display"<?= $this->advancedGroup === 'player-display' ? ' open' : '' ?>>
    <summary><h2>Display and interaction</h2></summary>
    <main class="fieldGrid is-stack">
        <?php if ($server?->contentOnly) { ?>
            <div class="cmsBoxSplit">
            <section class="widget">
                <header><h3>Display</h3></header>
                <main class="fieldGrid is-stack">
                    <?php if (!$grant && ($displayModes || $controls)) { ?>
                        <p class="tagsHint">Check the PLAYER connection and CMS maintenance on the SERVER to change these settings.</p>
                    <?php } ?>
                    <?php if (!isset($seen['display']) && !isset($seen['rotation'])
                        && !isset($seen['page_scrolling']) && !isset($seen['playback_area'])) { ?>
                        <p class="tagsHint">Waiting for the PLAYER to report its display and scrolling settings.</p>
                    <?php } else { ?>
                        <div class="cmsBoxSplit">
                            <div class="field"><span>Display signal</span><div><?= $e($seen['display'] ?? 'Not reported') ?></div></div>
                            <?php if (isset($seen['playback_area']['width'], $seen['playback_area']['height'])) { ?>
                                <div class="field"><span>Playback size</span><div><?= (int) $seen['playback_area']['width'] ?> × <?= (int) $seen['playback_area']['height'] ?> px</div></div>
                            <?php } ?>
                            <?php if (!$grant || !$displayModes || $rotation === null) { ?>
                                <div class="field"><span>System rotation</span><div><?= $reportedTurn === null ? 'Unavailable' : (int)$reportedTurn * 90 . '°' ?></div></div>
                            <?php } ?>
                            <?php if (!$controls || !isset($seen['page_scrolling'])) { ?>
                                <div class="field"><span>Page scrolling</span><div><?= isset($seen['page_scrolling']) ? ($seen['page_scrolling'] ? 'On' : 'Off') : 'Not reported' ?></div></div>
                            <?php } ?>
                        </div>
                    <?php } ?>
                    <?php if ($grant && $displayModes !== []) { ?>
                        <form class="fieldGrid is-stack" method="put" action="maintenanceDisplay" data-signal>
                            <div class="cmsBoxSplit">
                                <label class="field"><span>Resolution</span>
                                    <select name="resolution" data-options-for="mode"<?= $routine || $busy ? ' disabled' : '' ?>>
                                        <?php foreach ($rates as $size=>$options) { ?>
                                            <option value="<?= $e($size) ?>" data-options="<?= $e(json_encode($options, JSON_THROW_ON_ERROR)) ?>"<?= $resolution === $size ? ' selected' : '' ?>><?= $size === 'auto' ? 'Automatic' : $e(str_replace('x',' × ',$size)).' px' ?></option>
                                        <?php } ?>
                                        <option value="custom" data-options='{"custom":"Custom"}'>Custom…</option>
                                    </select>
                                </label>
                                <?php if ($routine) { ?>
                                    <input type="hidden" name="mode" value="<?= $e($modeKey) ?>">
                                <?php } ?>
                                <label class="field" data-rate><span>Refresh rate</span>
                                    <select<?= $routine ? ' disabled' : ' name="mode" required'.($busy ? ' disabled' : '') ?>>
                                        <?php foreach ($rates[$resolution] as $key=>$rate) { ?>
                                            <option value="<?= $e($key) ?>"<?= $modeKey === $key ? ' selected' : '' ?>><?= $e($rate) ?></option>
                                        <?php } ?>
                                    </select>
                                </label>
                            </div>
                            <?php if ($routine) { ?>
                                <small class="tagsHint"><i class="cmsIcon cmsIcon-lock" aria-hidden="true"></i> To change resolution or refresh rate, enable extended maintenance for this PLAYER in SERVER Config.</small>
                            <?php } else { ?>
                                <div class="signal-fields">
                                    <div class="cmsBoxSplit">
                                        <label class="field"><span>Width (px)</span><input name="width" type="number" min="1" max="16384" disabled required></label>
                                        <label class="field"><span>Height (px)</span><input name="height" type="number" min="1" max="16384" disabled required></label>
                                        <label class="field"><span>Refresh rate (Hz)</span><input name="hz" type="number" step="0.001" min="1" max="1000" disabled required></label>
                                    </div>
                                    <p class="tagsHint">Enter a resolution and refresh rate supported by this PLAYER.</p>
                                </div>
                            <?php } ?>
                            <?php if ($rotation !== null) { ?>
                                <label class="field"><span>System rotation</span>
                                    <select name="rotation" required<?= $busy ? ' disabled' : '' ?>>
                                        <?php foreach ([0, 90, 180, 270] as $i => $degrees) { ?>
                                            <option value="<?= $i ?>"<?= $rotation === $i ? ' selected' : '' ?>><?= $degrees ?>°</option>
                                        <?php } ?>
                                    </select>
                                </label>
                            <?php } ?>
                            <?php if (!$routine || $rotation !== null) { ?>
                                <div class="cmsBoxActions is-start">
                                    <button class="button submit" type="submit"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-check" aria-hidden="true"></i><span>Apply to PLAYER</span></button>
                                </div>
                            <?php } ?>
                        </form>
                    <?php } ?>
                </main>
            </section>
            <section class="widget">
                <header><h3>Interaction</h3></header>
                <main class="fieldGrid is-stack">
                    <?php if ($controls) { ?>
                        <div class="fieldGrid is-stack">
                            <?php foreach (['page_scrolling'=>['Allow page scrolling','scroll','scrolling'], 'pointer_visible'=>['Show mouse pointer','pointer','pointer']] as $setting=>[$caption,$operation,$name]) {
                                if (!is_bool($seen[$setting] ?? null)) continue; ?>
                                <label class="checkbox"><span><?= $caption ?></span>
                                    <input type="checkbox" name="<?= $name ?>" class="switch tinyswitch" data-on_change="maintenanceOrder"
                                        data-operation="<?= $operation.($seen[$setting] ? 'Off' : 'On') ?>"<?= $seen[$setting] ? ' checked' : '' ?><?= $busy ? ' disabled' : '' ?>>
                                    <div><div></div></div></label>
                            <?php } ?>
                        </div>
                    <?php } ?>
                    <?= Field::select('Page navigation', 'reach', $player->reach ?? Player::REACH_LINKS, Player::REACHES, '', 'Publish the page to update which linked pages are available.') ?>
                </main>
            </section>
            </div>
        <?php } else { ?>
            <div class="cmsBoxSplit">
                <?= Field::text('Width (px)', 'width', $player->width, '', '', 'number') ?>
                <?= Field::text('Height (px)', 'height', $player->height, '', '', 'number') ?>
                <?= Field::select('Orientation', 'orientation', $player->orientation, Player::ORIENTATIONS) ?>
                <?= Field::select('Input', 'input', $player->input, Player::INPUTS) ?>
                <?= Field::select('Page navigation', 'reach', $player->reach ?? Player::REACH_LINKS, Player::REACHES, '', 'Publish the page to update which linked pages are available.') ?>
            </div>
        <?php } ?>
    </main>
</details>
<details class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>" data-advanced_group="player-manual"<?= $this->advancedGroup === 'player-manual' ? ' open' : '' ?>>
    <summary><h2>Manual kiosk setup</h2></summary>
    <main class="fieldGrid is-stack">
        <p class="tagsHint">For a separate kiosk browser only. Paired PLAYERS get their page automatically.</p>
        <?php if ($origin !== null || $dev !== null) { ?>
            <?= Field::readonly('Kiosk URL', $origin === null ? $dev : $origin . '/player/?key=' . rawurlencode((string) $player->key)) ?>
        <?php } else { ?>
            <p class="tagsHint">The kiosk URL appears once this SERVER reports its address.</p>
        <?php } ?>
        <?= Field::readonly('Key', $player->key) ?>
    </main>
</details>
