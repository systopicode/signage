<?php $selected = $pages->pages[$node] ?? null; ?>
<form class="signageAssignment" action="saveAssignment" method="put" data-kind="player" data-object_id="<?= (int) $player->id ?>">
    <label class="field">
        <span>Page to display</span>
        <input type="search" name="search" id="assignment-<?= (int) $player->id ?>" value="<?= $e($selected['label'] ?? '') ?>" autocomplete="off"
            placeholder="Search pages by title" data-on_input="<?= $e($searchUrl) ?>" data-feedback="none"
            data-kind="player" data-object_id="<?= (int) $player->id ?>"
            aria-controls="assignment-pages-<?= (int) $player->id ?>" aria-autocomplete="list"
            oninput="this.form.elements.value.value='';this.form.querySelector('[type=submit]').disabled=true;document.getElementById(this.getAttribute('aria-controls')).replaceChildren()"
            onkeydown="if(event.key==='Enter'){event.preventDefault();this.form.querySelector('.cmsChoice')?.focus()}" required>
    </label>
    <input type="hidden" name="value" value="">
    <button class="button" type="submit" disabled><i class="cmsIcon cmsIcon-check" aria-hidden="true"></i><span>Save assignment</span></button>
    <div class="cmsChoices" id="assignment-pages-<?= (int) $player->id ?>" aria-live="polite"></div>
    <small class="tagsHint">Save the assignment, then publish to update the screen.</small>
</form>
