<?php
use Systopic\Signage\Gui\Activity;
use Systopic\Signage\Gui\Publication;
use Systopic\Signage\Gui\ServerState;
?>
<div class="publishingSummary pageScreens">
    <div class="pageScreenHeader">
        <strong>Last reported playback</strong>
        <button type="button" class="button transparent small" data-on_click="sidebar/showSignage" title="Refresh status" aria-label="Refresh status"><i class="cmsIcon cmsIcon-arrows-rotate"></i></button>
    </div>
    <?php foreach ($groups as $serverId => $players) {
        $server = $players[0]->server;
        $state = new ServerState($server);
        ?>
        <section>
            <strong><i class="cmsIcon cmsIcon-<?= $server->standalone ? 'monitor-play' : 'sitemap' ?>" aria-hidden="true"></i> <?= $server->standalone ? 'Standalone PLAYER' : $e($server->name) ?></strong>
            <?php if ($state->plays() !== '—') { ?><small>Active version · <?= $e($state->plays()) ?></small><?php } ?>
            <?php if ($state->wanted() !== '—') { ?><small>Pending · <?= $e($state->wanted()) ?></small><?php } ?>
            <?php foreach ($players as $player) { ?>
                <p class="pageScreenPlayer">
                    <?= Activity::device($player, static fn($kind, $id) => $admin ? \http::$root . "admin/signage/devices/?player=$id" : '') ?>
                    <small><?= $e($reports[(int) $player->id]) ?></small>
                    <?php if ($player->lastSeen) { ?><small>Last contact · <?= $e(Activity::when($player->lastSeen)) ?></small><?php } ?>
                </p>
            <?php } ?>
            <?php if ($admin && $editable) { ?>
                <p class="pageScreenNotice"><?= $server->standalone ? 'Only this PLAYER is updated.' : Publication::NOTICE ?></p>
                <button type="button" class="sideAction" data-cms-action <?= Publication::buttonAction($server, 'sidebar/publishSignage') ?>
                    data-server_id="<?= (int) $serverId ?>" data-node_id="<?= $node ?>">
                    <i class="cmsIcon cmsIcon-paper-plane"></i><?= $server->standalone ? 'Publish to PLAYER' : 'Publish all on this SERVER' ?>
                </button>
            <?php } ?>
        </section>
    <?php } ?>
</div>
