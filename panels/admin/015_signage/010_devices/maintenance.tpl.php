<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */
use Systopic\Signage\Gui\Activity;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\Maintenance;
use Systopic\Signage\Hub\ScreenshotRoutes;
use Systopic\System\Auth\Approval;
use Systopic\System\Auth\ApprovalPolicy;

$remoteOrigin = ScreenshotRoutes::applianceOrigin($server);
$window = Maintenance::grant($server->reported['maintenanceGrant'] ?? null);
$enabled = $remotePlayer ? $grant : null;
$approvals = Approval::reviewUrl();
if (!$remotePlayer && $approvals && ($window || isset($server->reported['remoteControl']))) {
    foreach ($players as $candidate) {
        if ($enabled = Maintenance::target($candidate)) {
            $activePlayer = $candidate;
            break;
        }
    }
}
?>
<section class="widget signageRemote">
    <header>
        <h2><?= $remotePlayer ? 'Remote control' : 'CMS maintenance' ?></h2>
        <button type="button" class="button" aria-label="Check access" data-on_click="checkStatus" data-feedback="none"><i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Check access</span></button>
    </header>
    <main class="fieldGrid is-stack">
        <?php if ($enabled) { ?>
            <cms-maintenance-window hidden <?php if (!isset($enabled['routine'])) { ?>data-seconds="<?= max(1,$enabled['until']-time()) ?>"<?php } ?>
                <?php if ($remotePlayer && ($maintenance['state'] ?? '') === 'pending') { ?>data-pending="<?= max(1,$maintenance['expires']-time()) ?>" data-player="<?= (int)$remotePlayer->id ?>"<?php } ?>
                <?php if ($remotePlayer && isset($maintenance['image'])) { ?>data-image="<?= max(1,$maintenance['keep']-time()) ?>"<?php } ?>></cms-maintenance-window>
            <p class="cmsHint" role="status">
                <i class="cmsIcon cmsIcon-lock-open" aria-hidden="true"></i>
                <strong>fluxo-<?= $e($enabled['player']) ?> · <?= isset($enabled['routine']) ? 'Remote control on' : 'Extended access until '.$e(Activity::when(new DateTimeImmutable('@'.$enabled['until']))) ?></strong>
            </p>
            <?php if (isset($enabled['routine'])) { ?>
                <p class="tagsHint">For output changes, renaming, reload or resume, open extended maintenance in Server Config → CMS maintenance.</p>
            <?php } ?>
            <?php if (!$remotePlayer) { ?>
                <div class="cmsBoxActions is-start">
                    <a class="button submit ajax" href="<?= $e($this->link('player', (int)$activePlayer->id)) ?>"><i class="cmsIcon cmsIcon-monitor-play" aria-hidden="true"></i><span>Control <?= $e($activePlayer->name) ?></span></a>
                </div>
            <?php } ?>
        <?php } elseif (!$approvals) { ?>
            <p class="cmsHint">Set up approvals in Profile → Sign-in &amp; Security before using remote control.</p>
        <?php } else { ?>
            <p class="cmsHint" role="status"><i class="cmsIcon cmsIcon-lock" aria-hidden="true"></i>
                <strong><?= $window ? 'Maintenance reported for fluxo-'.$e($window['player']).'. Check the PLAYER and maintenance key.' : 'Remote control locked' ?></strong>
            </p>
            <div data-kind="server" data-object_id="<?= (int)$server->id ?>">
                <p>In <strong>Server Config → CMS maintenance</strong>, enable remote control once with the SERVER password.</p>
                <details<?= $this->maintenanceKey !== null ? ' open' : '' ?>><summary>Older SERVER or temporary maintenance only</summary>
                <p>Copy the key for <strong><?= $e($server->name) ?></strong> into <strong>Server Config → CMS maintenance</strong>.
                    Select <?= $remotePlayer ? '<strong>'.$e(($seen['label'] ?? '') ?: $remotePlayer->name).'</strong>' : 'one PLAYER' ?> and confirm with the SERVER password. Access lasts 10 minutes.</p>
                <?php if ($this->maintenanceKey !== null) { ?>
                    <?= Field::readonly('CMS maintenance key', $this->maintenanceKey) ?>
                <?php } ?>
                <div class="cmsBoxActions is-start">
                    <?php if ($this->maintenanceKey === null) { ?>
                        <button type="button" class="button submit" data-cms-action data-on_click="maintenanceKey"><i class="cmsIcon cmsIcon-key" aria-hidden="true"></i><span>Show CMS maintenance key</span></button>
                    <?php } else { ?>
                        <button type="button" class="button submit" data-copy="<?= $e($this->maintenanceKey) ?>"><i class="cmsIcon cmsIcon-copy" aria-hidden="true"></i><span>Copy maintenance key</span></button>
                    <?php } ?>
                </div></details>
                <div class="cmsBoxActions is-start">
                    <?php if ($remoteOrigin !== null) { ?>
                        <a class="button" href="<?= $e($remoteOrigin.'/config/#cms-maintenance') ?>" target="_blank" rel="noopener noreferrer"><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span>Open Server Config</span></a>
                    <?php } ?>
                </div>
            </div>
        <?php } ?>
        <?php if ($remotePlayer) { ?>
            <div data-kind="player" data-object_id="<?= (int)$remotePlayer->id ?>">
                <?php if ($enabled) { ?>
                    <p class="tagsHint">
                        <?php if (ApprovalPolicy::allowsBrowserProof()) { ?>
                            A trusted browser can take screenshots, control the demo and change scrolling<?= isset($seen['display_rotation']) && $displayModes ? ' and rotate the screen without changing the output mode' : '' ?> directly.
                            Other actions require a passkey.
                        <?php } else { ?>
                            Confirm each action with your passkey.
                        <?php } ?>
                        Requests expire after 40 seconds. End access in Server Config.
                    </p>
                <?php } ?>
                <div class="cmsBoxActions is-start">
                    <?php
                    $operations = ['screenshot'=>['camera','Take screenshot'], 'startDemo'=>['play','Start demo'], 'endDemo'=>['stop','End demo']];
                    if ($controls && !$routine) $operations += ['play'=>['play','Resume playback'], 'reload'=>['arrows-rotate','Reload']];
                    foreach ($operations as $operation => [$icon,$label]) { ?>
                        <button type="button" class="button<?= $operation==='screenshot' ? ' submit' : '' ?>" data-cms-action data-on_click="maintenanceOrder" data-operation="<?= $operation ?>"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-<?= $icon ?>" aria-hidden="true"></i><span><?= $label ?></span></button>
                    <?php } ?>
                </div>
                <?php if ($maintenance !== null) { ?>
                    <p role="status" class="tagsHint"><?= $e(match ($maintenance['state']) {
                        'pending' => 'Waiting for approval or a response from the PLAYER.',
                        'applied' => isset($maintenance['image']) ? 'Screenshot captured.' : 'The PLAYER applied the change.',
                        'expired' => 'The PLAYER did not confirm the action in time.',
                        default => 'The PLAYER could not apply the change. Check Player Config.',
                    }) ?>
                    <?php if ($maintenance['state'] === 'pending') { ?><a href="<?= $e($approvals) ?>" target="_blank" rel="noopener noreferrer">Open approvals</a><?php } ?>
                    </p>
                    <?php if (isset($maintenance['image'])) { ?>
                        <img src="data:image/jpeg;base64,<?= $e($maintenance['image']) ?>" alt="Current PLAYER output">
                    <?php } ?>
                <?php } ?>
            </div>
        <?php } ?>
        <p class="tagsHint">
            <?php if ($remotePlayer && $playerConfig !== null) { ?>
                On site or via the tunnel, use <a href="<?= $e($playerConfig) ?>" target="_blank" rel="noopener noreferrer">Player Config</a> for all settings or
                <a href="<?= $e($screenshot) ?>" target="_blank" rel="noopener noreferrer">open Screenshot locally</a>.
            <?php } elseif ($remotePlayer) { ?>
                The local PLAYER link appears when the SERVER reports a verified route for the active version.
            <?php } else { ?>
                Use Server Config on the local network or through the maintenance tunnel for network and security settings.
            <?php } ?>
        </p>
    </main>
</section>
