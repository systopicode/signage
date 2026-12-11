<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Export\Cleanup;
use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\Endpoint as HubEndpoint;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Preview\Server as Preview;
use Systopic\Signage\Queries\Activity\Activity;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$server = $this->server;
$players = $this->devices->playersOf($server);
[$statusClass, $status] = Signage::serverStatus($server);
$hubs = array_map(static fn($hub): string => (string) $hub->name, $this->hubsById());
$versions = $this->versions->forServer($server);
$state = new ServerState($server, array_map(static fn($v): int => (int) $v->number, $versions));
$changes = $this->changes($server, $versions);
$manifests = $this->manifests($server, $versions);
// per version: kept, used by another (link), or removable with the versions whose folders it uses
$options = Cleanup::options($server, $versions);
$unused = Cleanup::unused($server, $versions);
$held = \Systopic\Signage\Tables\Servers\Operator::held($server);
$vList = static fn(array $numbers): string => implode(', ', array_map(static fn(int $n): string => "v$n", $numbers));
$latest = $versions[0] ?? null;
$latestManifest = $latest === null ? null : $manifests[(int) $latest->id];
// worth it when the latest still addresses files in older folders
$consolidatable = $latestManifest !== null && $latestManifest->isVersioned() && $latestManifest->own() < array_sum(array_column($latestManifest->files, 'size'));
$when = static fn(?DateTimeImmutable $d): string => $d === null ? '—' : \Systopic\System\Sys\LocalTime::format($d, \Systopic\System\Sys\LocalTime::DATETIME);
$link = $this->link(...);
$previewAvailable = Preview::available();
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
    <span class="signageState"><?= Signage::serverDot($server) ?><?= $e($status) ?></span>
    <?php if (DevServer::emulated($server)) { ?>
        <?php // played on this machine by server/dev/dev-server-daemon.py: start here, restart and stop are commands to it ?>
        <?php if ($statusClass === 'is-online') { ?>
            <?= $commandButton('restart', 'Restart', 'Restart the DEV server on this machine (agent and web server of the players)? It starts anew with the current code; its players reconnect.') ?>
            <?= $commandButton('stop', 'Stop', 'Stop the DEV server on this machine (agent and web server of the players)?') ?>
        <?php } else { ?>
            <button type="button" data-cms-action class="button" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-on_click="startDev"
                title="Start the DEV server on this machine, without a console (output: <?= $e(DevServer::logFile($server)) ?>)">Start</button>
        <?php } ?>
    <?php } elseif (!$server->contentOnly) { ?>
        <?= $commandButton('restart', 'Restart services', 'Restart the web server and Centrifugo on this server? Its players reconnect.') ?>
        <?= $commandButton('reboot', 'Reboot', 'Reboot this server? Its players lose the connection for a minute or two.') ?>
    <?php } ?>
    <button type="button" data-cms-action class="button icononly" data-kind="server" data-object_id="<?= (int) $server->id ?>"
        <?= $players !== [] ? 'disabled title="Remove its players first"' : 'data-on_click="userConfirm" data-action="remove" data-confirm="Remove this server?" title="Remove server"' ?> aria-label="Remove server"><i class="cmsIcon cmsIcon-trash"></i></button>
</header>
<section class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header><h2>Server</h2></header>
    <main class="fieldGrid">
        <?= Field::text('Name', 'name', $server->name) ?>
        <?= Field::select('Hub', 'hub', $server->relationId('hub'), $hubs) ?>
        <?= Field::select('Activate', 'autoActivate', $server->autoActivate ? '1' : '0', ['0' => 'On command', '1' => 'As soon as staged'], '', 'When a delivered version plays.') ?>
        <?= Field::text('VPN address', 'vpnAddress', $server->vpnAddress) ?>
        <?= Field::readonly('Key', $server->key, '', 'Its identity at the hub.') ?>
        <?= Field::readonly('Plays', $state->plays(), '', 'The version it plays, as last reported.') ?>
        <?php if ($server->contentOnly) { ?>
            <?= Field::readonly('Mode', 'Content delivery', '', 'Use the site maintenance tools for device actions.') ?>
        <?php } ?>
        <?= Field::readonly('Holds', $state->holds(), '', 'Fetched and checked, ready to play.') ?>
        <?= Field::readonly('Wanted', $state->wanted(), '', 'What it is still to do: fetch (Deliver) or play (Activate).') ?>
        <?php if ($state->transfer() !== '') { ?><?= Field::readonly('Transfer', $state->transfer()) ?><?php } ?>
        <?php if ($state->error() !== '') { ?><?= Field::readonly('Error', $state->error(), 'is-wide') ?><?php } ?>
        <?= Field::textarea('Notes', 'notes', $server->notes) ?>
    </main>
