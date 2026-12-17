<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

$detail = \http::get('detail') === '1' || $this->kind !== '';
?>
<div class="pylonSheetLayout signage" data-device="<?= $this->kind ?>-<?= (int)($this->state->id ?? 0) ?>" data-pylon-view="<?= $detail ? 'detail' : 'tree' ?>">
    <?php $this->withView('sheetTree'); ?>
    <section class="cms pylonSheetDetail">
        <a class="button ajax pylonSheetBack" data-cms-inner-back data-focus-id="back-to-devices" href="<?= htmlspecialchars($this->href . '?all=1', ENT_QUOTES) ?>"><i class="cmsIcon cmsIcon-arrow-left" aria-hidden="true"></i>Back to devices</a>
        <?php $this->withView('deviceMessages'); ?>
        <?php
        $view = match (true) {
            $this->hub !== null => 'hub',
            $this->server !== null => 'server',
            $this->player !== null => 'player',
            default => 'overview',
        };
        $this->withView($view);
        ?>
    </section>
</div>
