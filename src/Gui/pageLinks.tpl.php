<?php
use Systopic\Signage\Gui\Activity;
use Systopic\Signage\Gui\Publication;
use Systopic\Signage\Gui\ServerState;
?>
<div class="publishingSummary pageScreens">
    <strong><i class="cmsIcon cmsIcon-desktop" aria-hidden="true"></i> Signage</strong>
    <p><?= Publication::NOTICE ?></p>
    <?php foreach ($groups as $serverId => $players) {
        $server = $players[0]->server;
        $state = new ServerState($server);
        $active = (int) ($server->reported['active'] ?? 0);
        $published = $server->activeVersion ? Publication::players($server, $server->activeVersion) : [];
        ?>
        <section>
            <strong><?= $e($server->name) ?></strong>
            <small>Last reported version · <?= $e($state->plays()) ?></small>
            <?php if ($state->wanted() !== '—') { ?><small>Pending · <?= $e($state->wanted()) ?></small><?php } ?>
            <?php foreach ($players as $player) { ?>
                <p>
                    <?= Activity::device($player, static fn($kind, $id) => $admin ? \http::$root . "admin/signage/devices/?player=$id" : '') ?>
                    <small><?= $e(self::status($player, $active, isset($published[$player->key]['node']) ? (int) $published[$player->key]['node'] : null)) ?></small>
                    <?php if ($player->lastSeen) { ?><small>Last contact · <?= $e(Activity::when($player->lastSeen)) ?></small><?php } ?>
                </p>
            <?php } ?>
            <?php if ($admin && $editable) { ?>
                <button type="button" class="sideAction" data-cms-action data-on_click="userConfirm" data-action="sidebar/publishSignage"
                    data-server_id="<?= (int) $serverId ?>" data-node_id="<?= $node ?>"
                    data-confirm="<?= $e('Publish all assigned pages for all players on ' . $server->name . '?') ?>">
                    <i class="cmsIcon cmsIcon-paper-plane"></i>Publish all on this server
                </button>
            <?php } ?>
        </section>
    <?php } ?>
</div>
