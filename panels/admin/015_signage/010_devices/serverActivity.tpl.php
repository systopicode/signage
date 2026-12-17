<?php
use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Queries\Activity\Activity;
?>
<details class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="activity"<?= $this->advancedGroup === 'activity' ? ' open' : '' ?>>
    <summary><h2>Activity</h2></summary>
    <main class="fieldGrid is-stack">
        <div>
            <h3>Commands</h3>
            <?php if ($mayOperate && !$server->contentOnly && DevServer::emulated($server)) { ?>
                <?php // played on this machine by server/dev/dev-server-daemon.py: start here, restart and stop are commands to it ?>
                <?php if ($statusClass === 'is-online') { ?>
                    <?= $commandButton('restart', 'Restart', 'Restart the DEV SERVER on this machine (agent and web SERVER of the PLAYERS)? It starts anew with the current code; its PLAYERS reconnect.') ?>
                    <?= $commandButton('stop', 'Stop', 'Stop the DEV SERVER on this machine (agent and web SERVER of the PLAYERS)?') ?>
                <?php } else { ?>
                    <button type="button" data-cms-action class="button" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-on_click="startDev"
                        title="Start the DEV SERVER on this machine, without a console (output: <?= $e(DevServer::logFile($server)) ?>)"><i class="cmsIcon cmsIcon-play" aria-hidden="true"></i><span>Start</span></button>
                <?php } ?>
            <?php } elseif ($mayOperate && !$server->contentOnly) { ?>
                <?= $commandButton('restart', 'Restart services', 'Restart the web SERVER and Centrifugo on this SERVER? Its PLAYERS reconnect.') ?>
                <?= $commandButton('reboot', 'Reboot', 'Reboot this SERVER? Its PLAYERS lose the connection for a minute or two.') ?>
            <?php } ?>
            <?php if ($mayOperate && $players !== [] && !$server->contentOnly) { ?>
                <?= $commandButton('identify', 'Identify all', 'Show name and key on every screen of this SERVER for 15 seconds?') ?>
                <?= $commandButton('reload', 'Reload all', 'Reload every PLAYER of this SERVER?') ?>
            <?php } ?>
            <?= ActivityView::commands(Activity::commandsOf($this->scope, (int) $server->id), $link) ?>
        </div>
        <?php $this->withView('events'); ?>
        <?php if ($server->contentOnly && \Systopic\System\Auth\Session::isSuperuser()) $this->withView('denials'); ?>
    </main>
</details>
