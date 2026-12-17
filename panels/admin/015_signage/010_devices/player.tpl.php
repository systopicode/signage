<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\ServerState;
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
$options = Field::pageOptions($pages->pages, null, $server !== null ? 'Choose a page' : '— none —');
$editUrl = $node !== null ? \http::$root . 'admin/pages/?id=' . (int) $node : null;
$active = $server?->activeVersion;
$state = $server !== null ? new ServerState($server) : null;
$serverVersion = $state?->plays() ?? '—';
$seen = $player->reported;
$published = $active !== null ? ($this->publishedPlayers($server, $active)[(string) $player->key] ?? null) : null;
$publishedNode = $published['node'] ?? null;
$reportedPage = $this->reportedPage($player, $published);
[$playbackClass, $playbackLabel] = Signage::playbackStatus($player, isset($publishedNode) ? (int) $publishedNode : null);
$screenshot = ScreenshotRoutes::forPlayer($player);
$playerConfig = $screenshot === null ? null : substr($screenshot, 0, -strlen('#screenshot'));
$origin = ScreenshotRoutes::applianceOrigin($server);
$actor = Signage::mayOperateDevices() ? Signage::userId() : null;
$approvalLink = $actor === null ? null : \Systopic\System\Auth\Approval::reviewUrl();
$grant = $approvalLink === null ? null : Maintenance::target($player);
$maintenance = $actor === null || $grant === null ? null : Maintenance::view($player, $actor);
$displayModes = $seen['display_modes'] ?? [];
$controls = $grant !== null && ($seen['playback_controls'] ?? false);
$busy = ($maintenance['state'] ?? '') === 'pending';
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
    <h1><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-desktop' ?>"></i><span title="<?= $e($player->name) ?>"><?= $e($player->name) ?></span></h1>
    <span class="signageState"><?= Signage::playerDot($player) ?><?= $e($status) ?></span>
    <?php if ($playerConfig !== null) { ?>
        <a class="button" href="<?= $e($playerConfig) ?>" target="_blank" rel="noopener"><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span>Open Player Config</span></a>
    <?php } ?>
</header>
<section class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>">
    <header><h2>Publish</h2></header>
    <main>
        <?php if ($server !== null && $node === null) { ?>
            <p class="tagsHint">Choose the page for this screen.</p>
        <?php } ?>
        <?php if ($server !== null) {
            echo Field::publication([
                ['file', 'Assigned page', $pages->label($node) ?: 'Choose a page', $node ? 'Last edited · ' . ActivityView::reported($pages->pages[$node]['modified'] ?? null) : ''],
                ['server', 'Server · ' . $server->name, $serverVersion, $state->transfer() ?: ($state->wanted() !== '—' ? $state->wanted() : 'Last reported version')],
                ['desktop', $playbackLabel, ($reportedPage ?? 'No confirmed page') . (!empty($seen['version']) ? ' · v' . (int) $seen['version'] : ''),
                    isset($seen['playingSince']) && Intake::confirms($player, (int) ($server->reported['active'] ?? 0)) ? 'Observed since ' . ActivityView::reported($seen['playingSince']) : 'Last reported playback'],
            ], $state->transfer() !== '');
        } ?>
        <form class="fieldGrid is-stack" action="publishAssignment" method="put" data-confirm="<?= $e('Publish all assigned pages for all players on ' . $server?->name . '?') ?>"
            onsubmit="if (!confirm(this.dataset.confirm)) { event.stopImmediatePropagation(); return false; }">
            <?php if ($server === null) { ?>
                <?= Field::select('Page to display', 'node', $node ?? '', $options) ?>
            <?php } else { ?>
                <label class="field">
                    <span>Page to display</span>
                    <input type="search" name="search" value="<?= $e($pages->label($node)) ?>" autocomplete="off"
                        placeholder="Search pages by title" data-on_input="<?= $e($this->href . 'searchAssignmentPages') ?>" data-feedback="none"
                        data-kind="player" data-object_id="<?= (int) $player->id ?>"
                        aria-controls="assignment-pages-<?= (int) $player->id ?>" aria-autocomplete="list"
                        oninput="this.form.elements.value.value='';document.getElementById(this.getAttribute('aria-controls')).replaceChildren()"
                        onkeydown="if(event.key==='Enter'){event.preventDefault();this.form.querySelector('[data-node]')?.focus()}" required>
                </label>
                <input type="hidden" name="value" value="<?= (int) $node ?>">
                <div class="cmsChoices" id="assignment-pages-<?= (int) $player->id ?>" aria-live="polite"></div>
                <p class="tagsHint">Only this assignment changes. All assigned pages on <?= $e($server->name) ?> publish together.</p>
                <div class="cmsBoxActions is-start">
                    <button class="button submit" type="submit"><i class="cmsIcon cmsIcon-paper-plane" aria-hidden="true"></i><span>Publish all on this server</span></button>
                    <?php if ($editUrl !== null) { ?><a class="button ajax" href="<?= $e($editUrl) ?>"><i class="cmsIcon cmsIcon-pen" aria-hidden="true"></i><span>Edit page</span></a><?php } ?>
                </div>
            <?php } ?>
        </form>
    </main>
