<?php $selected = $pages->pages[$node] ?? null; ?>
<form class="signageAssignment" action="saveAssignment" method="put" data-kind="player" data-object_id="<?= (int) $player->id ?>">
    <label class="field">
        <span>Page to display</span>
        <input type="search" name="search" id="assignment-<?= (int) $player->id ?>" value="<?= $e($selected['label'] ?? '') ?>" autocomplete="off"
            placeholder="Search pages by title" data-on_input="<?= $e($searchUrl) ?>" data-feedback="none"
            data-kind="player" data-object_id="<?= (int) $player->id ?>"
            aria-controls="assignment-pages-<?= (int) $player->id ?>" aria-autocomplete="list"
            oninput="this.form.elements.value.value='';document.getElementById(this.getAttribute('aria-controls')).replaceChildren()"
            onkeydown="if(event.key==='Enter' &amp;&amp; !event.isComposing){event.preventDefault();this.form.querySelector('.cmsChoice')?.focus()}" required>
    </label>
    <input type="hidden" name="value" value="">
    <div class="cmsChoices" id="assignment-pages-<?= (int) $player->id ?>" aria-live="polite"></div>
    <small class="tagsHint">Selecting a page saves it automatically. Publish to update the screen.</small>
</form>
