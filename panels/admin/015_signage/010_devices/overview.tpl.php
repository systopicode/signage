<?php
/**
 * All servers and their players.
 *
 * @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this
 */

use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$servers = $this->devices->servers();
$direct = array_filter($servers, static fn($s) => $s->standalone);
$servers = array_filter($servers, static fn($s) => !$s->standalone);
?>
<h1>Devices</h1>
<p class="tagsHint"><?= $servers === []
    ? 'Add a SERVER and connect it in SERVER Config. Then add the PLAYERS it finds and choose a page for each screen.'
    : 'Expand a hub to see its SERVERS, then expand a SERVER to see its PLAYERS. Open a SERVER to add PLAYERS or publish content.' ?></p>
<section class="widget is-list">
    <header>
        <h2><?= $servers === [] ? 'No SERVERS yet' : 'SERVERS' ?></h2>
        <button type="button" data-cms-action class="button submit" data-on_click="addServer" data-focus-id="overview-add-server"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i><span>Add SERVER</span></button>
    </header>
    <?php if ($servers !== []) { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th></th><th>SERVER</th><th>Hub</th><th>Active version</th><th>PLAYERS</th></tr></thead>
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
<?php include __DIR__.'/standaloneList.tpl.php'; ?>
