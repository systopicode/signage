<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Export\Cleanup;
use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\Endpoint as HubEndpoint;
use Systopic\Signage\Hub\ManagedPlayers;
use Systopic\Signage\Hub\Pairing;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Preview\Server as Preview;
use Systopic\Signage\Queries\Activity\Activity;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$server = $this->server;
$players = $this->devices->playersOf($server);
$hasAssignments = array_any($players, fn($player): bool => isset($this->pages->pages[(int) $player->relationId('node')]));
[$statusClass, $status] = Signage::serverStatus($server);
$canPair = Pairing::available($server);
$published = $server->activeVersion !== null ? $this->publishedPlayers($server, $server->activeVersion) : [];
$hubs = array_map(static fn($hub): string => (string) $hub->name, $this->hubsById());
$versions = $this->versions->forServer($server);
$state = new ServerState($server, array_map(static fn($v): int => (int) $v->number, $versions));
$activeVersion = $state->plays();
$nextVersion = $server->activateVersion === null ? null : 'v' . (int) $server->activateVersion->number;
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
$unknown = array_values(array_diff(array_filter(
    $server->contentOnly ? [] : (array) ($server->reported['unknown'] ?? []),
    static fn($k): bool => is_string($k) && preg_match('~^[A-Za-z0-9_-]{4,32}$~D', $k) === 1,
), $known));
$managed = array_diff_key(ManagedPlayers::candidates($server), array_fill_keys($known, true));
$commandButton = static fn(string $command, string $label, string $confirm, string $class = ''): string => sprintf(
    '<button type="button" data-cms-action class="button %s" data-kind="server" data-object_id="%d" data-on_click="userConfirm" data-action="command" data-command="%s" data-confirm="%s">%s</button>',
    $class, (int) $server->id, $command, htmlspecialchars($confirm, ENT_QUOTES), htmlspecialchars($label, ENT_QUOTES)
);
// a `local` hub is the CMS itself; other hubs give their own address
$hubUrl = $server->hub?->type === 'local' || trim((string) $server->hub?->endpoint) === '' ? HubEndpoint::url() : (string) $server->hub->endpoint;
?>
<header class="signageHead">
    <h1><i class="cmsIcon cmsIcon-server"></i><?= $e($server->name) ?></h1>
    <span class="signageState"><?= Signage::serverDot($server) ?><?= $e($canPair ? 'Waiting for connection' : $status) ?></span>
