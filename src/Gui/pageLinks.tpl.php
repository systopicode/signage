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
            <strong><i class="cmsIcon cmsIcon-server" aria-hidden="true"></i> <?= $e($server->name) ?></strong>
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
                <p class="pageScreenNotice"><?= Publication::NOTICE ?></p>
                <button type="button" class="sideAction" data-cms-action data-on_click="userConfirm" data-action="sidebar/publishSignage"
                    data-server_id="<?= (int) $serverId ?>" data-node_id="<?= $node ?>"
                    data-confirm="<?= $e('Publish all assigned pages for all players on ' . $server->name . '?') ?>">
                    <i class="cmsIcon cmsIcon-paper-plane"></i>Publish all on this server
                </button>
            <?php } ?>
        </section>
    <?php } ?>
</div>