</section>
<section class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header>
        <h2>Versions</h2>
        <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="build"
            data-confirm="Build a new version of this server? It exports the pages of its players. The first build copies all media and can take minutes." title="Export the pages of its players, their files and the players as a new version"<?= $players === [] ? ' disabled' : '' ?>>Build</button>
        <?php if (($n = $state->activatable()) !== null) { ?>
            <button type="button" data-cms-action class="button submit" data-on_click="userConfirm" data-action="activate" data-number="<?= $n ?>" data-confirm="Play v<?= $n ?> on this server now? Its players reload.">Activate v<?= $n ?></button>
        <?php } ?>
        <?php if (($n = $state->rollBackTo()) !== null) { ?>
            <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="rollBack" data-confirm="Go back to v<?= $n ?> on this server? Its players reload.">Roll back to v<?= $n ?></button>
        <?php } ?>
        <?php if ($consolidatable) { ?>
            <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="consolidate"
                data-confirm="Make v<?= (int) $latest->number + 1 ?>: the content of v<?= (int) $latest->number ?>, every file in its own folder (copied, nothing rendered)? Deliver it; then the older versions can be removed." title="The latest again, every file in its own folder, so that the older versions can go">Consolidate</button>
        <?php } ?>
        <?php if ($unused !== []) { ?>
            <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="removeUnused"
                data-confirm="<?= $e('Remove ' . $vList($unused) . ' from the hub?' . (array_intersect($unused, $held) !== [] ? ' The server can no longer roll back to them.' : '')) ?>" title="Every version that is not the latest, not played, not to fetch or play, and that none of those uses">Remove unused</button>
        <?php } ?>
    </header>
    <?php if ($versions === []) { ?>
        <main><p class="tagsHint">Build exports the pages of its players, their files and the players as a version into var/signage/hub/servers/<?= $e($server->folder) ?>/.</p></main>
    <?php } else { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>Version</th><th>Created</th><th>By</th><th>Files</th><th>Size</th><th>Changes</th><th>To fetch</th><th>Open</th><th></th></tr></thead>
                <tbody>
                <?php foreach ($versions as $version) {
                    $n = (int) $version->number;
                    $change = $changes[(int) $version->id] ?? null;
                    $manifest = $manifests[(int) $version->id] ?? null; ?>
                    <tr>
                        <?php $based = $manifest?->basedOn() ?? []; ?>
                        <td data-table-subject><span title="<?= $e($based === [] ? 'Complete: holds all its files itself' : 'Incremental: based on ' . $vList($based) . ' (uses files from there)') ?>"><?= $based === [] ? '●' : '↓' ?></span> v<?= $n ?></td>
                        <td><?= $e($when($version->created)) ?></td>
                        <td><?= $e($version->createdBy?->name ?? '—') ?></td>
                        <td><?= (int) $version->files ?></td>
                        <td><?= $e(\str::formatbytes((int) ($version->size?->value ?? 0))) ?></td>
                        <td title="added ~changed −removed files, list in changes.txt"><?= $change === null ? '—' : $e("+{$change['added']} ~{$change['changed']} −{$change['removed']}") ?></td>
                        <td title="What the server fetches when it holds the version before"><?= $change === null ? '—' : $e(\str::formatbytes($change['bytes'])) ?></td>
                        <td class="signageOpen">
                            <?php if ($change !== null && $previewAvailable) {
                                $start = Preview::baseOf((int) $server->id, $n) . 'player/'; ?>
                                <a href="<?= $e($start) ?>" target="_blank" rel="noopener noreferrer" title="The start page of the version">Start</a>
                                <?php foreach ($this->playersIn($server, $version) as $key => $name) { ?>
                                    · <a href="<?= $e($start . '?key=' . rawurlencode($key)) ?>" target="_blank" rel="noopener noreferrer" title="As player <?= $e($name) ?>"><?= $e($name) ?></a>
                                <?php } ?>
                            <?php } elseif (!$previewAvailable) { ?>
                                <span class="tagsHint">Preview origin required</span>
                            <?php } else { echo '—'; } ?>
                        </td>
                        <td>
                            <?php $confirm = $server->autoActivate
                                ? "Deliver v$n to this server? It plays it as soon as it is checked."
                                : "Deliver v$n to this server? It fetches it; Activate plays it."; ?>
                            <?php if ($n === (int) ($server->reported['active'] ?? 0)) { ?>
                                <span class="tagsHint">Plays</span>
                            <?php } elseif (in_array($n, $held, true)) { ?>
                                <span class="tagsHint" title="Fetched and checked, ready to play">On the server</span>
                            <?php } elseif ($n === (int) ($server->deliverVersion?->number ?? 0)) { ?>
                                <span class="tagsHint" title="The server fetches it at its next report">Fetching</span>
                            <?php } else { ?>
                                <button type="button" data-cms-action class="button" data-number="<?= $n ?>"
                                    data-on_click="userConfirm" data-action="deliver" data-confirm="<?= $e($confirm) ?>">Deliver</button>
                            <?php } ?>
                            <?php $option = $options[$n] ?? ['state' => 'kept', 'why' => '']; ?>
                            <?php if ($option['state'] === 'used') { ?>
                                <button type="button" class="button icononly" disabled aria-label="v<?= $n ?> is used by <?= $e($vList($option['by'])) ?>"
                                    title="<?= $e('Used by ' . $vList($option['by']) . ': removing that one removes this one too') ?>"><i class="cmsIcon cmsIcon-link"></i></button>
                            <?php } elseif ($option['state'] === 'remove') {
                                $with = $option['with'];
                                $confirm = 'Remove v' . $n . ($with !== [] ? ' and ' . $vList($with) . ' (it uses their files)' : '') . ' from the hub?'
                                    . (array_intersect([$n, ...$with], $held) !== [] ? ' The server can no longer roll back to it.' : ''); ?>
                                <button type="button" data-cms-action class="button icononly" data-number="<?= $n ?>" aria-label="Remove v<?= $n ?>"
                                    data-on_click="userConfirm" data-action="removeVersion" data-confirm="<?= $e($confirm) ?>"
                                    title="<?= $e('Remove v' . $n . ($with !== [] ? ' with ' . $vList($with) : '')) ?>"><i class="cmsIcon cmsIcon-trash"></i></button>
                            <?php } else { ?>
                                <button type="button" class="button icononly" disabled aria-label="v<?= $n ?> is kept" title="<?= $e('Kept: ' . ($option['why'] ?? '')) ?>"><i class="cmsIcon cmsIcon-trash"></i></button>
                            <?php } ?>
                        </td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
<section class="widget">
    <header><h2>Setup</h2></header>
    <main>
        <h3>Fluxo Server connection</h3>
        <?php if (str_starts_with($hubUrl, 'https://')) { ?>
            <p class="tagsHint">Run <code>sudo fluxo-server cms-connect</code> on the Fluxo Server and paste this line at the prompt.</p>
            <pre class="signageCode"><?= $e((string) json_encode(['hub' => $hubUrl, 'key' => (string) $server->key], JSON_UNESCAPED_SLASHES)) ?></pre>
        <?php } else { ?>
            <p class="tagsHint">Configure an HTTPS hub address to connect a Fluxo Server.</p>
        <?php } ?>
        <h3>Separate DEV server</h3>
        <p class="tagsHint">On a DEV host, from <code>vendor/systopic/signage/server/</code>:</p>
        <pre class="signageCode"><?= $e('bash install.sh --hub ' . $hubUrl . ' --key ' . $server->key) ?></pre>
        <p class="tagsHint">That writes <code>/etc/signage/agent.json</code>:</p>
        <pre class="signageCode"><?= $e((string) json_encode(['hub' => $hubUrl, 'key' => (string) $server->key], JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES)) ?></pre>
        <?php if (DevServer::applies($server)) { ?>
            <h3>On this machine (DEV)</h3>
            <p class="tagsHint">Without a device: the agent and a small web server for the players (port 8402) run here, on the Centrifugo of the CMS (systopic/relay). <em>Start</em> above runs it without a console; by hand in any console (Python 3), Ctrl+C stops it:</p>
            <pre class="signageCode"><?= $e(DevServer::command($server)) ?></pre>
            <?php if ($players !== []) { ?>
                <p class="tagsHint">Players: a browser on this machine, best one not signed in to the CMS.</p>
                <pre class="signageCode"><?= $e(implode("\n", array_map(static fn($p): string => DevServer::playerUrl($server, $p), $players))) ?></pre>
                <p class="tagsHint">With <code>&amp;debug=1</code> the player loads the debug tool (packages/tools/debug) from the DEV server: what it does in the prompt <code>js</code>, the pages of the version as a tree.</p>
            <?php } ?>
        <?php } ?>
    </main>
</section>
<section class="widget is-list">
    <header>
        <h2><?= $players === [] ? 'No players yet' : 'Players' ?></h2>
        <?php if ($players !== [] && !$server->contentOnly) { ?>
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
