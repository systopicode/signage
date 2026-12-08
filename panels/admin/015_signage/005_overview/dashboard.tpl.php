<?php
/** Dashboard: are the screens running? @var \Systopic\Signage\Panels\Root\Admin\Signage\Overview\Panel $this */

use Systopic\Signage\Gui\Activity as ActivityView;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$problems = $this->problems;
$link = $this->deviceLink(...);
$shown = array_slice($problems->list, 0, 5);
?>
<header><h2><i class="cmsIcon cmsIcon-tv"></i>Signage</h2></header>
<main>
    <?php if ($problems->servers === 0) { ?>
        <p class="hint">No servers yet.</p>
    <?php } else { ?>
        <p>
            <strong><?= $problems->serversOnline ?> / <?= $problems->servers ?></strong> server<?= $problems->servers === 1 ? '' : 's' ?> online,
            <strong><?= $problems->playersOnline ?> / <?= $problems->players ?></strong> player<?= $problems->players === 1 ? '' : 's' ?>
        </p>
        <?php if ($problems->list === []) { ?>
            <p class="hint"><i class="cmsIcon cmsIcon-circle-check"></i> All is well.</p>
        <?php } else { ?>
            <ul class="signageProblems">
                <?php foreach ($shown as $problem) { ?>
                    <li>
                        <i class="cmsIcon <?= $problem['level'] === 'error' ? 'cmsIcon-circle-exclamation is-error' : 'cmsIcon-triangle-exclamation is-warning' ?>"></i>
                        <?= implode(' ▸ ', array_filter([ActivityView::device($problem['server'], $link), ActivityView::device($problem['player'], $link)])) ?>:
                        <?= $e($problem['text']) ?>
                    </li>
                <?php } ?>
            </ul>
            <?php if (count($problems->list) > count($shown)) { ?>
                <p class="hint">and <?= count($problems->list) - count($shown) ?> more</p>
            <?php } ?>
        <?php } ?>
    <?php } ?>
</main>
<footer>
    <a class="ajax button" href="<?= $e(\http::$root . 'admin/signage/overview/') ?>"><i class="cmsIcon cmsIcon-tv"></i><span>Open Signage</span></a>
</footer>
