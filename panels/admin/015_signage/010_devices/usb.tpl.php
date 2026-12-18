<?php
use Systopic\Signage\Hub\Maintenance;


$usbDevice = $remotePlayer ?: $server;
$usbReport = $remotePlayer ? $seen : ($serverResult['values'] ?? []) + $server->reported;
$usbRows = Maintenance::usbInputs($usbReport['usbInputs'] ?? null, $remotePlayer ? 'PLAYER' : 'SERVER');
// A reachable hub is infrastructure. Only expose it when it blocks discovery.
if ($usbRows !== null) {
    $usbRows = array_filter($usbRows, static fn(array $row): bool => $row['operation'] !== 'Block PLAYER USB hub');
}
$usbResult = !$remotePlayer && in_array($serverResult['action'] ?? '', ['Allow USB input','Block USB input'],true) ? $serverResult : null;
$usbAccess = $approvals && ($remotePlayer ? !$busy : $control && !(($serverResult['action'] ?? '') === Maintenance::REVOKE && $serverResult['state'] === 'applied') && ($serverResult['state'] ?? null) !== 'pending');
if ($usbRows !== null) { ?>
    <div class="fieldGrid is-stack" data-kind="<?= $remotePlayer ? 'player' : 'server' ?>" data-object_id="<?= (int)$usbDevice->id ?>">
        <h3>USB input devices</h3>
        <?php foreach ($usbRows as $row) {
            $hub = str_ends_with($row['operation'], ' USB hub');
            $blocked = str_starts_with($row['operation'], 'Allow ');
            // Display hint only. The command always targets the reported instance.
            $modelName = $hub ? 'USB device detection blocked' : match ($row['model']) {
                '046d:c077' => 'Logitech USB Optical Mouse',
                default => 'USB input device',
            }; ?>
            <section class="cmsBox signageUsb">
                <header>
                    <div>
                        <strong><?= $e($modelName) ?></strong>
                        <p class="cmsBoxLead">USB path <?= $e($row['port']) ?> · USB ID <?= $e($row['model']) ?></p>
                        <p class="cmsBoxLead"><span class="signageReading<?= $blocked ? ' is-warning' : '' ?>">
                            <i class="cmsIcon cmsIcon-<?= $blocked ? 'lock' : 'lock-open' ?>" aria-hidden="true"></i>
                            <?= $blocked ? 'Blocked' : 'Allowed until unplugged' ?>
                        </span></p>
                        <?php if ($hub) { ?>
                            <p class="cmsBoxLead">Enable USB detection on this PLAYER. Each attached device still needs separate approval.</p>
                        <?php } ?>
                    </div>
                    <button class="button<?= $blocked ? ' submit' : '' ?>" type="button" data-cms-action data-on_click="usbInput" data-operation="<?= $e($row['operation']) ?>"
                            data-instance="<?= $e($row['instance']) ?>"<?= $usbAccess ? '' : ' disabled' ?>>
                        <i class="cmsIcon cmsIcon-key" aria-hidden="true"></i>
                        <span><?= $hub ? 'Enable USB detection' : $e($row['operation']) ?></span>
                    </button>
                </header>
            </section>
        <?php } ?>
        <div class="field">
            <?php if ($usbRows) { ?>
                <small>Verify the USB path and device ID before confirming with your passkey. Unplugging ends access.</small>
            <?php } else { ?>
                <small>No USB input devices available to manage. Connect a mouse or keyboard directly to the <?= $remotePlayer ? 'PLAYER' : 'SERVER' ?>.</small>
            <?php } ?>
        </div>
    </div>
<?php } elseif (!$remotePlayer || ($seen['softwarePackage'] ?? null) === 'DEB') { ?>
    <div class="field"><span>USB input devices</span>
        <div>Unavailable</div>
        <small>Check USBGuard and the USB input service on this <?= $remotePlayer ? 'PLAYER' : 'SERVER' ?>.</small>
    </div>
<?php } ?>
<?php if ($usbResult) { ?>
    <?php if ($usbResult['state'] === 'pending') { ?>
        <cms-maintenance-window hidden data-pending="<?= (int) $usbResult['expires'] ?>" data-server="<?= (int)$server->id ?>"></cms-maintenance-window>
    <?php } ?>
    <p class="cmsHint" role="status"><?= match($usbResult['state']) {
        'applied' => 'The SERVER applied the USB change.',
        'pending' => 'Waiting for passkey approval or SERVER confirmation.',
        default => 'USB change not confirmed. Check the port and try again.',
    } ?></p>
<?php } ?>
