<?php
use Systopic\Signage\Gui\Field;
?>
<?php if ($server !== null) { ?>
<section class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>">
    <header><h2>Publish</h2></header>
    <main>
        <?= Field::livePublication('player-'.(int)$player->id, $this->publicationStatus($server, $player)) ?>
    </main>
</section>
<?php } ?>
