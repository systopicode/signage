<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */
use Systopic\Signage\Gui\Activity;
use Systopic\Signage\Hub\Maintenance;
use Systopic\System\Auth\Approval;
use Systopic\System\Auth\ApprovalPolicy;

$enabled = $grant;
$capture = ($maintenance['action'] ?? '') === 'screenshot';
$approvals = Approval::reviewUrl();
?>
<section class="widget signageRemote">
    <header>
        <h2>PLAYER controls</h2>
        <button type="button" class="button" data-on_click="checkStatus" data-feedback="none"><i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Check access</span></button>
    </header>
    <main class="fieldGrid is-stack">
        <?php if ($enabled) { ?>
            <cms-maintenance-window hidden data-player="<?= (int)$remotePlayer->id ?>"
                <?php if (!$routine) { ?>data-seconds="<?= max(1,$enabled['until']-time()) ?>"<?php } ?>
                <?php if (($maintenance['state'] ?? '') === 'pending') { ?>data-pending="<?= max(1,$maintenance['expires']-time()) ?>"<?php } ?>
                <?= ($this->screenshotOrder ?? null) === 'rejected' ? 'data-capture-error' : '' ?>
                <?php if (isset($maintenance['image'])) { ?>data-image="<?= max(1,$maintenance['keep']-time()) ?>"<?php } ?>></cms-maintenance-window>
            <?php if (!$routine) { ?>
                <p class="cmsHint" role="status">Extended controls until <?= $e(Activity::when(new DateTimeImmutable('@'.$enabled['until']))) ?></p>
            <?php } ?>
        <?php } elseif (!$approvals) { ?>
            <p class="cmsHint">Set up approvals in Profile → Sign-in &amp; Security before using remote control.</p>
        <?php } else { ?>
            <p class="cmsHint" role="status"><i class="cmsIcon cmsIcon-lock" aria-hidden="true"></i>
                <?= $e(Maintenance::unavailable($remotePlayer) ?? 'Controls unavailable. Check the PLAYER connection and CMS maintenance on the SERVER.') ?>
            </p>
        <?php } ?>
        <div data-kind="player" data-object_id="<?= (int)$remotePlayer->id ?>">
            <?php if ($enabled) { ?>
                <p class="tagsHint">
                    <?php if (ApprovalPolicy::allowsBrowserProof()) { ?>
                        This browser can operate the screen directly. Extended controls require a passkey.
                    <?php } else { ?>
                        Confirm each action with your passkey.
                    <?php } ?>
                    Requests expire after 40 seconds.
                </p>
            <?php } ?>
            <div class="cmsBoxActions is-start">
                <?php
                $operations = ['screenshot'=>['camera','Take screenshot'], 'startDemo'=>['play','Start demo'], 'endDemo'=>['stop','End demo']];
                if ($controls) $operations += ['play'=>['play','Resume playback'], 'reload'=>['arrows-rotate','Reload']];
                foreach ($operations as $operation => [$icon,$label]) {
                    $locked = $routine && in_array($operation, ['play','reload'], true); ?>
                    <button type="button" class="button<?= $operation==='screenshot' ? ' submit' : '' ?>" data-cms-action data-on_click="maintenanceOrder" data-operation="<?= $operation ?>"<?= $busy || $locked ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-<?= $locked ? 'lock' : $icon ?>" aria-hidden="true"></i><span><?= $label ?></span></button>
                <?php } ?>
            </div>
            <?php if ($routine && $controls) { ?>
                <p class="tagsHint"><i class="cmsIcon cmsIcon-lock" aria-hidden="true"></i> Unlock Resume playback and Reload for 10 minutes in SERVER Config → CMS maintenance.</p>
            <?php } ?>
            <?php if ($maintenance !== null) { ?>
                <?php
                $pending = $maintenance['state'] === 'pending';
                $hasImage = isset($maintenance['image']);
                $message = match ($maintenance['state']) {
                    'pending' => $capture ? 'Waiting for the PLAYER to send the screenshot.' : 'Waiting for approval or a response from the PLAYER.',
                    'applied' => $hasImage ? 'Screenshot captured.' : 'The PLAYER applied the change.',
                    'expired' => $capture ? 'Screenshot request expired. Take a new screenshot.' : 'The PLAYER did not confirm the action in time.',
                    default => $capture ? 'Capture failed. Close settings on the PLAYER and check its project key.' : 'Command rejected. Close settings on the PLAYER and check its project key.',
                };
                ?>
                <p role="status" class="tagsHint" data-maintenance-status><?= $e($message) ?>
                    <?php if ($pending) { ?><a href="<?= $e($approvals) ?>" target="_blank" rel="noopener noreferrer">Open approvals</a><?php } ?>
                </p>
            <?php } ?>
            <?php if ($enabled) { ?>
                <template data-capture>
                    <dialog class="cms cmslightbox signageScreenshot" data-size="compact" data-feedback="none" data-screenshot=""
                        aria-label="Screenshot · <?= $e($remotePlayer->name) ?>">
                        <section class="widget">
                            <header>
                                <h1>Screenshot</h1>
                                <ul class="barmenu"><li><button type="button" aria-label="Close" autofocus><i class="cmsIcon cmsIcon-xmark" aria-hidden="true"></i></button></li></ul>
                            </header>
                            <main class="fieldGrid is-stack">
                                <p class="cmsHint"><i class="cmsIcon cmsIcon-monitor-play" aria-hidden="true"></i> <?= $e($remotePlayer->name) ?> · fluxo-<?= $e($enabled['player']) ?></p>
                                <p role="status"><span class="spinner" aria-hidden="true"></span>Requesting screenshot…</p>
                            </main>
                        </section>
                    </dialog>
                </template>
                <?php if ($capture) { ?>
                    <template data-response="<?= $e($maintenance['id']) ?>" data-state="<?= $e($maintenance['state']) ?>"
                        <?= ($this->screenshotOrder ?? null) === $maintenance['id'] ? 'data-capture-start' : '' ?>>
                        <?php if ($hasImage) { ?>
                            <img src="data:image/jpeg;base64,<?= $e($maintenance['image']) ?>" alt="Current PLAYER output">
                            <p class="tagsHint">Download the image before closing this preview.</p>
                            <footer>
                                <a class="button submit" download="fluxo-<?= $e($enabled['player']) ?>-<?= gmdate('Ymd-His', $maintenance['keep'] - Maintenance::RESULT_SECONDS) ?>Z.jpg" hidden><i class="cmsIcon cmsIcon-download" aria-hidden="true"></i>Download JPG</a>
                            </footer>
                        <?php } else { ?>
                            <p role="status"><?php if ($pending) { ?><span class="spinner" aria-hidden="true"></span><?php } ?><?= $e($message) ?></p>
                            <?php if ($pending) { ?>
                                <p class="tagsHint">This can take up to 40 seconds. <a href="<?= $e($approvals) ?>" target="_blank" rel="noopener noreferrer">Open approvals</a></p>
                            <?php } ?>
                        <?php } ?>
                    </template>
                <?php } ?>
            <?php } ?>
        </div>
    </main>
</section>
