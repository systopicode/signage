<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Tables\Hubs\Model as Hub;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$hub = $this->hub;
$servers = $this->devices->serversOf($hub);
$direct = array_filter($servers, static fn($s) => $s->standalone);
$servers = array_filter($servers, static fn($s) => !$s->standalone);
[, $status] = Signage::status($hub->lastSeen);
?>
<header class="signageHead">
    <h1><i class="cmsIcon cmsIcon-crosshairs"></i><span title="<?= $e($hub->name) ?>"><?= $e($hub->name) ?></span></h1>
    <span class="signageState"><?= Signage::dot($hub->lastSeen) ?><?= $e($status) ?></span>
    <button type="button" data-cms-action class="button icononly" data-kind="hub" data-object_id="<?= (int) $hub->id ?>" data-focus-id="remove-hub-<?= (int) $hub->id ?>"
        <?= $servers !== [] ? 'disabled title="Remove its SERVERS first"' : 'data-on_click="userConfirm" data-action="remove" data-confirm="Remove this hub?" title="Remove hub"' ?> aria-label="Remove hub"><i class="cmsIcon cmsIcon-trash"></i></button>
</header>
<section class="widget" data-kind="hub" data-object_id="<?= (int) $hub->id ?>">
    <header><h2>Hub</h2></header>
    <main class="fieldGrid">
        <?= Field::text('Name', 'name', $hub->name) ?>
        <?= Field::select('Type', 'type', $hub->type, Hub::TYPES, '', match ($hub->type) {
            Hub::LOCAL => 'This CMS supplies published content to the SERVERS below.',
            Hub::SERVER => 'A separate fluxo hub supplies content to the SERVERS below.',
            default => 'An external hub supplies content to the SERVERS below.',
        }) ?>
        <?php if ($hub->type !== Hub::LOCAL) { ?>
            <?= Field::text('Endpoint', 'endpoint', $hub->endpoint, 'is-wide', 'Address of the hub API. Its keys go into config.local.json.', 'url') ?>
        <?php } ?>
        <?= Field::textarea('Notes', 'notes', $hub->notes) ?>
    </main>
</section>
<section class="widget is-list">
    <header>
        <h2><?= $servers === [] ? 'No SERVERS yet' : 'SERVERS' ?></h2>
        <button type="button" data-cms-action class="button submit" data-on_click="addServer" data-hub_id="<?= (int) $hub->id ?>" data-focus-id="hub-add-server"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i><span>Add SERVER</span></button>
    </header>
    <?php if ($servers !== []) { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th></th><th>SERVER</th><th>VPN address</th><th>Active version</th><th>PLAYERS</th></tr></thead>
                <tbody>
                <?php foreach ($servers as $server) { ?>
                    <tr>
                        <td class="signageDotCell"><?= Signage::serverDot($server) ?></td>
                        <td data-table-subject><a class="ajax" href="<?= $e($this->link('server', (int) $server->id)) ?>" data-focus-id="hub-server-<?= (int) $server->id ?>"><?= $e($server->name) ?></a></td>
                        <td><?= $e(DeviceMetrics::vpnAddress($server->reported)) ?></td>
                        <td><?= $server->activeVersion !== null ? 'v' . (int) $server->activeVersion->number : '—' ?></td>
                        <td><?= count($this->devices->playersOf($server)) ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
<?php if ($hub->type === Hub::LOCAL) include __DIR__.'/standaloneList.tpl.php'; ?>