</header>
<?php if ($canPair) { ?>
<section class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header><h2>Connect this server</h2></header>
    <main class="fieldGrid is-stack">
        <?= Field::text('Server name', 'name', $server->name) ?>
        <?php if ($this->pairingLink === null) { ?>
            <p class="tagsHint">Get a one-time link here, then paste it into Server Config on the device.</p>
            <div class="cmsBoxActions is-start">
                <button type="button" class="button submit" data-cms-action data-on_click="createPairingLink">Get connection link</button>
                <button type="button" class="button" data-cms-action data-on_click="checkStatus">Check connection</button>
            </div>
        <?php } else { ?>
            <p class="cmsHint"><span>Open the <strong>Server Config</strong> address from your setup. Paste the link, choose <strong>Connect to CMS</strong> and return here to check the connection.</span></p>
            <label class="field"><span>Connection link</span>
                <input type="text" readonly value="<?= $e($this->pairingLink) ?>" onclick="this.select()" autocomplete="off" spellcheck="false">
            </label>
            <div class="cmsBoxActions is-start">
                <button type="button" class="button submit" data-copy="<?= $e($this->pairingLink) ?>" data-copy-feedback="signage-copy-result">Copy connection link</button>
                <button type="button" class="button" data-cms-action data-on_click="checkStatus">Check connection</button>
                <button type="button" class="button" data-cms-action data-on_click="createPairingLink">Get a new link</button>
            </div>
            <p class="cmsHint" id="signage-copy-result" role="status">The link works once and expires in 10 minutes.</p>
        <?php } ?>
    </main>
</section>
<?php } ?>
<?php if ((!$canPair && $managed === [] && $unknown === []) || $players !== []) { ?>
<section class="widget is-list" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header>
        <h2><?= $players === [] ? 'Connect a player' : 'Players' ?></h2>
    </header>
    <?php if ($players !== []) { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>Player</th><th>Assigned page</th><th>Playback</th></tr></thead>
                <tbody>
                <?php foreach ($players as $player) {
                    $playerLink = $this->link('player', (int) $player->id);
                    $assignment = $published[(string) $player->key] ?? null;
                    $publishedNode = $assignment['node'] ?? null;
                    $node = $player->relationId('node');
                    $assignedPage = $this->pages->label($node);
                    $reportedPage = $this->reportedPage($player, $assignment);
                    $version = $player->reported['version'] ?? null;
                    [$playbackClass, $playbackLabel] = Signage::playbackStatus($player, isset($publishedNode) ? (int) $publishedNode : null);
                    ?>
                    <tr>
                        <td data-table-subject><?= Signage::playerDot($player) ?> <a class="ajax" href="<?= $e($playerLink) ?>"><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-desktop' ?>"></i> <?= $e($player->name) ?></a></td>
                        <td data-table-preview-only<?= $node !== null && $assignedPage !== $reportedPage ? ' data-table-summary' : '' ?>>
                            <?php if ($node !== null) { ?><span data-table-mobile-only>Assigned </span><?= $e($assignedPage) ?><?php } else { ?>—<?php } ?>
                        </td>
                        <td <?= $node === null ? 'data-table-inline' : 'data-table-summary data-table-preview-only' ?>>
                            <?php if ($node === null) { ?>
                                <a class="button submit ajax" href="<?= $e($playerLink) ?>" data-focus-id="choose-page-<?= (int) $player->id ?>" aria-label="Choose a page for <?= $e($player->name) ?>">Choose a page</a>
                            <?php } else { ?>
                                <?= Signage::playbackIcon($playbackClass) ?> <strong><?= $e($playbackLabel) ?></strong>
                                <?php if ($reportedPage !== null) { ?>
                                    <small> · <?= $playbackClass === 'playing' ? '' : 'Last reported ' ?><?= $e($reportedPage) ?><?= $version !== null ? ' · v' . (int) $version : '' ?></small>
                                <?php } ?>
                            <?php } ?>
                        </td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } else { ?>
        <main>
            <p class="tagsHint"><?= $server->contentOnly
                ? 'Turn on the player and connect its network cable to the server’s player network.'
                : 'Players will appear here when the server finds them.' ?></p>
            <button type="button" class="button" data-cms-action data-on_click="checkStatus">Check for players</button>
        </main>
    <?php } ?>
</section>
<?php } ?>
<?php if ($managed !== [] || $unknown !== []) { ?>
    <section class="widget is-list">
        <header><h2>Discovered players</h2></header>
        <p class="tagsHint">Add the players you want to manage. Then choose a page for each screen.</p>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>Player</th><th></th></tr></thead>
                <tbody>
                <?php foreach ($managed as $key => $player) { ?>
                    <tr>
                        <td data-table-subject><?= $e($player['name']) ?>
                            <?php if ($player['id'] !== '' && $player['name'] !== 'fluxo-' . $player['id']) { ?>
                                <small> · fluxo-<?= $e($player['id']) ?></small>
                            <?php } ?>
                        </td>
                        <td class="rightAlign" data-table-inline><button type="button" class="button submit" data-cms-action data-on_click="addManagedPlayer" data-server_id="<?= (int) $server->id ?>" data-key="<?= $e($key) ?>" aria-label="Add player <?= $e($player['name']) ?>"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i> Add player</button></td>
                    </tr>
                <?php } ?>
                <?php foreach ($unknown as $key) { ?>
                    <tr>
                        <td data-table-subject><code><?= $e($key) ?></code></td>
                        <td class="rightAlign" data-table-inline><button type="button" data-cms-action class="button" data-on_click="addUnknownPlayer" data-server_id="<?= (int) $server->id ?>" data-key="<?= $e($key) ?>"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i> Add player</button></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    </section>
<?php } ?>
<?php if ($hasAssignments) { ?>
<section class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header>
        <h2>Publish</h2>
        <button type="button" data-cms-action class="button submit" data-on_click="userConfirm" data-action="publish"
            data-confirm="Publish the assigned pages for all players on this server?">Publish to players</button>
    </header>
    <main class="fieldGrid is-stack">
        <div class="field"><span>Active on server</span><div><?= $activeVersion !== '—' ? $e($activeVersion) : 'Nothing published yet' ?></div></div>
        <?php if ($nextVersion !== null && $nextVersion !== $activeVersion) { ?>
            <div class="field"><span>Waiting to activate</span><div><?= $e($nextVersion) ?></div></div>
        <?php } ?>
        <?php if ($state->transfer() !== '') { ?><div class="field"><span>Downloading to server</span><div><?= $e($state->transfer()) ?></div></div><?php } ?>
        <?php if ($state->error() !== '') { ?><p class="cmsHint"><?= Signage::playbackIcon('error') ?><span><?= $e($state->error()) ?></span></p><?php } ?>
    </main>
</section>
<?php } ?>
<details class="widget"<?= $this->advancedGroup !== '' ? ' open' : '' ?>>
    <summary><h2>Advanced</h2></summary>
    <main>
        <details class="cmsBox" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="server-settings"<?= $this->advancedGroup === 'server-settings' ? ' open' : '' ?>>
            <summary><h2>Server settings</h2></summary>
            <div class="cmsBoxBody fieldGrid is-stack">
                <?php if (!$canPair) { ?><?= Field::text('Server name', 'name', $server->name) ?><?php } ?>
                <?= Field::select('Hub', 'hub', $server->relationId('hub'), $hubs) ?>
                <?= Field::select('Activate', 'autoActivate', $server->autoActivate ? '1' : '0', ['0' => 'On command', '1' => 'As soon as staged'], '', 'Choose when a verified version starts playing.') ?>
                <?= Field::text('VPN address', 'vpnAddress', $server->vpnAddress) ?>
                <?php if ($server->contentOnly) { ?>
                    <?= Field::readonly('Mode', 'Content delivery', '', 'Use the site maintenance tools for device actions.') ?>
                <?php } ?>
                <?= Field::textarea('Notes', 'notes', $server->notes, '') ?>
            </div>
            <div class="cmsBoxActions is-start">
                <button type="button" data-cms-action class="button" data-focus-id="remove-server-<?= (int) $server->id ?>"
                    <?= $players !== [] ? 'disabled title="Remove its players first"' : 'data-on_click="userConfirm" data-action="remove" data-confirm="Remove this server?"' ?>>Remove server</button>
            </div>
        </details>
        <details class="cmsBox" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="versions"<?= $this->advancedGroup === 'versions' ? ' open' : '' ?>>
            <summary><h2>Versions</h2></summary>
            <div class="cmsBoxBody">
                <p class="tagsHint">Preview, deliver, or restore a version of this server’s content. Use Build to prepare a version for review.</p>
                <p class="tagsHint"><strong>Ready on server</strong> <?= $e($state->holds()) ?></p>
                <div class="cmsBoxActions is-start">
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
                </div>
                <?php if ($versions === []) { ?>
                    <p class="tagsHint">No versions yet.</p>
                <?php } else { ?>
                    <div class="tableScroll">
                        <table class="hover">
                            <thead><tr><th>Version</th><th>Created</th><th>By</th><th>Files</th><th>Size</th><th>Changes</th><th>To fetch</th><?php if ($previewAvailable) { ?><th>Preview</th><?php } ?><th>Status</th></tr></thead>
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
                                    <?php if ($previewAvailable) { ?>
                                        <td class="signageOpen">
                                            <?php if ($change !== null) {
                                                $start = Preview::baseOf((int) $server->id, $n) . 'player/'; ?>
                                                <a href="<?= $e($start) ?>" target="_blank" rel="noopener noreferrer" title="The start page of the version">Start</a>
                                                <?php foreach ($this->playersIn($server, $version) as $key => $name) { ?>
                                                    · <a href="<?= $e($start . '?key=' . rawurlencode($key)) ?>" target="_blank" rel="noopener noreferrer" title="As player <?= $e($name) ?>"><?= $e($name) ?></a>
                                                <?php } ?>
                                            <?php } else { echo '—'; } ?>
                                        </td>
                                    <?php } ?>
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
            </div>
        </details>
        <details class="cmsBox" data-kind="server" data-object_id="<?= (int) $server->id ?>">
            <summary><h2>Manual setup</h2></summary>
            <div class="cmsBoxBody">
                <p class="tagsHint">Use this for older equipment or a kiosk browser. For a Fluxo Player, use discovery on the server page.</p>
                <div class="cmsBoxActions is-start">
                    <button type="button" data-cms-action class="button" data-on_click="addPlayer" data-server_id="<?= (int) $server->id ?>">Add player manually</button>
                </div>
                <details class="cmsBox">
                    <summary><h2>Connect a server using the terminal</h2></summary>
                    <div class="cmsBoxBody">
                        <h3>Fluxo Server</h3>
                        <?php if (str_starts_with($hubUrl, 'https://')) { ?>
                            <p class="tagsHint">For a server that needs terminal setup, run <code>sudo fluxo-server cms-connect</code> and paste this line at the prompt.</p>
                            <pre class="signageCode"><?= $e((string) json_encode(['hub' => $hubUrl, 'key' => (string) $server->key], JSON_UNESCAPED_SLASHES)) ?></pre>
                        <?php } else { ?>
                            <p class="tagsHint">Configure an HTTPS hub address to connect a Fluxo Server.</p>
                        <?php } ?>
                        <h3>Separate DEV server</h3>
                        <p class="tagsHint">On the DEV host, run this from <code>vendor/systopic/signage/server/</code>.</p>
                        <pre class="signageCode"><?= $e('bash install.sh --hub ' . $hubUrl . ' --key ' . $server->key) ?></pre>
                        <?php if (DevServer::applies($server)) { ?>
                            <h3>On this machine</h3>
                            <p class="tagsHint">Run a local test server with Python 3, or use <em>Start</em> under Activity. Press Ctrl+C to stop the command.</p>
                            <pre class="signageCode"><?= $e(DevServer::command($server)) ?></pre>
                            <?php if ($players !== []) { ?>
                                <p class="tagsHint">Open the test players in a separate browser window.</p>
                                <pre class="signageCode"><?= $e(implode("\n", array_map(static fn($p): string => DevServer::playerUrl($server, $p), $players))) ?></pre>
                                <p class="tagsHint">Append <code>&amp;debug=1</code> to a player URL to open its debug tools.</p>
                            <?php } ?>
                        <?php } ?>
                    </div>
                </details>
            </div>
        </details>
        <details class="cmsBox" data-advanced_group="activity"<?= $this->advancedGroup === 'activity' ? ' open' : '' ?>>
            <summary><h2>Activity</h2></summary>
            <div class="cmsBoxBody">
                <h3>Commands</h3>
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
                <?php if ($players !== [] && !$server->contentOnly) { ?>
                    <?= $commandButton('identify', 'Identify all', 'Show name and key on every screen of this server for 15 seconds?') ?>
                    <?= $commandButton('reload', 'Reload all', 'Reload every player of this server?') ?>
                <?php } ?>
                <?= ActivityView::commands(Activity::commandsOf($this->scope, (int) $server->id), $link) ?>
                <h3>Events</h3>
                <?= ActivityView::events(Activity::eventsOf($this->scope, (int) $server->id), $link, false) ?>
            </div>
        </details>
    </main>
</details>
