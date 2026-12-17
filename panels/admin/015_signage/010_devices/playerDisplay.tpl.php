<?php
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Tables\Players\Model as Player;
$displayModes = $seen['display_modes'] ?? [];
$rotation = $seen['display_rotation'] ?? null;
$reportedTurn = $rotation ?? (['normal'=>0, 'right'=>1, 'inverted'=>2, 'left'=>3][strtolower($seen['rotation'] ?? '')] ?? null);
$modeKey = $seen['preferred_display_mode'] ?? 'auto';
$resolution = 'auto';
$rates = ['auto'=>['auto'=>'Automatic']];
foreach ($displayModes as $mode) {
    $size = $mode['width'].'x'.$mode['height'];
    $hz = rtrim(rtrim(number_format($mode['millihertz'] / 1000, 3, '.', ''), '0'), '.');
    $rates[$size][$mode['key']] = $hz.' Hz';
    if ($mode['key'] === $modeKey) $resolution = $size;
}
?>
<details class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>" data-advanced_group="player-display"<?= $this->advancedGroup === 'player-display' ? ' open' : '' ?>>
    <summary><h2>Display and interaction</h2></summary>
    <main class="fieldGrid is-stack">
        <?php if ($server?->contentOnly) { ?>
            <div class="cmsBoxSplit">
            <section class="widget">
                <header><h3>Display</h3></header>
                <main class="fieldGrid is-stack">
                    <?php if (!$grant && ($displayModes || $controls)) { ?>
                        <p class="tagsHint">Check the PLAYER connection and CMS maintenance on the SERVER to change these settings.</p>
                    <?php } ?>
                    <?php if (!isset($seen['display']) && !isset($seen['rotation'])
                        && !isset($seen['page_scrolling']) && !isset($seen['playback_area'])) { ?>
                        <p class="tagsHint">Waiting for the PLAYER to report its display and scrolling settings.</p>
                    <?php } else { ?>
                        <div class="cmsBoxSplit">
                            <div class="field"><span>Display signal</span><div><?= $e($seen['display'] ?? 'Not reported') ?></div></div>
                            <?php if (isset($seen['playback_area']['width'], $seen['playback_area']['height'])) { ?>
                                <div class="field"><span>Playback size</span><div><?= (int) $seen['playback_area']['width'] ?> × <?= (int) $seen['playback_area']['height'] ?> px</div></div>
                            <?php } ?>
                            <?php if (!$grant || !$displayModes || $rotation === null) { ?>
                                <div class="field"><span>System rotation</span><div><?= $reportedTurn === null ? 'Unavailable' : (int)$reportedTurn * 90 . '°' ?></div></div>
                            <?php } ?>
                            <?php if (!$controls || !isset($seen['page_scrolling'])) { ?>
                                <div class="field"><span>Page scrolling</span><div><?= isset($seen['page_scrolling']) ? ($seen['page_scrolling'] ? 'On' : 'Off') : 'Not reported' ?></div></div>
                            <?php } ?>
                        </div>
                    <?php } ?>
                    <?php if ($grant && $displayModes !== []) { ?>
                        <form class="fieldGrid is-stack" method="put" action="maintenanceDisplay" data-signal>
                            <div class="cmsBoxSplit">
                                <label class="field"><span>Resolution</span>
                                    <select name="resolution" data-options-for="mode"<?= $routine || $busy ? ' disabled' : '' ?>>
                                        <?php foreach ($rates as $size=>$options) { ?>
                                            <option value="<?= $e($size) ?>" data-options="<?= $e(json_encode($options, JSON_THROW_ON_ERROR)) ?>"<?= $resolution === $size ? ' selected' : '' ?>><?= $size === 'auto' ? 'Automatic' : $e(str_replace('x',' × ',$size)).' px' ?></option>
                                        <?php } ?>
                                        <option value="custom" data-options='{"custom":"Custom"}'>Custom…</option>
                                    </select>
                                </label>
                                <?php if ($routine) { ?>
                                    <input type="hidden" name="mode" value="<?= $e($modeKey) ?>">
                                <?php } ?>
                                <label class="field" data-rate><span>Refresh rate</span>
                                    <select<?= $routine ? ' disabled' : ' name="mode" required'.($busy ? ' disabled' : '') ?>>
                                        <?php foreach ($rates[$resolution] as $key=>$rate) { ?>
                                            <option value="<?= $e($key) ?>"<?= $modeKey === $key ? ' selected' : '' ?>><?= $e($rate) ?></option>
                                        <?php } ?>
                                    </select>
                                </label>
                            </div>
                            <?php if ($routine) { ?>
                                <small class="tagsHint"><i class="cmsIcon cmsIcon-lock" aria-hidden="true"></i> To change resolution or refresh rate, enable extended maintenance for this PLAYER in SERVER Config.</small>
                            <?php } else { ?>
                                <div class="signal-fields">
                                    <div class="cmsBoxSplit">
                                        <label class="field"><span>Width (px)</span><input name="width" type="number" min="1" max="16384" disabled required></label>
                                        <label class="field"><span>Height (px)</span><input name="height" type="number" min="1" max="16384" disabled required></label>
                                        <label class="field"><span>Refresh rate (Hz)</span><input name="hz" type="number" step="0.001" min="1" max="1000" disabled required></label>
                                    </div>
                                    <p class="tagsHint">Enter a resolution and refresh rate supported by this PLAYER.</p>
                                </div>
                            <?php } ?>
                            <?php if ($rotation !== null) { ?>
                                <label class="field"><span>System rotation</span>
                                    <select name="rotation" required<?= $busy ? ' disabled' : '' ?>>
                                        <?php foreach ([0, 90, 180, 270] as $i => $degrees) { ?>
                                            <option value="<?= $i ?>"<?= $rotation === $i ? ' selected' : '' ?>><?= $degrees ?>°</option>
                                        <?php } ?>
                                    </select>
                                </label>
                            <?php } ?>
                            <?php if (!$routine || $rotation !== null) { ?>
                                <div class="cmsBoxActions is-start">
                                    <button class="button submit" type="submit"<?= $busy ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-check" aria-hidden="true"></i><span>Apply to PLAYER</span></button>
                                </div>
                            <?php } ?>
                        </form>
                    <?php } ?>
                </main>
            </section>
            <section class="widget">
                <header><h3>Interaction</h3></header>
                <main class="fieldGrid is-stack">
                    <?php if ($controls) { ?>
                        <div class="fieldGrid is-stack">
                            <?php foreach (['page_scrolling'=>['Allow page scrolling','scroll','scrolling'], 'pointer_visible'=>['Show mouse pointer','pointer','pointer']] as $setting=>[$caption,$operation,$name]) {
                                if (!is_bool($seen[$setting] ?? null)) continue; ?>
                                <label class="checkbox"><span><?= $caption ?></span>
                                    <input type="checkbox" name="<?= $name ?>" class="switch tinyswitch" data-on_change="maintenanceOrder"
                                        data-operation="<?= $operation.($seen[$setting] ? 'Off' : 'On') ?>"<?= $seen[$setting] ? ' checked' : '' ?><?= $busy ? ' disabled' : '' ?>>
                                    <div><div></div></div></label>
                            <?php } ?>
                        </div>
                    <?php } ?>
                    <?= Field::select('Page navigation', 'reach', $player->reach ?? Player::REACH_LINKS, Player::REACHES, '', 'Publish the page to update which linked pages are available.') ?>
                </main>
            </section>
            </div>
        <?php } else { ?>
            <div class="cmsBoxSplit">
                <?= Field::text('Width (px)', 'width', $player->width, '', '', 'number') ?>
                <?= Field::text('Height (px)', 'height', $player->height, '', '', 'number') ?>
                <?= Field::select('Orientation', 'orientation', $player->orientation, Player::ORIENTATIONS) ?>
                <?= Field::select('Input', 'input', $player->input, Player::INPUTS) ?>
                <?= Field::select('Page navigation', 'reach', $player->reach ?? Player::REACH_LINKS, Player::REACHES, '', 'Publish the page to update which linked pages are available.') ?>
            </div>
        <?php } ?>
    </main>
</details>
