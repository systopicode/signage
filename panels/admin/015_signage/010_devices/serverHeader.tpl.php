<?php
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
?>
<header class="signageHead">
    <h1><i class="cmsIcon cmsIcon-sitemap"></i><span title="<?= $e($server->name) ?>"><?= $e($server->name) ?></span></h1>
    <span class="signageState"><?= Signage::serverDot($server) ?><?= $e($canPair ? 'Waiting for connection' : $status) ?></span>
    <?php if ($siteOrigin !== null) { ?>
        <a class="button" href="<?= $e($siteOrigin . '/config/') ?>" target="_blank" rel="noopener"><i class="cmsIcon cmsIcon-gear" aria-hidden="true"></i><span>Open SERVER Config</span></a>
    <?php } ?>
</header>
