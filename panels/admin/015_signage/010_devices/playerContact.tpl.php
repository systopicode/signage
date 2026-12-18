<?php
use Systopic\Signage\Gui\Activity as ActivityView;
?>
        <?php if ($player->lastSeen !== null) { ?>
            <div class="field"><span>Last contact</span><time datetime="<?= $e($player->lastSeen->format(DATE_ATOM)) ?>"><?= $e(ActivityView::when($player->lastSeen)) ?></time></div>
        <?php } ?>
