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
if ($settings && isset($serverResult['values']['serverName'])) $settings['name'] = $serverResult['values']['serverName'];
$settingResult = $serverResult && !$revoke && !in_array($serverResult['action'],['Allow USB input','Block USB input'],true) ? $serverResult : null;
$settingFields = static function (string $operation, array $values = []) use ($control, $e) {
    foreach (['operation'=>$operation, 'binding'=>$control['id']] + $values as $key=>$value) { ?>
        <input type="hidden" name="<?= $e($key) ?>" value="<?= $e($value) ?>">
    <?php }
};
$settingButton = static function (string $label, string $icon = 'check', bool $primary = true) use ($pending, $e) { ?>
    <button class="button<?= $primary ? ' submit' : '' ?>" type="submit"<?= $pending ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-<?= $e($icon) ?>" aria-hidden="true"></i><span><?= $e($label) ?></span></button>
<?php };
$this->withView('serverAccess', function () use ($approvals, $control, $disabled, $e, $online, $pending, $remoteOrigin, $revoke, $server, $settingButton, $settingFields, $settingResult, $settings, $window) {
    include __DIR__.'/serverAccess.tpl.php';
});
