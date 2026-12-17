<?php
use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Export\Cleanup;
use Systopic\Signage\Preview\Server as Preview;
$changes = $this->changes($server, $versions);
$manifests = $this->manifests($server, $versions);
// per version: kept, used by another (link), or removable with the versions whose folders it uses
$options = Cleanup::options($server, $versions);
$unused = Cleanup::unused($server, $versions);
$held = \Systopic\Signage\Tables\Servers\Operator::held($server);
$vList = static fn(array $numbers): string => implode(', ', array_map(static fn(int $n): string => "v$n", $numbers));
$latest = $versions[0] ?? null;
$latestManifest = $latest === null ? null : $manifests[(int) $latest->id];
// worth it when the latest still addresses files in older folders
$consolidatable = $latestManifest !== null && $latestManifest->isVersioned() && $latestManifest->own() < array_sum(array_column($latestManifest->files, 'size'));
?>
<details class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="versions"<?= $this->advancedGroup === 'versions' ? ' open' : '' ?>>
    <summary><h2>Versions</h2></summary>
    <main class="fieldGrid is-stack">
        <?php if ($mayOperate) { ?>
            <?= Field::select('Playback after verification', 'autoActivate', $server->autoActivate ? '1' : '0',
                ['0' => 'Wait for Activate', '1' => 'Play after verification'], '',
                'Applies to Publish all and Deliver. With Wait for Activate, the current version keeps playing until you select Activate in the SERVER step.') ?>
        <?php } ?>
        <?php if ($server->contentOnly) { ?>
            <p class="tagsHint">Roll back restores an older version from the CMS. The current version plays while the SERVER downloads and checks the files it needs.</p>
        <?php } ?>
        <div class="cmsBoxActions is-start">
            <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="build"
                data-confirm="Build a new version of this SERVER? It exports the pages of its PLAYERS. The first build copies all media and can take minutes." title="Prepare a version to preview before publishing"<?= $players === [] ? ' disabled' : '' ?>><i class="cmsIcon cmsIcon-hammer" aria-hidden="true"></i><span>Build version</span></button>
            <?php if (($n = $deliveryState->activatable()) !== null) { ?>
                <button type="button" data-cms-action class="button submit" data-on_click="userConfirm" data-action="activate" data-number="<?= $n ?>" data-confirm="Play v<?= $n ?> on this SERVER now? All PLAYERS on this SERVER reload."><i class="cmsIcon cmsIcon-play" aria-hidden="true"></i><span>Activate v<?= $n ?></span></button>
            <?php } ?>
            <?php if (($n = $deliveryState->rollBackTo()) !== null) { ?>
                <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="rollBack" data-number="<?= $n ?>"
                    data-focus-id="rollback-<?= (int) $server->id ?>" data-confirm="Restore v<?= $n ?> for all PLAYERS on this SERVER? The SERVER downloads any missing files and switches playback once the version is verified."><i class="cmsIcon cmsIcon-rotate-left" aria-hidden="true"></i><span>Roll back to v<?= $n ?></span></button>
            <?php } ?>
            <?php if ($consolidatable) { ?>
                <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="consolidate"
                    data-confirm="Make v<?= (int) $latest->number + 1 ?>: the content of v<?= (int) $latest->number ?>, every file in its own folder (copied, nothing rendered)? Deliver it; then the older versions can be removed." title="The latest again, every file in its own folder, so that the older versions can go"><i class="cmsIcon cmsIcon-rectangle-history" aria-hidden="true"></i><span>Consolidate</span></button>
            <?php } ?>
            <?php if ($unused !== []) { ?>
                <button type="button" data-cms-action class="button" data-on_click="userConfirm" data-action="removeUnused"
                    data-confirm="<?= $e('Remove ' . $vList($unused) . ' from the CMS history? These versions will no longer be available for rollback.') ?>" title="Remove saved versions that playback and upcoming deliveries do not need"><i class="cmsIcon cmsIcon-trash" aria-hidden="true"></i><span>Remove unused</span></button>
            <?php } ?>
        </div>
        <?php if ($versions === []) { ?>
            <p class="tagsHint">No versions yet.</p>
        <?php } else { ?>
            <div class="tableScroll">
                <table class="hover">
                    <thead><tr><th scope="col">Version</th><th scope="col">Status</th><th scope="col">Built</th><th scope="col">Content</th><th scope="col">Changes</th><?php if ($previewAvailable) { ?><th scope="col">Preview</th><?php } ?><th scope="col">Actions</th></tr></thead>
                    <tbody>
                    <?php foreach ($versions as $version) {
                        $n = (int) $version->number;
                        $isActive = $activeVersion === "v$n";
                        $change = $changes[(int) $version->id] ?? null;
                        $manifest = $manifests[(int) $version->id] ?? null;
                        $based = $manifest?->basedOn() ?? [];
                        $onServer = in_array($n, $held, true);
                        $requested = $n === (int) ($server->deliverVersion?->number ?? 0);
                        $fetching = $n === (int) ($server->reported['transfer']['version'] ?? 0); ?>
                        <tr>
                            <td data-table-subject><strong>v<?= $n ?></strong></td>
                            <td data-table-summary>
                                <?php if ($isActive) { ?><strong>Active</strong>
                                <?php } elseif ($onServer) { ?>Ready on server
                                <?php } elseif ($fetching) { ?>Downloading
                                <?php } elseif ($requested) { ?>Queued
                                <?php } else { ?>In CMS<?php } ?>
                            </td>
                            <td><div>
                                <?php if ($version->created !== null) { ?><time class="nowrap" datetime="<?= $e($version->created->format(DATE_ATOM)) ?>"><?= $e(ActivityView::when($version->created)) ?></time><?php } else { ?>—<?php } ?>
                                <?php if ($version->createdBy !== null) { ?><br><small><?= $e($version->createdBy->name) ?></small><?php } ?>
                            </div></td>
                            <td><div><?= (int) $version->files ?> files · <?= $e(\str::formatbytes((int) ($version->size?->value ?? 0))) ?>
                                <?php if ($based !== []) { ?><br><small>Reuses files from <?= $e($vList($based)) ?></small><?php } ?></div></td>
                            <td>
                                <?php if ($change === null) { ?>—
                                <?php } else { ?>
                                    <div>
                                        <span title="Added, changed and removed files"><?= $e("+{$change['added']} ~{$change['changed']} −{$change['removed']}") ?></span><br>
                                        <small title="Size of new and changed files compared with the previous version"><?= $e(\str::formatbytes($change['bytes'])) ?> changed</small>
                                    </div>
                                <?php } ?>
                            </td>
                            <?php if ($previewAvailable) { ?>
                                <td class="signageOpen">
                                    <?php if ($change !== null) {
                                        $start = Preview::baseOf((int) $server->id, $n) . 'player/'; ?>
                                        <a href="<?= $e($start) ?>" target="_blank" rel="noopener noreferrer" title="The start page of the version">Start</a>
                                        <?php foreach ($this->playersIn($server, $version) as $key => $name) { ?>
                                            · <a href="<?= $e($start . '?key=' . rawurlencode($key)) ?>" target="_blank" rel="noopener noreferrer" title="As PLAYER <?= $e($name) ?>"><?= $e($name) ?></a>
                                        <?php } ?>
                                    <?php } else { echo '—'; } ?>
                                </td>
                            <?php } ?>
                            <td class="icons" data-table-inline><ul>
                                <?php $confirm = $server->autoActivate
                                    ? "Deliver v$n for all PLAYERS on this SERVER? It plays it as soon as it is checked."
                                    : "Deliver v$n for all PLAYERS on this SERVER? It fetches it; Activate plays it."; ?>
                                <?php if ($server->contentOnly && $n < $activeNumber && !$requested) { ?>
                                    <li><button type="button" data-cms-action class="button" data-number="<?= $n ?>" aria-label="Restore v<?= $n ?>" data-focus-id="restore-v<?= $n ?>"
                                        data-on_click="userConfirm" data-action="rollBack" data-confirm="Restore v<?= $n ?> for all PLAYERS on this SERVER? The SERVER verifies the content before switching playback."><i class="cmsIcon cmsIcon-rotate-left" aria-hidden="true"></i><span>Restore</span></button></li>
                                <?php } elseif (!$isActive && !$onServer && !$requested) { ?>
                                    <li><button type="button" data-cms-action class="button" data-number="<?= $n ?>"
                                        data-on_click="userConfirm" data-action="deliver" data-confirm="<?= $e($confirm) ?>"><i class="cmsIcon cmsIcon-download" aria-hidden="true"></i><span>Deliver</span></button></li>
                                <?php } ?>
                                <?php $option = $options[$n] ?? ['state' => 'kept', 'why' => '']; ?>
                                <?php if ($option['state'] === 'used') { ?>
                                    <li><button type="button" class="button icononly" disabled aria-label="v<?= $n ?> is used by <?= $e($vList($option['by'])) ?>"
                                        title="<?= $e('Used by ' . $vList($option['by']) . ': removing that one removes this one too') ?>"><i class="cmsIcon cmsIcon-link"></i></button></li>
                                <?php } elseif ($option['state'] === 'remove') {
                                    $with = $option['with'];
                                    $confirm = 'Remove v' . $n . ($with !== [] ? ' and ' . $vList($with) . ' (it uses their files)' : '') . ' from the CMS history? The removed versions will no longer be available for rollback.'; ?>
                                    <li><button type="button" data-cms-action class="button icononly" data-number="<?= $n ?>" aria-label="Remove v<?= $n ?>"
                                        data-on_click="userConfirm" data-action="removeVersion" data-confirm="<?= $e($confirm) ?>"
                                        title="<?= $e('Remove v' . $n . ($with !== [] ? ' with ' . $vList($with) : '')) ?>"><i class="cmsIcon cmsIcon-trash"></i></button></li>
                                <?php } ?>
                            </ul></td>
                        </tr>
                    <?php } ?>
                    </tbody>
                </table>
            </div>
        <?php } ?>
    </main>
</details>