</section>
<section class="widget is-list" data-kind="player" data-object_id="<?= (int) $player->id ?>">
    <header>
        <h2>Screen</h2>
        <?php if ($node !== null) { ?>
            <button type="button" class="button" data-cms-action data-on_click="checkStatus"><i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Check playback</span></button>
        <?php } ?>
        <?php if ($server !== null && !$server->contentOnly && Signage::mayOperateDevices()) { ?>
            <?= $commandButton('identify', 'Identify') ?>
            <?= $commandButton('reload', 'Reload') ?>
            <?= ($seen['screen'] ?? '') === 'off'
                ? $commandButton('screenOn', 'Screen on')
                : $commandButton('screenOff', 'Screen off', 'Turn this screen black until Screen on?') ?>
        <?php } ?>
    </header>
    <main class="fieldGrid is-stack">
        <p class="cmsHint" role="status"><?= Signage::playbackIcon($playbackClass) ?><strong><?= $e($playbackLabel) ?></strong></p>
        <div class="field"><span>Connection</span><div><?= Signage::playerDot($player) ?> <?= $e($status) ?></div></div>
        <div class="field"><span>Active on server</span><div><?= $serverVersion !== '—' ? $e($serverVersion) : 'Nothing published yet' ?></div></div>
        <div class="field"><span><?= $playbackClass === 'playing' ? 'On screen' : 'Last reported on screen' ?></span>
            <div><?= $e($reportedPage ?? 'No playback reported') ?><?= !empty($seen['version']) ? ' · v' . (int) $seen['version'] : '' ?></div>
        </div>
        <?= Field::deviceMetrics($seen, $statusClass === 'is-online') ?>
        <?php if ($player->lastSeen !== null) { ?>
            <div class="field"><span>Last contact</span><time datetime="<?= $e($player->lastSeen->format(DATE_ATOM)) ?>"><?= $e(ActivityView::when($player->lastSeen)) ?></time></div>
        <?php } ?>
        <?php if ($grant !== null) { ?>
            <p class="tagsHint">Confirm within 40 seconds. You can also review requests in <a target="_blank" rel="noopener noreferrer" href="<?= $e($approvalLink) ?>">Sign-in &amp; Security</a>.</p>
            <div class="cmsBoxActions is-start">
                <button type="button" class="button" data-cms-action data-on_click="maintenanceOrder" data-operation="screenshot" data-focus-id="maintenance-screenshot"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-camera" aria-hidden="true"></i><span>Take screenshot</span></button>
                <button type="button" class="button" data-cms-action data-on_click="maintenanceOrder" data-operation="startDemo" data-focus-id="maintenance-start-demo"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-play" aria-hidden="true"></i><span>Start demo</span></button>
                <button type="button" class="button" data-cms-action data-on_click="maintenanceOrder" data-operation="endDemo" data-focus-id="maintenance-end-demo"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-stop" aria-hidden="true"></i><span>End demo</span></button>
                <?php if ($controls) { ?>
                    <?php foreach (['play' => ['play', 'Resume playback'], 'reload' => ['arrows-rotate', 'Reload']] as $operation => [$icon, $label]) { ?>
                        <button type="button" class="button" data-cms-action data-on_click="maintenanceOrder" data-operation="<?= $operation ?>"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-<?= $icon ?>" aria-hidden="true"></i><span><?= $label ?></span></button>
                    <?php } ?>
                <?php } ?>
            </div>
            <?php if ($maintenance !== null) { ?>
                <p class="tagsHint" role="status"><?= $e(match ($maintenance['state']) {
                    'pending' => 'Waiting for approval or the PLAYER. Use Check playback to check again.',
                    'applied' => isset($maintenance['image']) ? 'Screenshot captured.' : 'The Player applied the change.',
                    'expired' => 'The Player did not confirm the action in time.',
                    default => 'The Player could not apply the action. Check its current settings and try again.',
                }) ?></p>
                <?php if (isset($maintenance['image'])) { ?>
                    <img src="data:image/jpeg;base64,<?= $e($maintenance['image']) ?>" alt="Current Player output" style="max-width:100%;max-height:65vh;width:auto;height:auto">
                <?php } ?>
            <?php } ?>
        <?php } elseif ($server?->contentOnly && $actor !== null) { ?>
            <p class="tagsHint">Open CMS maintenance for this device in Server Config to take a screenshot or control the demo here.</p>
        <?php } ?>
        <?php if (!empty($seen['error']) || !empty($seen['url'])) { ?>
        <details class="cmsBox">
            <summary><h2>Playback details</h2></summary>
            <div class="cmsBoxBody fieldGrid is-stack">
                <?php if (!empty($seen['url'])) { ?><?= Field::readonly('Reported address', $seen['url']) ?><?php } ?>
                <?php if (!empty($seen['error'])) { ?><?= Field::readonly('Playback error', $seen['error']) ?><?php } ?>
            </div>
        </details>
        <?php } ?>
    </main>
    <?php if ($dev !== null) { ?>
        <footer>
            <?= $open($dev, 'cmsIcon-eye', 'Open the player on the DEV server') ?>
            <?= $open($dev . '&debug=1', 'cmsIcon-bug', 'Open the player on the DEV server with the debug tool') ?>
        </footer>
    <?php } ?>
