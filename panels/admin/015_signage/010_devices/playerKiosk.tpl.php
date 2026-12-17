<?php
use Systopic\Signage\Gui\Field;
?>
<details class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>" data-advanced_group="player-manual"<?= $this->advancedGroup === 'player-manual' ? ' open' : '' ?>>
    <summary><h2>Manual kiosk setup</h2></summary>
    <main class="fieldGrid is-stack">
        <p class="tagsHint">For a separate kiosk browser only. Paired PLAYERS get their page automatically.</p>
        <?php if ($origin !== null || $dev !== null) { ?>
            <?= Field::readonly('Kiosk URL', $origin === null ? $dev : $origin . '/player/?key=' . rawurlencode((string) $player->key)) ?>
        <?php } else { ?>
            <p class="tagsHint">The kiosk URL appears once this SERVER reports its address.</p>
        <?php } ?>
        <?= Field::readonly('Key', $player->key) ?>
    </main>
</details>
