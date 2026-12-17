<?php
/**
 * Hubs, their servers and their players open in the detail view.
 *
 * @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this
 */

use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$pylonInSheet ??= false;
$treePosition = $pylonInSheet ? 'sheet' : 'pylon';
$kind = $this->kind;
$id = (int) ($this->state->id ?? 0);
$row = function (string $rowKind, int $rowId, string $icon, string $label, string $dot, array $children = [], bool $open = false) use ($e, $kind, $id, $pylonInSheet, $treePosition): string {
    $active = $rowKind === $kind && $rowId === $id ? " class='active'" : '';
    $href = $this->link($rowKind, $rowId) . ($pylonInSheet ? '&detail=1' : '');
    $fold = "<span class='fold leaf' aria-hidden='true'></span>";
    $below = '';
    if ($children !== []) {
        $arrow = $open ? 'cmsIcon-chevron-down' : 'cmsIcon-chevron-right';
        $expanded = $open ? 'true' : 'false';
        $childLabel = $rowKind === 'hub' ? 'SERVERS on ' : 'PLAYERS on ';
        $fold = "<button type='button' class='fold' data-cms-action data-on_click='fold' data-kind='$rowKind' data-object_id='$rowId'"
            . " data-focus-id='$treePosition-$rowKind-fold-$rowId' aria-label='{$e($childLabel . $label)}' aria-expanded='$expanded'>"
            . "<i class='cmsIcon $arrow' aria-hidden='true'></i></button>";
        $below = $open ? '<ul>' . implode('', $children) . '</ul>' : '';
    }
    return "<li$active><div class='treeRow'>$fold"
        . "<a class='label ajax' href='{$e($href)}' data-focus-id='$treePosition-$rowKind-$rowId' title='{$e($label)}'><i class='type cmsIcon $icon' aria-hidden='true'></i><span class='name'>{$e($label)}</span>$dot</a>"
        . "</div>$below</li>";
};
$devices = $this->devices;
$hubs = '';
foreach ($devices->hubs as $hub) {
    $servers = [];
    foreach ($devices->serversOf($hub) as $server) {
        $players = [];
        foreach ($devices->playersOf($server) as $player) {
            $players[] = $row('player', (int) $player->id, $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-monitor-play', (string) $player->name, Signage::playerDot($player));
        }
        if ($server->standalone) {
            array_push($servers, ...$players);
            continue;
        }
        $servers[] = $row('server', (int) $server->id, 'cmsIcon-sitemap', (string) $server->name, Signage::serverDot($server), $players,
            in_array((int) $server->id, $this->state->openServers, true));
    }
    $hubs .= $row('hub', (int) $hub->id, 'cmsIcon-crosshairs', (string) $hub->name, Signage::dot($hub->lastSeen), $servers,
        !in_array((int) $hub->id, $this->state->closedHubs, true));
}
$treeWidth = (int) ($this->state->treeWidth ?? Panel::DEFAULT_TREE_WIDTH);
?>
<div class="pylon cms <?= $pylonInSheet ? 'pylonSheetTree' : 'pylonSecondary' ?> pylonTree signageTree"<?= $pylonInSheet ? '' : " style=\"--pylonWidth: {$treeWidth}px;\"" ?>>
    <header></header>
    <div class="pylonTitle pylonTreeToolbar">
        <?php if ($pylonInSheet) { ?>
            <button type="button" class="button submit" data-cms-action data-on_click="addHub" data-focus-id="sheet-add-hub"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i> Add hub</button>
        <?php } else { ?>
            <h2><a class="ajax" href="<?= $e($this->link()) ?>" data-focus-id="pylon-devices">Devices</a></h2>
        <?php } ?>
        <ul class="treeNavi">
            <?php if ($devices->servers() !== []) { ?>
                <li><a class="ajax put" href="<?= $e($this->href . 'openAllFolds') ?>" data-focus-id="<?= $treePosition ?>-expand-all" title="Expand all" aria-label="Expand all"><i class="cmsIcon cmsIcon-folder-open" aria-hidden="true"></i></a></li>
                <li><a class="ajax put" href="<?= $e($this->href . 'closeAllFolds') ?>" data-focus-id="<?= $treePosition ?>-collapse-all" title="Collapse all" aria-label="Collapse all"><i class="cmsIcon cmsIcon-folder-minus" aria-hidden="true"></i></a></li>
            <?php } ?>
            <?php if (!$pylonInSheet) { ?>
                <li><button type="button" data-cms-action data-on_click="addHub" data-focus-id="pylon-add-hub" title="Add hub" aria-label="Add hub"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i></button></li>
            <?php } ?>
        </ul>
    </div>
    <nav>
        <?php if ($hubs === '') { ?>
            <p class="tagsHint signageEmpty">Add a hub to group its SERVERS and PLAYERS.</p>
        <?php } else { ?>
            <ul class="controlmapNav"><?= $hubs ?></ul>
        <?php } ?>
    </nav>
    <?php if (!$pylonInSheet) { ?>
        <div class="pylonResizeHandle" data-drag_type="none" data-on_draginit="draginitPylonwidth" data-width-action="<?= $e($this->href . 'updatePylonWidth') ?>" title="Drag to resize the device list"></div>
    <?php } ?>
</div>
