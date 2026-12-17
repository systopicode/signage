<?php
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
?>
    <?php if ($players !== []) { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>PLAYER</th><th>Software version</th><th>Assigned page</th><th>Playback</th><th>Device health</th></tr></thead>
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
                        <td data-table-subject><?= Signage::playerDot($player) ?> <a class="ajax" href="<?= $e($playerLink) ?>"><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-monitor-play' ?>"></i> <?= $e($player->name) ?></a>
                            <?php if (($number = DeviceMetrics::deviceId($report, (string) $player->key)) !== null) { ?><br><small class="nowrap" title="Device ID">fluxo-<?= $e($number) ?></small><?php } ?>
                        </td>
                        <td data-table-summary><?= Field::softwareVersion($player->reported) ?></td>
                        <td data-table-preview-only<?= $node !== null && $assignedPage !== $reportedPage ? ' data-table-summary' : '' ?>>
                            <?php if ($node !== null) { ?><span data-table-mobile-only>Assigned </span><?= $e($assignedPage) ?><?php } else { ?>—<?php } ?>
                        </td>
                        <td <?= $node === null ? 'data-table-inline' : 'data-table-summary data-table-preview-only' ?>>
                            <?php if ($node === null) { ?>
                                <a class="button submit ajax" href="<?= $e($playerLink) ?>" data-focus-id="assignment-<?= (int) $player->id ?>" aria-label="Choose a page for <?= $e($player->name) ?>"><i class="cmsIcon cmsIcon-file" aria-hidden="true"></i><span>Choose a page</span></a>
                            <?php } else { ?>
                                <?= Signage::playbackIcon($playbackClass) ?> <strong><?= $e($playbackLabel) ?></strong>
                                <?php if ($reportedPage !== null) { ?>
                                    <small> · <?= $playbackClass === 'playing' ? '' : 'Last reported ' ?><?= $e($reportedPage) ?><?= $version !== null ? ' · v' . (int) $version : '' ?></small>
                                <?php } ?>
                            <?php } ?>
                        </td>
                        <td><?= Field::playerHealth($player->reported, Intake::playerOnline($player)) ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
