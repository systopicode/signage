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
$capture = $remotePlayer && ($maintenance['action'] ?? '') === 'screenshot';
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
                <p class="tagsHint">For output changes, renaming, reload or resume, open extended maintenance in SERVER Config → CMS maintenance.</p>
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
                <p>In <strong>SERVER Config → CMS maintenance</strong>, enable remote control once with the SERVER password.</p>
                <details<?= $this->maintenanceKey !== null ? ' open' : '' ?>><summary>Older SERVER or temporary maintenance only</summary>
                <p>Copy the key for <strong><?= $e($server->name) ?></strong> into <strong>SERVER Config → CMS maintenance</strong>.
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
                        <a class="button" href="<?= $e($remoteOrigin.'/config/#cms-maintenance') ?>" target="_blank" rel="noopener noreferrer"><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span>Open SERVER Config</span></a>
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
                        Requests expire after 40 seconds. End access in SERVER Config.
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
                    <?php
                    $pending = $maintenance['state'] === 'pending';
                    $hasImage = isset($maintenance['image']);
                    $message = match ($maintenance['state']) {
                        'pending' => $capture ? 'Waiting for the PLAYER to send the screenshot.' : 'Waiting for approval or a response from the PLAYER.',
                        'applied' => $hasImage ? 'Screenshot captured.' : 'The PLAYER applied the change.',
                        'expired' => $capture ? 'Screenshot request expired. Take a new screenshot.' : 'The PLAYER did not confirm the action in time.',
                        default => $capture ? 'Capture failed. Check PLAYER Config and try again.' : 'The PLAYER could not apply the change. Check PLAYER Config.',
                    };
                    ?>
                    <p role="status" class="tagsHint" data-maintenance-status><?= $e($message) ?>
                        <?php if ($pending) { ?><a href="<?= $e($approvals) ?>" target="_blank" rel="noopener noreferrer">Open approvals</a><?php } ?>
                    </p>
                    <?php if ($capture) { ?>
                        <?php if ($hasImage || $pending) { ?>
                            <div class="cmsBoxActions is-start" data-show-screenshot>
                                <button type="button" class="button" data-feedback="none"><i class="cmsIcon cmsIcon-eye" aria-hidden="true"></i><?= $pending ? 'View progress' : 'View screenshot' ?></button>
                            </div>
                        <?php } ?>
                        <dialog hidden class="cms signageScreenshot" data-size="<?= $hasImage ? '2' : 'compact' ?>" data-feedback="none"
                            data-screenshot="<?= $e($maintenance['id']) ?>"<?= ($this->screenshotOrder ?? null) === $maintenance['id'] ? ' data-capture-start' : '' ?>
                            aria-label="Screenshot · <?= $e($remotePlayer->name) ?>">
                            <section class="widget">
                                <header>
                                    <h1>Screenshot</h1>
                                    <ul class="barmenu"><li><button type="button" aria-label="Close" autofocus><i class="cmsIcon cmsIcon-xmark" aria-hidden="true"></i></button></li></ul>
                                </header>
                                <main class="fieldGrid is-stack">
                                    <p class="cmsHint"><i class="cmsIcon cmsIcon-monitor-play" aria-hidden="true"></i> <?= $e($remotePlayer->name) ?> · fluxo-<?= $e($enabled['player']) ?></p>
                                    <?php if ($hasImage) { ?>
                                        <img src="data:image/jpeg;base64,<?= $e($maintenance['image']) ?>" alt="Current PLAYER output">
                                        <p class="tagsHint">Temporary preview. Download the image to keep a copy on this device.</p>
                                    <?php } else { ?>
                                        <p role="status"><?php if ($pending) { ?><span class="spinner" aria-hidden="true"></span><?php } ?><?= $e($message) ?></p>
                                        <?php if ($pending) { ?>
                                            <p class="tagsHint">This can take up to 40 seconds. <a href="<?= $e($approvals) ?>" target="_blank" rel="noopener noreferrer">Open approvals</a></p>
                                        <?php } ?>
                                    <?php } ?>
                                </main>
                                <?php if ($hasImage) { ?>
                                    <footer>
                                        <a class="button submit" download="fluxo-<?= $e($enabled['player']) ?>-<?= gmdate('Ymd-His', $maintenance['keep'] - Maintenance::RESULT_SECONDS) ?>Z.jpg" hidden><i class="cmsIcon cmsIcon-download" aria-hidden="true"></i>Download JPG</a>
                                    </footer>
                                <?php } ?>
                            </section>
                        </dialog>
                    <?php } ?>
                <?php } ?>
            </div>
        <?php } ?>
        <p class="tagsHint">
            <?php if ($remotePlayer && $playerConfig !== null) { ?>
                On site or via the tunnel, use <a href="<?= $e($playerConfig) ?>" target="_blank" rel="noopener noreferrer">PLAYER Config</a> for all settings or
                <a href="<?= $e($screenshot) ?>" target="_blank" rel="noopener noreferrer">open Screenshot locally</a>.
            <?php } elseif ($remotePlayer) { ?>
                The local PLAYER link appears when the SERVER reports a verified route for the active version.
            <?php } else { ?>
                Use SERVER Config on the local network or through the maintenance tunnel for network and security settings.
            <?php } ?>
        </p>
    </main>
</section>
