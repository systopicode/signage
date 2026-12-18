<?php
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\DeviceMetrics;
?>
<details class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>" data-advanced_group="player-settings">
    <summary><h2>PLAYER settings</h2></summary>
    <main class="cmsBoxSplit">
        <section class="widget">
            <header><h3>CMS settings</h3></header>
            <main class="fieldGrid is-stack">
                <?= Field::text('Display name in CMS', 'name', $player->name) ?>
                <?= Field::select('SERVER', 'server', $player->relationId('server'), $servers) ?>
            </main>
        </section>
        <?php if ($server?->contentOnly) { ?>
            <section class="widget">
                <header><h3>Device settings</h3></header>
                <main class="fieldGrid is-stack">
                    <?php $deviceId = DeviceMetrics::deviceId($server->reported, (string)$player->key); ?>
                    <?= Field::readonly('Device ID', $deviceId ? 'fluxo-'.$deviceId : 'Not reported') ?>
                    <?php if ($controls && $grant) { ?>
                        <form class="fieldGrid is-stack" method="put" action="maintenanceLabel">
                            <label class="field"><span>Device name</span>
                                <input name="deviceName" value="<?= $e($seen['label'] ?? '') ?>" required maxlength="80"<?= $busy ? ' disabled' : '' ?>>
                                <small>Confirm the new device name with your passkey.</small>
                            </label>
                            <div>
                                <button type="submit" class="button submit" data-operation="label"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-key" aria-hidden="true"></i><span>Save device name</span></button>
                            </div>
                        </form>
                    <?php } else { ?>
                        <?= Field::readonly('Device name', $seen['label'] ?? 'Not reported') ?>
                    <?php } ?>
                    <?php if ($actor !== null) $this->withView('usb', function () use ($e, $remotePlayer, $server, $approvals, $busy, $seen) {
                    include __DIR__.'/usb.tpl.php';
                }); ?>
                </main>
            </section>
        <?php } ?>
    </main>
    <footer>
        <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="remove" data-focus-id="remove-player-<?= (int) $player->id ?>"
            data-confirm="Disconnect this PLAYER and remove its CMS assignment? Cached content may continue playing. Reconnecting a provisioned PLAYER requires its signed assignment."><i class="cmsIcon cmsIcon-trash" aria-hidden="true"></i><span>Remove and disconnect</span></button>
    </footer>
</details>
