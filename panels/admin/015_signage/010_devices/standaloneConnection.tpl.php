<?php
use Systopic\Signage\Hub\Standalone;
use Systopic\Signage\Gui\Field;
$linked = Standalone::connected($server);
?>
<section class="widget" data-kind="player" data-object_id="<?= (int)$player->id ?>">
    <header><h2>Standalone PLAYER</h2></header>
    <main class="fieldGrid is-stack">
        <?= Field::text('Display name in CMS', 'name', $player->name) ?>
        <p>Set the private link as the website URL in PLAYER Config. Keep the PLAYER connected to the internet for startup and updates.</p>
        <?php if (!Standalone::available()) { ?>
            <p role="alert">Configure HTTPS and a separate content host for this CMS before creating a link.</p>
        <?php } elseif ($mayOperate && $this->standaloneLink) { ?>
            <?= Field::readonly('Private playback link · Copy now. Shown only once.', $this->standaloneLink) ?>
            <button type="button" class="button signageCopy" data-copy="<?= $e($this->standaloneLink) ?>"><i class="cmsIcon cmsIcon-copy"></i>Copy link</button>
        <?php } elseif ($mayOperate) { ?>
            <div class="cmsBoxActions is-start">
                <button type="button" class="button submit" data-cms-action data-on_click="linkStandalone"><i class="cmsIcon cmsIcon-link"></i><?= $linked ? 'Replace playback link' : 'Create playback link' ?></button>
            </div>
            <?php if ($linked) { ?><small>Replacing the link stops access through the previous link.</small><?php } ?>
        <?php } ?>
    </main>
    <?php if ($mayOperate) { ?>
    <footer>
        <?php if ($linked) { ?><button type="button" class="button" data-cms-action data-on_click="revokeStandalone"><i class="cmsIcon cmsIcon-lock"></i>Revoke link</button><?php } ?>
        <button type="button" class="button" data-cms-action data-on_click="userConfirm" data-action="remove" data-confirm="Revoke playback access and remove this standalone PLAYER?"><i class="cmsIcon cmsIcon-trash"></i>Remove and disconnect</button>
    </footer>
    <?php } ?>
</section>
