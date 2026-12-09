<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Packages\Panel $this */

$detail = \http::get('detail') === '1' || $this->package !== null;
?>
<div class="pylonSheetLayout signage" data-pylon-view="<?= $detail ? 'detail' : 'tree' ?>">
    <?php
    $pylonInSheet = true;
    include __DIR__ . '/pylon.tpl.php';
    ?>
    <section class="cms pylonSheetDetail">
        <a class="button ajax pylonSheetBack" data-cms-inner-back href="<?= htmlspecialchars($this->href . '?all=1', ENT_QUOTES) ?>"><i class="cmsIcon cmsIcon-arrow-left" aria-hidden="true"></i>Back to packages</a>
        <?= \message::flush() ?>
        <?php $this->withView($this->package !== null ? 'package' : 'overview'); ?>
    </section>
</div>
