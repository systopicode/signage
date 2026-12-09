<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\Endpoint as HubEndpoint;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Queries\Activity\Activity;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$server = $this->server;
$players = $this->devices->playersOf($server);
[, $status] = Signage::status($server->lastSeen);
$hubs = array_map(static fn($hub): string => (string) $hub->name, $this->hubsById());
$packages = ['' => '— none —'] + array_map(static fn($package): string => (string) $package->name, $this->packagesById());
$state = new ServerState($server);
$link = $this->link(...);
// keys that said hello to the server but are no player here yet
$known = array_map(static fn($p): string => (string) $p->key, $this->devices->players());
$unknown = array_values(array_diff(array_filter((array) ($server->reported['unknown'] ?? []), static fn($k): bool => is_string($k) && preg_match('~^[A-Za-z0-9_-]{4,64}$~', $k) === 1), $known));
$commandButton = static fn(string $command, string $label, string $confirm, string $class = ''): string => sprintf(
    '<button type="button" data-cms-action class="button %s" data-kind="server" data-object_id="%d" data-on_click="userConfirm" data-action="command" data-command="%s" data-confirm="%s">%s</button>',
    $class, (int) $server->id, $command, htmlspecialchars($confirm, ENT_QUOTES), htmlspecialchars($label, ENT_QUOTES)
);
// a `local` hub is the CMS itself; other hubs give their own address
$hubUrl = $server->hub?->type === 'local' || trim((string) $server->hub?->endpoint) === '' ? HubEndpoint::url() : (string) $server->hub->endpoint;
?>
<header class="signageHead">
    <h1><i class="cmsIcon cmsIcon-server"></i><?= $e($server->name) ?></h1>
    <span class="signageState"><?= Signage::dot($server->lastSeen) ?><?= $e($status) ?></span>
    <?= $commandButton('restart', 'Restart services', 'Restart the web server and Centrifugo on this server? Its players reconnect.') ?>
    <?= $commandButton('reboot', 'Reboot', 'Reboot this server? Its players lose the connection for a minute or two.') ?>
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
        <?php if (DevServer::applies($server)) { ?>
            <h3>On this machine (DEV)</h3>
            <p class="tagsHint">Without a device: the agent and a Centrifugo of its own run here, the web server of the CMS serves the active version. In the project folder (Python 3, Centrifugo binary), Ctrl+C stops it:</p>
            <pre class="signageCode"><?= $e('cd ' . DevServer::projectFolder() . "\n" . DevServer::command($server)) ?></pre>
            <?php if ($players !== []) { ?>
                <p class="tagsHint">Players: a browser on this machine, best one not signed in to the CMS.</p>
                <pre class="signageCode"><?= $e(implode("\n", array_map(static fn($p): string => DevServer::playerUrl($server, $p), $players))) ?></pre>
            <?php } ?>
        <?php } ?>
    </main>
</section>
<section class="widget is-list">
    <header>
        <h2><?= $players === [] ? 'No players yet' : 'Players' ?></h2>
        <?php if ($players !== []) { ?>
            <?= $commandButton('identify', 'Identify all', 'Show name and key on every screen of this server for 15 seconds?') ?>
            <?= $commandButton('reload', 'Reload all', 'Reload every player of this server?') ?>
        <?php } ?>
        <button type="button" data-cms-action class="button submit" data-on_click="addPlayer" data-server_id="<?= (int) $server->id ?>"><i class="cmsIcon cmsIcon-plus"></i><span>Add player</span></button>
    </header>
    <?php if ($players !== []) { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th></th><th>Player</th><th>Page</th><th>Shows</th><th>Display</th><th>Input</th></tr></thead>
                <tbody>
                <?php foreach ($players as $player) {
                    $seen = $player->reported;
                    ?>
                    <tr>
                        <td class="signageDotCell"><?= Signage::dot($player->lastSeen) ?></td>
                        <td data-table-subject><a class="ajax" href="<?= $e($this->link('player', (int) $player->id)) ?>"><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-desktop' ?>"></i> <?= $e($player->name) ?></a></td>
                        <td><?= $e($player->relationId('node') !== null ? $this->pages->label($player->relationId('node')) : '—') ?></td>
                        <td><?= $e($seen['url'] ?? '—') ?><?= ($seen['screen'] ?? '') === 'off' ? ' <small>screen off</small>' : '' ?><?= !empty($seen['error']) ? ' <small class="signageError" title="' . $e($seen['error']) . '">error</small>' : '' ?></td>
                        <td><?= (int) $player->width ?> × <?= (int) $player->height ?></td>
                        <td><?= $e($player::INPUTS[(string) $player->input] ?? $player->input) ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
<?php if ($unknown !== []) { ?>
    <section class="widget is-list">
        <header><h2>New players</h2></header>
        <main><p class="tagsHint">These kiosk browsers reach the server with a key that is no player yet. Add one, give it a page, then build and deliver a new version.</p></main>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>Key</th><th></th></tr></thead>
                <tbody>
                <?php foreach ($unknown as $key) { ?>
                    <tr>
                        <td data-table-subject><code><?= $e($key) ?></code></td>
                        <td class="signageActions"><button type="button" data-cms-action class="button" data-on_click="addUnknownPlayer" data-server_id="<?= (int) $server->id ?>" data-key="<?= $e($key) ?>"><i class="cmsIcon cmsIcon-plus"></i><span>Add as player</span></button></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    </section>
<?php } ?>
<section class="widget is-list">
    <header><h2>Commands</h2></header>
    <?= ActivityView::commands(Activity::commandsOf($this->scope, (int) $server->id), $link) ?>
</section>
<section class="widget is-list">
    <header><h2>Events</h2></header>
    <?= ActivityView::events(Activity::eventsOf($this->scope, (int) $server->id), $link, false) ?>
</section>
