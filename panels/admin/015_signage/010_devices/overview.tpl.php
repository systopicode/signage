<?php
/**
 * All servers with their hub, package and players.
 *
 * @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this
 */

use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$servers = $this->devices->servers();
?>
<h1>Devices</h1>
<p class="tagsHint">A hub connects the CMS with the servers on site. A server plays one package and feeds its players.</p>
<section class="widget is-list">
    <header>
        <h2><?= $servers === [] ? 'No servers yet' : 'Servers' ?></h2>
        <button type="button" data-cms-action class="button submit" data-on_click="addHub"><i class="cmsIcon cmsIcon-plus"></i><span>Add hub</span></button>
    </header>
    <?php if ($servers === []) { ?>
        <main><p class="tagsHint"><?= $this->devices->hubs === [] ? 'Start with a hub. For tests without a VPN, a local hub serves the packages from this CMS.' : 'Open a hub and add a server to it.' ?></p></main>
    <?php } else { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th></th><th>Server</th><th>Hub</th><th>Package</th><th>Active version</th><th>Players</th></tr></thead>
                <tbody>
                <?php foreach ($servers as $server) {
                    $players = $this->devices->playersOf($server);
                    $online = count(array_filter($players, static fn($p): bool => Signage::status($p->lastSeen)[0] === 'is-online'));
                    ?>
                    <tr>
                        <td class="signageDotCell"><?= Signage::dot($server->lastSeen) ?></td>
                        <td data-table-subject><a class="ajax" href="<?= $e($this->link('server', (int) $server->id)) ?>"><?= $e($server->name) ?></a></td>
                        <td><?= $e($server->hub?->name) ?></td>
                        <td><?= $e($server->package?->name ?? '—') ?></td>
                        <td><?= $server->activeVersion !== null ? 'v' . (int) $server->activeVersion->number : '—' ?></td>
                        <td><?= count($players) ?><?= $players !== [] ? " <small>($online online)</small>" : '' ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
