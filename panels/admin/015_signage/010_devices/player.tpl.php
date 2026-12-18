<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\Maintenance;
use Systopic\Signage\Hub\ScreenshotRoutes;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;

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
<?php $this->withView('playerHeader', function () use ($e, $player, $playerConfig, $status) {
    include __DIR__ . '/playerHeader.tpl.php';
}); ?>
<?php $this->withView('playerPublish', function () use ($player, $server) {
    include __DIR__ . '/playerPublish.tpl.php';
}); ?>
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
<?php $this->withView('playerStatus', function () use ($e, $playbackClass, $playbackLabel, $player, $seen, $server, $status, $statusClass) {
    include __DIR__ . '/playerStatus.tpl.php';
}); ?>
        <?php if ($mayOperate || !empty($seen['url'])) { ?>
            <div class="cmsBoxSplit">
                <?php if ($mayOperate) {
                    $searchUrl = $this->href . 'searchAssignmentPages';
                    $this->withView('assignment', function () use ($e, $node, $pages, $player, $searchUrl) {
                        include __DIR__ . '/assignment.tpl.php';
                    });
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
<?php if ($server?->standalone) {
    $this->withView('standaloneConnection', function () use ($e, $player, $server, $mayOperate) {
        include __DIR__.'/standaloneConnection.tpl.php';
    });
    return;
}
if ($server?->contentOnly && $actor !== null) {
    $this->withView('maintenance', function () use ($busy, $controls, $e, $grant, $maintenance, $player, $routine) {
        $remotePlayer = $player;
        include __DIR__ . '/maintenance.tpl.php';
    });
} ?>
<?php $seen = ($maintenance['values'] ?? []) + $seen;
$this->withView('playerSettings', function () use ($actor, $busy, $controls, $e, $grant, $player, $seen, $server, $servers, $approvalLink) {
    $remotePlayer = $player;
    $approvals = $approvalLink;
    include __DIR__ . '/playerSettings.tpl.php';
}); ?>
<?php $displayResult = in_array($maintenance['action'] ?? '', ['pointerOn','pointerOff','scrollOn','scrollOff','display'], true) ? $maintenance : null;
$this->withView('playerDisplay', function () use ($displayResult, $busy, $controls, $e, $grant, $player, $seen, $server) {
    include __DIR__ . '/playerDisplay.tpl.php';
}); ?>
<?php $this->withView('playerKiosk', function () use ($dev, $origin, $player) {
    include __DIR__ . '/playerKiosk.tpl.php';
}); ?>
