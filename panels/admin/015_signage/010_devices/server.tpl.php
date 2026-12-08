<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\Endpoint as HubEndpoint;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$server = $this->server;
$players = $this->devices->playersOf($server);
[, $status] = Signage::status($server->lastSeen);
$hubs = array_map(static fn($hub): string => (string) $hub->name, $this->hubsById());
$packages = ['' => '— none —'] + array_map(static fn($package): string => (string) $package->name, $this->packagesById());
$state = new ServerState($server);
// a `local` hub is the CMS itself; other hubs give their own address
$hubUrl = $server->hub?->type === 'local' || trim((string) $server->hub?->endpoint) === '' ? HubEndpoint::url() : (string) $server->hub->endpoint;
?>
<header class="signageHead">
    <h1><i class="cmsIcon cmsIcon-server"></i><?= $e($server->name) ?></h1>
    <span class="signageState"><?= Signage::dot($server->lastSeen) ?><?= $e($status) ?></span>
    <button type="button" data-cms-action class="button icononly" data-kind="server" data-object_id="<?= (int) $server->id ?>"
        <?= $players !== [] ? 'disabled title="Remove its players first"' : 'data-on_click="userConfirm" data-action="remove" data-confirm="Remove this server?" title="Remove server"' ?> aria-label="Remove server"><i class="cmsIcon cmsIcon-trash"></i></button>
</header>
<section class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header><h2>Server</h2></header>
    <main class="fieldGrid">
        <?= Field::text('Name', 'name', $server->name) ?>
        <?= Field::select('Hub', 'hub', $server->relationId('hub'), $hubs) ?>
        <?= Field::select('Package', 'package', $server->relationId('package') ?? '', $packages, '', 'What the server plays.') ?>
        <?= Field::text('VPN address', 'vpnAddress', $server->vpnAddress) ?>
        <?= Field::readonly('Key', $server->key, '', 'Its identity at the hub.') ?>
        <?= Field::textarea('Notes', 'notes', $server->notes) ?>
    </main>
</section>
<section class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header>
        <h2>Versions</h2>
        <?php if (($n = $state->activatable()) !== null) { ?>
            <button type="button" data-cms-action class="button submit" data-on_click="userConfirm" data-action="activate" data-number="<?= $n ?>" data-confirm="Play v<?= $n ?> on this server now? Its players reload.">Activate v<?= $n ?></button>
        <?php } ?>
        <?php if (($n = $state->rollBackTo()) !== null) { ?>
            <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="rollBack" data-confirm="Go back to v<?= $n ?> on this server? Its players reload.">Roll back to v<?= $n ?></button>
        <?php } ?>
    </header>
    <main class="fieldGrid">
        <?= Field::readonly('Plays', $state->plays(), '', 'As reported by the server.') ?>
        <?= Field::readonly('Holds', $state->holds(), '', 'Complete and checked, ready to play.') ?>
        <?= Field::readonly('Wanted', $state->wanted(), '', 'Deliver a version under Packages.') ?>
        <?php if ($state->transfer() !== '') { ?><?= Field::readonly('Transfer', $state->transfer()) ?><?php } ?>
        <?php if ($state->error() !== '') { ?><?= Field::readonly('Error', $state->error(), 'is-wide') ?><?php } ?>
    </main>
</section>
<section class="widget">
    <header><h2>Setup</h2></header>
    <main>
        <p class="tagsHint">On the server (Debian, as root), from <code>vendor/systopic/signage/server/</code>:</p>
        <pre class="signageCode"><?= $e('bash install.sh --hub ' . $hubUrl . ' --key ' . $server->key) ?></pre>
        <p class="tagsHint">That writes <code>/etc/signage/agent.json</code>:</p>
        <pre class="signageCode"><?= $e((string) json_encode(['hub' => $hubUrl, 'key' => (string) $server->key], JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES)) ?></pre>
    </main>
</section>
<section class="widget is-list">
    <header>
        <h2><?= $players === [] ? 'No players yet' : 'Players' ?></h2>
        <button type="button" data-cms-action class="button submit" data-on_click="addPlayer" data-server_id="<?= (int) $server->id ?>"><i class="cmsIcon cmsIcon-plus"></i><span>Add player</span></button>
    </header>
    <?php if ($players !== []) { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th></th><th>Player</th><th>Display</th><th>Page</th><th>Input</th></tr></thead>
                <tbody>
                <?php foreach ($players as $player) { ?>
                    <tr>
                        <td class="signageDotCell"><?= Signage::dot($player->lastSeen) ?></td>
                        <td data-table-subject><a class="ajax" href="<?= $e($this->link('player', (int) $player->id)) ?>"><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-desktop' ?>"></i> <?= $e($player->name) ?></a></td>
                        <td><?= (int) $player->width ?> × <?= (int) $player->height ?></td>
                        <td><?= $e($player->relationId('node') !== null ? $this->pages->label($player->relationId('node')) : '—') ?></td>
                        <td><?= $e($player::INPUTS[(string) $player->input] ?? $player->input) ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
