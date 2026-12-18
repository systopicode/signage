<details class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>" data-advanced_group="player-display">
    <summary><h2>Display and interaction</h2></summary>
    <?php $this->withView('displayControls', function () use ($displayResult, $busy, $controls, $e, $grant, $player, $seen, $server) {
        include __DIR__.'/displayControls.tpl.php';
    }); ?>
</details>