</section>
<details class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>"<?= $this->advancedGroup !== '' ? ' open' : '' ?>>
    <summary><h2>Advanced</h2></summary>
    <main>
        <details class="cmsBox" data-advanced_group="player-settings"<?= $this->advancedGroup === 'player-settings' ? ' open' : '' ?>>
            <summary><h2>Player settings</h2></summary>
            <div class="cmsBoxBody fieldGrid is-stack">
                <?= Field::text('Player name', 'name', $player->name) ?>
                <?php if ($controls) { ?>
                    <div class="field"><span>Reported device name</span><div><?= $e($seen['label'] ?? '—') ?></div></div>
                    <div class="cmsBoxActions is-start">
                        <button type="button" class="button" data-cms-action data-on_click="maintenanceOrder" data-operation="label"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-paper-plane" aria-hidden="true"></i><span>Send saved name to player</span></button>
                    </div>
                <?php } ?>
                <?= Field::select('Server', 'server', $player->relationId('server'), $servers) ?>
                <?= Field::textarea('Notes', 'notes', $player->notes, '') ?>
            </div>
            <div class="cmsBoxActions is-start">
                <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="remove" data-focus-id="remove-player-<?= (int) $player->id ?>"
                    data-confirm="Remove this player?"><i class="cmsIcon cmsIcon-trash" aria-hidden="true"></i><span>Remove player</span></button>
            </div>
        </details>
        <details class="cmsBox" data-advanced_group="player-display"<?= $this->advancedGroup === 'player-display' ? ' open' : '' ?>>
            <summary><h2>Display and interaction</h2></summary>
            <div class="cmsBoxBody fieldGrid is-stack">
                <?php if ($server?->contentOnly) { ?>
                    <?php if (!isset($seen['display']) && !isset($seen['rotation'])
                        && !isset($seen['page_scrolling']) && !isset($seen['playback_area'])) { ?>
                        <p class="tagsHint">Waiting for the player to report its display and scrolling settings.</p>
                    <?php } else { ?>
                        <div class="cmsBoxSplit">
                            <div class="field"><span>Display signal</span><div><?= $e($seen['display'] ?? 'Not reported') ?></div></div>
                            <?php if (isset($seen['playback_area']['width'], $seen['playback_area']['height'])) { ?>
                                <div class="field"><span>Playback size</span><div><?= (int) $seen['playback_area']['width'] ?> × <?= (int) $seen['playback_area']['height'] ?> px</div></div>
                            <?php } ?>
                            <div class="field"><span>System rotation</span><div><?= $e($seen['rotation'] ?? 'Unavailable') ?></div></div>
                            <div class="field"><span>Page scrolling</span><div><?= isset($seen['page_scrolling']) ? ($seen['page_scrolling'] ? 'On' : 'Off') : 'Not reported' ?></div></div>
                        </div>
                    <?php } ?>
                    <?php if ($grant !== null && $displayModes !== []) { ?>
                        <form class="fieldGrid is-stack" method="put" action="maintenanceDisplay" data-signal>
                            <div class="cmsBoxSplit">
                                <label class="field"><span>Output mode</span>
                                    <select name="mode" required>
                                        <option value="auto">Automatic</option>
                                        <?php foreach ($displayModes as $mode) { ?>
                                            <option value="<?= $e($mode['key']) ?>"<?= ($seen['preferred_display_mode'] ?? null) === $mode['key'] ? ' selected' : '' ?>><?= (int) $mode['width'] ?> × <?= (int) $mode['height'] ?> · <?= $e(rtrim(rtrim(number_format($mode['millihertz'] / 1000, 3, '.', ''), '0'), '.')) ?> Hz</option>
                                        <?php } ?>
                                        <option value="custom">Custom…</option>
                                    </select>
                                </label>
                                <?php if (isset($seen['display_rotation'])) { ?>
                                    <label class="field"><span>System rotation</span>
                                        <select name="rotation">
                                            <option value="">Keep current rotation</option>
                                            <?php foreach ([0, 90, 180, 270] as $i => $degrees) { ?>
                                                <option value="<?= $i ?>"><?= $degrees ?>°</option>
                                            <?php } ?>
                                        </select>
                                    </label>
                                <?php } ?>
                            </div>
                            <div class="signal-fields">
                                <div class="cmsBoxSplit">
                                    <label class="field"><span>Width (px)</span><input name="width" type="number" min="1" max="16384"></label>
                                    <label class="field"><span>Height (px)</span><input name="height" type="number" min="1" max="16384"></label>
                                    <label class="field"><span>Refresh rate (Hz)</span><input name="hz" type="number" step="0.001" min="1" max="1000"></label>
                                </div>
                                <p class="tagsHint">Enter a signal reported by this Player. Android cannot create additional HDMI modes.</p>
                            </div>
                            <div class="cmsBoxActions is-start">
                                <button class="button submit" type="submit"<?= $busy ? ' disabled' : '' ?>>Apply to Player</button>
                            </div>
                        </form>
                    <?php } elseif ($playerConfig !== null) { ?>
                        <p class="tagsHint">Open CMS maintenance to change this Player’s supported output modes here.</p>
                    <?php } ?>
                    <?php if ($controls && isset($seen['page_scrolling'])) { ?>
                        <div class="cmsBoxActions is-start">
                            <button type="button" class="button" data-cms-action data-on_click="maintenanceOrder" data-operation="<?= $seen['page_scrolling'] ? 'scrollOff' : 'scrollOn' ?>"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span><?= $seen['page_scrolling'] ? 'Disable' : 'Enable' ?> page scrolling</span></button>
                        </div>
                    <?php } elseif ($playerConfig !== null) { ?>
                        <div class="cmsBoxActions is-start">
                            <a class="button" href="<?= $e($playerConfig . '#device-settings') ?>" target="_blank" rel="noopener"><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span>Change page scrolling</span></a>
                        </div>
                    <?php } ?>
                    <?= Field::select('Page navigation', 'reach', $player->reach ?? Player::REACH_LINKS, Player::REACHES, '', 'Publish the page to update which linked pages are available.') ?>
                <?php } else { ?>
                    <div class="cmsBoxSplit">
                        <?= Field::text('Width (px)', 'width', $player->width, '', '', 'number') ?>
                        <?= Field::text('Height (px)', 'height', $player->height, '', '', 'number') ?>
                        <?= Field::select('Orientation', 'orientation', $player->orientation, Player::ORIENTATIONS) ?>
                        <?= Field::select('Input', 'input', $player->input, Player::INPUTS) ?>
                        <?= Field::select('Page navigation', 'reach', $player->reach ?? Player::REACH_LINKS, Player::REACHES, '', 'Publish the page to update which linked pages are available.') ?>
                    </div>
                <?php } ?>
            </div>
        </details>
        <details class="cmsBox">
            <summary><h2>Manual kiosk setup</h2></summary>
            <div class="cmsBoxBody fieldGrid is-stack">
                <p class="tagsHint">Use this for older players or a kiosk browser. A player added through discovery gets its page from the CMS automatically.</p>
                <?php if ($origin !== null || $dev !== null) { ?>
                    <?= Field::readonly('Kiosk URL', $origin === null ? $dev : $origin . '/player/?key=' . rawurlencode((string) $player->key)) ?>
                <?php } else { ?>
                    <p class="tagsHint">The kiosk URL appears once this server reports its address.</p>
                <?php } ?>
                <?= Field::readonly('Key', $player->key) ?>
            </div>
        </details>
    </main>
</details>
