<?php
use Systopic\System\Auth\Approval;
use Systopic\System\Auth\LocalApprovals;

$pending = LocalApprovals::setup() !== null;
$restricted = Approval::required();
$eligible = $mayOperate && (!$restricted || Approval::link() !== null);
?>
<?php if (!$eligible) { ?>
    <p class="cmsHint"><?= $pending
        ? 'The first browser still needs approval. Ask the person who set up this CMS to finish setup in Sign-in &amp; Security.'
        : 'You cannot create a connection link yet. Ask your CMS administrator to check your access and the approval settings.' ?></p>
<?php } elseif ($pending) { ?>
    <p class="cmsHint"><span>Activate your browser first. In your profile, choose <strong>activate.fluxo</strong> and confirm with your passkey. Then return here to get the connection link.</span></p>
<?php } else { ?>
    <p class="tagsHint"><?= $restricted
        ? 'Request a link, open approvals and confirm the request. Select Get connection link again within two minutes.'
        : 'Get a one-time link and paste it into Server Config to connect this SERVER to the CMS.' ?></p>
<?php } ?>
<div class="cmsBoxActions is-start">
    <?php if ($eligible && $pending) { ?>
        <a class="button submit" href="<?= $e(Approval::reviewUrl()) ?>"><i class="cmsIcon cmsIcon-shield-check" aria-hidden="true"></i><span>Set up approvals</span></a>
    <?php } elseif ($eligible) { ?>
        <button type="button" class="button submit" data-cms-action data-on_click="createPairingLink"><i class="cmsIcon cmsIcon-link" aria-hidden="true"></i><span>Get connection link</span></button>
    <?php } ?>
    <button type="button" class="button" data-cms-action data-on_click="checkStatus"><i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Check connection</span></button>
</div>
