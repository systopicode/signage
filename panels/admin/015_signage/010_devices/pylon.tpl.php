<?php
/**
 * The device tree: hubs ▸ servers ▸ players, always open. Each row opens the
 * device in main; the dot is its state from the last message.
 *
 * @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this
 */

use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$pylonInSheet ??= false;
$kind = $this->kind;
$id = (int) ($this->state->id ?? 0);
$row = function (string $rowKind, int $rowId, string $icon, string $label, string $dot, string $below = '') use ($e, $kind, $id, $pylonInSheet): string {
    $active = $rowKind === $kind && $rowId === $id ? " class='active'" : '';
    $href = $this->link($rowKind, $rowId) . ($pylonInSheet ? '&detail=1' : '');
    return "<li$active><div class='treeRow'><span class='fold leaf'></span>"
        . "<a class='label ajax' href='{$e($href)}'><i class='type cmsIcon $icon'></i><span class='name'>{$e($label)}</span>$dot</a>"
        . "</div>$below</li>";
};
$html = '';
foreach ($this->devices->hubs as $hub) {
    $servers = '';
    foreach ($this->devices->serversOf($hub) as $server) {
        $players = '';
        foreach ($this->devices->playersOf($server) as $player) {
            $players .= $row('player', (int) $player->id, $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-desktop', (string) $player->name, Signage::dot($player->lastSeen));
        }
        $servers .= $row('server', (int) $server->id, 'cmsIcon-server', (string) $server->name, Signage::dot($server->lastSeen), $players !== '' ? "<ul>$players</ul>" : '');
    }
    $html .= $row('hub', (int) $hub->id, 'cmsIcon-globe', (string) $hub->name, Signage::dot($hub->lastSeen), $servers !== '' ? "<ul>$servers</ul>" : '');
}
$pylonWidth = (int) ($this->state->pylonWidth ?? 0);
?>
<div class="pylon cms <?= $pylonInSheet ? 'pylonSheetTree' : 'pylonSecondary' ?> signageTree"<?= $pylonWidth > 0 ? " style=\"--pylonWidth: {$pylonWidth}px;\"" : '' ?>>
    <header></header>
    <div class="pylonTitle pylonTreeToolbar">
        <h2><a class="ajax" href="<?= $e($this->link()) ?>">Devices</a></h2>
        <ul class="treeNavi">
            <li><button type="button" data-cms-action data-on_click="addHub" title="Add hub" aria-label="Add hub"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i></button></li>
        </ul>
    </div>
    <nav>
        <?php if ($html === '') { ?>
            <p class="tagsHint signageEmpty">No hubs yet. Add one with +.</p>
        <?php } else { ?>
            <ul class="tree signageDevices"><?= $html ?></ul>
        <?php } ?>
    </nav>
</div>
