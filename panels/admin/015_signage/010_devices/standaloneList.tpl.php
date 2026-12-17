<?php
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
?>
<section class="widget">
    <header>
        <h2>Standalone PLAYERS</h2>
        <?php if (Signage::mayOperateDevices()) { ?>
        <button type="button" class="button submit" data-cms-action data-on_click="addStandalone" data-hub_id="<?= (int)($this->hub?->id ?? 0) ?>">
            <i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i><span>Add standalone PLAYER</span>
        </button>
        <?php } ?>
    </header>
    <main class="fieldGrid is-stack">
        <p class="tagsHint">Play published content directly from the CMS over HTTPS. No local SERVER required.</p>
        <?php foreach ($direct as $target) foreach ($this->devices->playersOf($target) as $screen) { ?>
            <a class="ajax" href="<?= $e($this->link('player', (int)$screen->id)) ?>"><?= Signage::playerDot($screen) ?> <?= $e($screen->name) ?></a>
        <?php } ?>
    </main>
</section>
