<?php
use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\Signage\Hub\Intake;
?>
<?php if (!$canPair) {
    $connected = $statusClass === 'is-online';
    $delivery = $connected ? $deliveryState->progress() : null;
    $onlinePlayers = count(array_filter($players, static fn($player) => Intake::playerOnline($player)));
?>
<section class="widget">
    <header><h2>SERVER status</h2></header>
    <main class="fieldGrid is-stack">
        <div class="fieldGrid signageMetrics">
            <?= Field::connection($statusClass, $status) ?>
            <?php if (!$server->standalone) echo Field::maintenanceTunnel($report, $connected) ?>
            <div class="field"><span>PLAYERS online</span><div><?= $connected ? $onlinePlayers . ' of ' . count($players) : 'Unavailable' ?></div></div>
            <div class="field"><span><?= $connected ? 'Active content version' : 'Last reported content version' ?></span>
                <div><?= $activeNumber > 0 ? $e($activeVersion) : 'No active version reported' ?></div>
            </div>
            <div class="field"><span>CMS delivery</span><div><?= $e(($delivery['tone'] ?? '') === 'done' ? 'Version confirmed' : ($delivery['label'] ?? 'Unavailable')) ?></div>
                <?php if ($delivery && in_array($delivery['tone'], ['busy', 'error'], true)) { ?><small><?= $e($delivery['note']) ?></small><?php } ?>
            </div>
        </div>
        <?= Field::deviceMetrics($report, $connected, DeviceMetrics::deviceId($report)) ?>
        <?php if ($server->lastSeen !== null) { ?>
            <div class="field"><span>Last contact</span><time datetime="<?= $e($server->lastSeen->format(DATE_ATOM)) ?>"><?= $e(ActivityView::when($server->lastSeen)) ?></time></div>
        <?php } ?>
    </main>
</section>
<?php } ?>
