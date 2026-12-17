<?php
use Systopic\Signage\Gui\Activity;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\Maintenance;
use Systopic\Signage\Hub\ScreenshotRoutes;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\System\Auth\Approval;

$approvals = Approval::reviewUrl();
$remoteOrigin = ScreenshotRoutes::applianceOrigin($server);
$control = Maintenance::serverControl($server);
$window = $online ? Maintenance::grant($server->reported['maintenanceGrant'] ?? null) : null;
$serverResult = $approvals && $control ? Maintenance::view($server, (int) Signage::userId()) : null;
$revoke = ($serverResult['action'] ?? '') === Maintenance::REVOKE ? $serverResult : null;
$pending = ($serverResult['state'] ?? '') === 'pending';
$disabled = ($revoke['state'] ?? '') === 'applied';
$settings = !$disabled && $approvals ? ($control['settings'] ?? null) : null;
$settingResult = $serverResult && !$revoke && !in_array($serverResult['action'],['Allow USB input','Block USB input'],true) ? $serverResult : null;
$settingFields = static function (string $operation, array $values = []) use ($control, $e) {
    foreach (['operation'=>$operation, 'binding'=>$control['id']] + $values as $key=>$value) { ?>
        <input type="hidden" name="<?= $e($key) ?>" value="<?= $e($value) ?>">
    <?php }
};
$settingButton = static function (string $label, string $icon = 'check', bool $primary = true) use ($pending, $e) { ?>
    <button class="button<?= $primary ? ' submit' : '' ?>" type="submit"<?= $pending ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-<?= $e($icon) ?>" aria-hidden="true"></i><span><?= $e($label) ?></span></button>
<?php };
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
            <div class="field"><span>Extended maintenance</span><div>
                <?php if ($window && !$disabled) { ?>
                    fluxo-<?= $e($window['player']) ?> · Until <?= $e(Activity::when(new DateTimeImmutable('@'.$window['until']))) ?>
                <?php } else { ?>
                    <?= $online ? 'Off' : 'Unknown' ?>
                <?php } ?>
            </div></div>
        </div>
        <?php if ($settingResult) { ?>
            <?php if ($pending) { ?>
                <cms-maintenance-window hidden data-pending="<?= max(1,$settingResult['expires']-time()) ?>" data-server="<?= (int)$server->id ?>"></cms-maintenance-window>
            <?php } ?>
            <p class="cmsHint" role="status"><?= $e($settingResult['action']) ?> · <?= match ($settingResult['state']) {
                'pending'=>'Waiting for passkey approval or SERVER confirmation.',
                'applied'=>'Confirmed by the SERVER.',
                default=>'Change not confirmed. Check the settings and refresh the status.',
            } ?></p>
        <?php } ?>
        <?php if ($revoke && $pending) { ?>
            <cms-maintenance-window hidden data-pending="<?= max(1, $revoke['expires']-time()) ?>" data-server="<?= (int)$server->id ?>"></cms-maintenance-window>
            <p class="cmsHint" role="status"><span class="spinner" aria-hidden="true"></span>Waiting for passkey approval and confirmation from the SERVER.</p>
        <?php } elseif ($revoke && !$disabled) { ?>
            <p class="cmsHint" role="alert">The SERVER did not confirm the change. Refresh the status before trying again.</p>
        <?php } ?>
        <?php if ($online) { ?>
            <p class="tagsHint"><?= $control && !$disabled
                ? 'Disabling remote control also ends extended maintenance. The SERVER stays connected and playback continues.'
                : 'Enable remote control in SERVER Config with the SERVER password.' ?>
                Extended maintenance is for one PLAYER for 10 minutes. SERVER settings and USB input use passkey approval without this extra step.</p>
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
