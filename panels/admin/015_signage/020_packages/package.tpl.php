<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Packages\Panel $this */

use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Preview\Server as Preview;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$package = $this->package;
$servers = $this->devices->serversWithPackage((int) $package->id);
$versions = $this->packages->versionsOf($package);
$changes = $this->changes($package, $versions);
$devices = $this->parent?->child('devices');
$when = static fn(?DateTimeImmutable $d): string => $d === null ? '—' : \Systopic\System\Sys\LocalTime::format($d, \Systopic\System\Sys\LocalTime::DATETIME);
?>
<header class="signageHead">
    <h1><i class="cmsIcon cmsIcon-cube"></i><?= $e($package->name) ?></h1>
    <button type="button" data-cms-action class="button" data-package_id="<?= (int) $package->id ?>"
        data-on_click="userConfirm" data-action="build" data-confirm="Build a new version of this package? The first build copies all media and can take minutes." title="Export the pages, their files and the players as a new version">Build</button>
    <button type="button" data-cms-action class="button icononly" data-package_id="<?= (int) $package->id ?>"
        <?= $servers !== [] ? 'disabled title="Servers play this package"' : 'data-on_click="userConfirm" data-action="remove" data-confirm="Remove this package and its versions?" title="Remove package"' ?> aria-label="Remove package"><i class="cmsIcon cmsIcon-trash"></i></button>
</header>
<section class="widget" data-package_id="<?= (int) $package->id ?>">
    <header><h2>Package</h2></header>
    <main class="fieldGrid">
        <?= Field::text('Name', 'name', $package->name) ?>
        <?= Field::select('Source', 'node', $package->relationId('node') ?? '', Field::pageOptions($this->pages->pages, null, 'All pages'), 'is-wide', 'The pages below this one are exported.') ?>
        <?= Field::select('Activate', 'autoActivate', $package->autoActivate ? '1' : '0', ['0' => 'On command', '1' => 'As soon as staged']) ?>
        <?= Field::textarea('Notes', 'notes', $package->notes) ?>
    </main>
</section>
<section class="widget is-list">
    <header><h2><?= $servers === [] ? 'No servers play this package' : 'Servers' ?></h2></header>
    <?php if ($servers === []) { ?>
        <main><p class="tagsHint">Choose the package at a server under Devices.</p></main>
    <?php } else { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th></th><th>Server</th><th>Hub</th><th>Plays</th><th>Holds</th><th>Wanted</th><th>Players</th></tr></thead>
                <tbody>
                <?php foreach ($servers as $server) {
                    $state = new ServerState($server); ?>
                    <tr>
                        <td class="signageDotCell"><?= Signage::dot($server->lastSeen) ?></td>
                        <td data-table-subject><?php if ($devices !== null) { ?><a class="ajax" href="<?= $e($devices->href . '?server=' . (int) $server->id) ?>"><?= $e($server->name) ?></a><?php } else { echo $e($server->name); } ?></td>
                        <td><?= $e($server->hub?->name) ?></td>
                        <td><?= $e($state->plays()) ?></td>
                        <td><?= $e($state->holds()) ?></td>
                        <td title="<?= $e($state->error()) ?>"><?= $e($state->transfer() !== '' ? $state->transfer() : $state->wanted()) ?><?= $state->error() !== '' ? ' ⚠' : '' ?></td>
                        <td><?= count($this->devices->playersOf($server)) ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
<section class="widget is-list">
    <header><h2><?= $versions === [] ? 'No versions yet' : 'Versions' ?></h2></header>
    <?php if ($versions === []) { ?>
        <main><p class="tagsHint">Build exports the pages, their files and the players as a version into var/signage/.</p></main>
    <?php } else { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>Version</th><th>Created</th><th>By</th><th>Files</th><th>Size</th><th>Changes</th><th>To fetch</th><th>Open</th><th></th></tr></thead>
                <tbody>
                <?php foreach ($versions as $version) { ?>
                    <tr>
                        <td data-table-subject>v<?= (int) $version->number ?></td>
                        <td><?= $e($when($version->created)) ?></td>
                        <td><?= $e($version->createdBy?->name ?? '—') ?></td>
                        <td><?= (int) $version->files ?></td>
                        <td><?= $e(\str::formatbytes((int) ($version->size?->value ?? 0))) ?></td>
                        <?php $change = $changes[(int) $version->id] ?? null; ?>
                        <td title="added ~changed −removed files"><?= $change === null ? '—' : $e("+{$change['added']} ~{$change['changed']} −{$change['removed']}") ?></td>
                        <td title="What a server holding the version before fetches"><?= $change === null ? '—' : $e(\str::formatbytes($change['bytes'])) ?></td>
                        <td class="signageOpen">
                            <?php if ($change !== null) {
                                $player = Preview::baseOf((int) $package->id, (int) $version->number) . 'player/'; ?>
                                <a href="<?= $e($player) ?>" target="_blank" rel="noopener" title="The start page of the package">Start</a>
                                <?php foreach ($this->playersIn($package, $version) as $key => $name) { ?>
                                    · <a href="<?= $e($player . '?key=' . rawurlencode($key)) ?>" target="_blank" rel="noopener" title="As player <?= $e($name) ?>"><?= $e($name) ?></a>
                                <?php } ?>
                            <?php } else { echo '—'; } ?>
                        </td>
                        <td>
                            <?php if ($servers !== []) {
                                $n = (int) $version->number;
                                $confirm = $package->autoActivate
                                    ? "Deliver v$n to " . count($servers) . ' server(s)? They play it as soon as it is checked.'
                                    : "Deliver v$n to " . count($servers) . ' server(s)? They fetch it; Activate at the server plays it.'; ?>
                                <button type="button" data-cms-action class="button" data-package_id="<?= (int) $package->id ?>" data-number="<?= $n ?>"
                                    data-on_click="userConfirm" data-action="deliver" data-confirm="<?= $e($confirm) ?>">Deliver</button>
                            <?php } ?>
                        </td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
