<?php
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\DeviceMetrics;
?>
<details class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="server-settings">
    <summary><h2>SERVER settings</h2></summary>
    <main class="cmsBoxSplit">
        <section class="widget">
            <header><h3>CMS settings</h3></header>
            <main class="fieldGrid is-stack">
                <?php if (!$canPair) { ?>
                    <?= Field::text('Display name in CMS', 'name', $server->name) ?>
                <?php } ?>
                <?= Field::select('Hub', 'hub', $server->relationId('hub'), $hubs) ?>
            </main>
        </section>
        <section class="widget">
            <header><h3>Device settings</h3></header>
            <main class="fieldGrid is-stack">
                <?php $deviceId = DeviceMetrics::deviceId($report); ?>
                <div class="cmsBoxSplit">
                    <?= Field::readonly('Device ID', $deviceId ? 'fluxo-'.$deviceId : 'Not reported') ?>
                    <?= Field::readonly('VPN address', DeviceMetrics::vpnAddress($report)) ?>
                </div>
                <?php if ($settings) { ?>
                    <form class="fieldGrid is-stack" method="put" action="configureServer" data-signal>
                        <?php $settingFields('Save SERVER name'); ?>
                        <label class="field"><span>Device name</span>
                            <input name="name" maxlength="80" value="<?= $e($settings['name']) ?>">
                            <?php if ($deviceId) { ?><small>Renaming keeps the address fluxo-<?= $e($deviceId) ?>.local.</small><?php } ?>
                        </label>
                        <div><?php $settingButton('Save device name'); ?></div>
                    </form>
                <?php } elseif ($server->contentOnly) { ?>
                    <?= Field::readonly('Device name', $report['remoteControl']['settings']['name'] ?? 'Not reported') ?>
                    <?php if ($mayOperate && !$canPair) { ?>
                        <small class="tagsHint"><?= !$online ? 'Connect the SERVER to change device settings.'
                            : (!$control || $disabled ? 'Enable remote control in SERVER Config to manage device settings.'
                            : (!$approvals ? 'Set up approvals in Sign-in &amp; Security to change device settings.'
                            : 'This SERVER has not reported its device settings yet.')) ?></small>
                    <?php } ?>
                <?php } ?>
                <?php if ($mayOperate && $server->contentOnly && !$canPair) $this->withView('usb', function () use ($e, $remotePlayer, $server, $approvals, $control, $serverResult) {
                    include __DIR__.'/usb.tpl.php';
                }); ?>
            </main>
        </section>
    </main>
    <footer>
        <button type="button" data-cms-action class="button" data-focus-id="remove-server-<?= (int) $server->id ?>"
            <?= $players !== [] ? 'disabled title="Remove its PLAYERS first"' : 'data-on_click="userConfirm" data-action="remove" data-confirm="Disconnect this SERVER from the CMS and remove its entry? Local content will remain on the SERVER."' ?>><i class="cmsIcon cmsIcon-trash" aria-hidden="true"></i><span>Remove and disconnect</span></button>
    </footer>
</details>
