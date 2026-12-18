<?php
use Systopic\Signage\Gui\Activity;
use Systopic\Signage\Gui\Field;
?>
<section class="widget signageRemote" data-kind="server" data-object_id="<?= (int)$server->id ?>">
    <header>
        <h2>CMS maintenance</h2>
        <button type="button" class="button" data-on_click="checkStatus" data-feedback="none"><i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Refresh status</span></button>
    </header>
    <main class="fieldGrid is-stack">
        <div class="cmsBoxSplit">
            <?= Field::connection(!$online ? 'is-offline' : ($control && !$disabled ? 'is-online' : ''),
                !$online ? 'SERVER offline' : ($control && !$disabled ? 'Remote control enabled' : 'Remote control off')) ?>
            <?php if ($window && !$disabled) { ?>
            <div class="field"><span>Extended maintenance</span><div>
                fluxo-<?= $e($window['player']) ?> · Until <?= $e(Activity::when(new DateTimeImmutable('@'.$window['until']))) ?>
            </div></div>
            <?php } ?>
        </div>
        <?php if ($settingResult) { ?>
            <?php if ($pending) { ?>
                <cms-maintenance-window hidden data-pending="<?= (int) $settingResult['expires'] ?>" data-server="<?= (int)$server->id ?>"></cms-maintenance-window>
            <?php } ?>
            <p class="cmsHint" role="status"><?= $e($settingResult['action']) ?> · <?= match ($settingResult['state']) {
                'pending'=>'Waiting for passkey approval or SERVER confirmation.',
                'applied'=>'Confirmed by the SERVER.',
                default=>'Change not confirmed. Check the settings and refresh the status.',
            } ?></p>
        <?php } ?>
        <?php if ($revoke && $pending) { ?>
            <cms-maintenance-window hidden data-pending="<?= (int) $revoke['expires'] ?>" data-server="<?= (int)$server->id ?>"></cms-maintenance-window>
            <p class="cmsHint" role="status"><i class="cmsIcon cmsIcon-spinner cmsIcon-spin" aria-hidden="true"></i> Waiting for passkey approval and confirmation from the SERVER.</p>
        <?php } elseif ($revoke && !$disabled) { ?>
            <p class="cmsHint" role="alert">The SERVER did not confirm the change. Refresh the status before trying again.</p>
        <?php } ?>
        <?php if ($online) { ?>
            <p class="tagsHint"><?= $control && !$disabled
                ? 'Disabling remote control leaves the SERVER connected and playback continues.'
                : 'Enable remote control in SERVER Config with the SERVER password.' ?>
                Confirm device names, SERVER settings and USB access with your passkey in the CMS.</p>
        <?php } ?>
    </main>
    <?php if ($remoteOrigin !== null || ($approvals && !empty($control['canRevoke']) && !$disabled)) { ?>
        <footer>
            <?php if ($settings && $window) { ?>
                <form method="put" action="configureServer" data-signal>
                    <?php $settingFields('End extended maintenance',['player'=>$window['player'],'window'=>$window['id']]); ?>
                    <?php $settingButton('End extended maintenance','lock',false); ?>
                </form>
            <?php } ?>
            <?php if ($remoteOrigin !== null) { ?>
                <a class="button" href="<?= $e($remoteOrigin.'/config/#cms-maintenance') ?>" target="_blank" rel="noopener noreferrer"><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span>Open SERVER Config</span></a>
            <?php } ?>
            <?php if ($approvals && !empty($control['canRevoke']) && !$disabled) { ?>
                <button class="button" type="button" data-cms-action data-on_click="revokeMaintenance" data-binding="<?= $e($control['id']) ?>"<?= $pending ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-lock" aria-hidden="true"></i><span>Disable remote control</span></button>
            <?php } ?>
        </footer>
    <?php } ?>
</section>
