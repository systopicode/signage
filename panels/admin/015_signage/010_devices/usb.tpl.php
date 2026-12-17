<?php
use Systopic\Signage\Hub\Maintenance;


$usbDevice = $remotePlayer ?: $server;
$usbRows = Maintenance::usbInputs($usbDevice->reported['usbInputs'] ?? null, $remotePlayer ? 'PLAYER' : 'SERVER');
$usbResult = !$remotePlayer && in_array($serverResult['action'] ?? '', ['Allow USB input','Block USB input'],true) ? $serverResult : null;
$usbAccess = $approvals && ($remotePlayer ? !$busy : $control && ($serverResult['state'] ?? null) !== 'pending');
if ($usbRows !== null) { ?>
    <div class="fieldGrid is-stack" data-kind="<?= $remotePlayer ? 'player' : 'server' ?>" data-object_id="<?= (int)$usbDevice->id ?>">
        <strong>USB input devices</strong>
        <small class="tagsHint"><?= $usbRows ? 'Verify the port and model before confirming with a passkey. Access ends when the device is unplugged.' : 'No USB input devices awaiting a decision.' ?></small>
        <?php foreach ($usbRows as $row) { ?>
            <div class="cmsBoxActions is-start">
                <span>Port <?= $e($row['port']) ?> · <?= $e($row['model']) ?></span>
                <button class="button" type="button" data-cms-action data-on_click="usbInput" data-operation="<?= $e($row['operation']) ?>"
                        data-instance="<?= $e($row['instance']) ?>"<?= $usbAccess ? '' : ' disabled' ?>>
                    <i class="cmsIcon cmsIcon-<?= $row['operation']==='Allow USB input' ? 'lock-open' : 'lock' ?>" aria-hidden="true"></i>
                    <span><?= $e($row['operation']) ?></span>
                </button>
            </div>
        <?php } ?>
    </div>
<?php } elseif (!$remotePlayer || ($seen['softwarePackage'] ?? null) === 'DEB') { ?>
    <div class="field"><span>USB input devices</span>
        <div>Unavailable</div>
        <small>Check USBGuard and the USB input service on this <?= $remotePlayer ? 'PLAYER' : 'SERVER' ?>.</small>
    </div>
<?php } ?>
<?php if ($usbResult) { ?>
    <?php if ($usbResult['state'] === 'pending') { ?>
        <cms-maintenance-window hidden data-pending="<?= max(1,$usbResult['expires']-time()) ?>" data-server="<?= (int)$server->id ?>"></cms-maintenance-window>
    <?php } ?>
    <p class="cmsHint" role="status"><?= match($usbResult['state']) {
        'applied' => 'The SERVER applied the USB change.',
        'pending' => 'Waiting for passkey approval or SERVER confirmation.',
        default => 'USB change not confirmed. Check the port and try again.',
    } ?></p>
<?php } ?>
