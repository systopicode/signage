<?php
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
?>
<header class="signageHead">
    <h1><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-monitor-play' ?>"></i><span title="<?= $e($player->name) ?>"><?= $e($player->name) ?></span></h1>
    <span class="signageState"><?= Signage::playerDot($player) ?><?= $e($status) ?></span>
    <?php if ($playerConfig !== null) { ?>
        <a class="button" href="<?= $e($playerConfig) ?>" target="_blank" rel="noopener"><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span>Open PLAYER Config</span></a>
    <?php } ?>
</header>
