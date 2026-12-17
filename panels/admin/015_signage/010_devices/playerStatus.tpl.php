<?php
use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
?>
        <p class="cmsHint" role="status"><?= Signage::playbackIcon($playbackClass) ?><strong><?= $e($playbackLabel) ?></strong></p>
        <?= Field::connection($statusClass, $status) ?>
        <?php if ($server === null && ($reportedPage = $this->reportedPage($player, null)) !== null) { ?>
            <div class="field"><span>Last reported on screen</span>
                <div><?= $e($reportedPage) ?><?= !empty($seen['version']) ? ' · v' . (int) $seen['version'] : '' ?></div>
            </div>
        <?php } ?>
        <?php if (!$server?->standalone) echo Field::deviceMetrics($seen, $statusClass === 'is-online', DeviceMetrics::deviceId($server?->reported ?? [], (string) $player->key)) ?>
        <?php if ($player->lastSeen !== null) { ?>
            <div class="field"><span>Last contact</span><time datetime="<?= $e($player->lastSeen->format(DATE_ATOM)) ?>"><?= $e(ActivityView::when($player->lastSeen)) ?></time></div>
        <?php } ?>
        <?php if (!empty($seen['error'])) { ?><?= Field::readonly('Playback error', $seen['error']) ?><?php } ?>
