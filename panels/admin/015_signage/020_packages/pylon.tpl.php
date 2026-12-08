<?php
/**
 * The packages, each with its latest version.
 *
 * @var \Systopic\Signage\Panels\Root\Admin\Signage\Packages\Panel $this
 */

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$pylonInSheet ??= false;
$selected = (int) ($this->state->id ?? 0);
$pylonWidth = (int) ($this->state->pylonWidth ?? 0);
?>
<div class="pylon cms <?= $pylonInSheet ? 'pylonSheetTree' : 'pylonSecondary' ?> signageTree"<?= $pylonWidth > 0 ? " style=\"--pylonWidth: {$pylonWidth}px;\"" : '' ?>>
    <header></header>
    <div class="pylonTitle pylonTreeToolbar">
        <h2><a class="ajax" href="<?= $e($this->link()) ?>">Packages</a></h2>
        <ul class="treeNavi">
            <li><button type="button" data-cms-action data-on_click="addPackage" title="Add package" aria-label="Add package"><i class="cmsIcon cmsIcon-plus" aria-hidden="true"></i></button></li>
        </ul>
    </div>
    <nav>
        <?php if ($this->packages->packages === []) { ?>
            <p class="tagsHint signageEmpty">No packages yet. Add one with +.</p>
        <?php } else { ?>
            <ul class="tree signagePackages">
                <?php foreach ($this->packages->packages as $package) {
                    $latest = $this->packages->latest($package);
                    $href = $this->link((int) $package->id) . ($pylonInSheet ? '&detail=1' : '');
                    ?>
                    <li<?= (int) $package->id === $selected ? " class='active'" : '' ?>><div class="treeRow"><span class="fold leaf"></span>
                        <a class="label ajax" href="<?= $e($href) ?>"><i class="type cmsIcon cmsIcon-cube"></i><span class="name"><?= $e($package->name) ?></span><span class="count"><?= $latest !== null ? 'v' . (int) $latest->number : '' ?></span></a>
                    </div></li>
                <?php } ?>
            </ul>
        <?php } ?>
    </nav>
</div>
