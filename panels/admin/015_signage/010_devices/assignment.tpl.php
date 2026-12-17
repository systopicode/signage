<?php
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\PublicationApproval;

$protected = PublicationApproval::required($server);
$selected = $pages->pages[$node] ?? null;
?>
<form class="signageAssignment" action="publishAssignment" method="put"
    <?php if (!$protected) { ?>data-confirm="<?= $e('Publish all assigned pages for all players on ' . $server->name . '?') ?>"
    onsubmit="if (!confirm(this.dataset.confirm)) { event.stopImmediatePropagation(); return false; }"<?php } ?>>
    <div>
        <label class="field">
            <strong>1 · Choose a page for <?= $e($player->name) ?></strong>
            <input type="search" name="search" value="<?= $e($selected['label'] ?? '') ?>" autocomplete="off"
                placeholder="Search pages by title" data-on_input="<?= $e($searchUrl) ?>" data-feedback="none"
                data-kind="player" data-object_id="<?= (int) $player->id ?>"
                aria-controls="assignment-pages-<?= (int) $player->id ?>" aria-autocomplete="list"
                oninput="this.form.querySelector('[data-selection]').replaceChildren();this.form.querySelector('[type=submit]').disabled=true;document.getElementById(this.getAttribute('aria-controls')).replaceChildren()"
                onkeydown="if(event.key==='Enter'){event.preventDefault();this.form.querySelector('[data-node]')?.focus()}" required>
        </label>
        <div class="cmsChoices" id="assignment-pages-<?= (int) $player->id ?>" aria-live="polite"></div>
        <div data-selection aria-live="polite"><?= $selected ? Field::selectedPage($selected) : '' ?></div>
    </div>
    <div>
        <strong>2 · Publish to <?= $e($server->name) ?></strong>
        <p class="tagsHint"><?= $protected
            ? 'The page assignment is saved first. Your passkey then publishes to all assigned screens.'
            : 'This saves the page for this PLAYER and updates all assigned screens on this SERVER.' ?></p>
        <button class="button submit" type="submit"<?= $selected ? '' : ' disabled' ?>><i class="cmsIcon cmsIcon-paper-plane" aria-hidden="true"></i><span>Publish all on this server</span></button>
    </div>
</form>
