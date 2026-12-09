<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Packages\Panel $this */

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$packages = $this->packages->packages;
?>
<h1>Packages</h1>
<p class="tagsHint">A package is the export of the pages below a node, or of all pages. Every build is a version; servers play the versions of their package.</p>
<section class="widget is-list">
    <header>
        <h2><?= $packages === [] ? 'No packages yet' : 'Packages' ?></h2>
        <button type="button" data-cms-action class="button submit" data-on_click="addPackage"><i class="cmsIcon cmsIcon-plus"></i><span>Add package</span></button>
    </header>
    <?php if ($packages !== []) { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>Package</th><th>Source</th><th>Latest version</th><th>Servers</th></tr></thead>
                <tbody>
                <?php foreach ($packages as $package) {
                    $latest = $this->packages->latest($package);
                    ?>
                    <tr>
                        <td data-table-subject><a class="ajax" href="<?= $e($this->link((int) $package->id)) ?>"><?= $e($package->name) ?></a></td>
                        <td><?= $e($this->sourceLabel($package)) ?></td>
                        <td><?= $latest !== null ? 'v' . (int) $latest->number : '—' ?></td>
                        <td><?= $e(implode(', ', array_map(static fn($s): string => (string) $s->name, $this->devices->serversWithPackage((int) $package->id))) ?: '—') ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
