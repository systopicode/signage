<?php
/**
 * All servers and their players.
 *
 * @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this
 */

use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$servers = $this->devices->servers();
?>
<h1>Devices</h1>
<p class="tagsHint"><?= $servers === []
    ? 'Add a server and connect it in Server Config. Then add the players it finds and choose a page for each screen.'
    : 'Expand a hub to see its servers, then expand a server to see its players. Open a server to add players or publish content.' ?></p>
<section class="widget is-list">
    <header>
        <h2><?= $servers === [] ? 'No servers yet' : 'Servers' ?></h2>
        <button type="button" data-cms-action class="button submit" data-on_click="addServer" data-focus-id="overview-add-server"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i><span>Add server</span></button>
    </header>
    <?php if ($servers !== []) { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th></th><th>Server</th><th>Hub</th><th>Active version</th><th>Players</th></tr></thead>
                <tbody>
                <?php foreach ($servers as $server) {
                    $players = $this->devices->playersOf($server);
                    $online = count(array_filter($players, static fn($p): bool => Signage::playerStatus($p)[0] === 'is-online'));
                    ?>
                    <tr>
                        <td class="signageDotCell"><?= Signage::serverDot($server) ?></td>
                        <td data-table-subject><a class="ajax" href="<?= $e($this->link('server', (int) $server->id)) ?>" data-focus-id="overview-server-<?= (int) $server->id ?>"><?= $e($server->name) ?></a></td>
                        <td><?= $e($server->hub?->name ?? '—') ?></td>
                        <td><?= $server->activeVersion !== null ? 'v' . (int) $server->activeVersion->number : '—' ?></td>
                        <td><?= count($players) ?><?= $players !== [] ? " <small>($online online)</small>" : '' ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
