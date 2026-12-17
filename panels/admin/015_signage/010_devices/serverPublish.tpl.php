<?php
use Systopic\Signage\Gui\Field;
?>
<?php if ($hasAssignments && !$canPair) { ?>
<section class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header><h2>Publish</h2><?= Field::publicationRefresh() ?></header>
    <main>
        <?= Field::livePublication('server-'.(int)$server->id, $this->publicationStatus($server, null), refreshInHeader: true) ?>
    </main>
</section>
<?php } ?>
