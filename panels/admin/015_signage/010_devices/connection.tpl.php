<?php
use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\Endpoint as HubEndpoint;
use Systopic\System\Auth\Approval;
use Systopic\System\Auth\LocalApprovals;

$pending = LocalApprovals::setup() !== null;
$restricted = Approval::required();
$eligible = $mayOperate && (!$restricted || Approval::link() !== null);
?>
<section class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header><h2>Connect this server</h2></header>
    <main class="fieldGrid is-stack">
        <?= Field::text('Server name', 'name', $server->name) ?>
        <?php if ($this->pairingLink === null) { ?>
            <?php if (!$eligible) { ?>
                <p class="cmsHint"><?= $pending
                    ? 'The first browser still needs approval. Ask the person who set up this CMS to finish setup in Sign-in &amp; Security.'
                    : 'You cannot create a connection link yet. Ask your CMS administrator to check your access and the approval settings.' ?></p>
            <?php } elseif ($pending) { ?>
                <p class="cmsHint"><span>Activate your browser first. In your profile, choose <strong>activate.fluxo</strong> and confirm with your passkey. Then return here to get the connection link.</span></p>
            <?php } else { ?>
                <p class="cmsHint"><?= $restricted
                    ? (LocalApprovals::enabled()
                        ? 'Confirm with your passkey to get a one-time link. Paste it into Server Config.'
                        : 'Request a link, open approvals and confirm the request. Select Get connection link again within two minutes.')
                    : 'Get a one-time link and paste it into Server Config to connect this SERVER to the CMS.' ?></p>
            <?php } ?>
            <div class="cmsBoxActions is-start">
                <?php if ($eligible && $pending) { ?>
                    <a class="button submit" href="<?= $e(Approval::reviewUrl()) ?>"><i class="cmsIcon cmsIcon-shield-check" aria-hidden="true"></i><span>Set up approvals</span></a>
                <?php } elseif ($eligible) { ?>
                    <button type="button" class="button submit" data-cms-action data-focus-id="connection-link" data-on_click="createPairingLink"><i class="cmsIcon cmsIcon-link" aria-hidden="true"></i><span>Get connection link</span></button>
                <?php } ?>
                <button type="button" class="button" data-cms-action data-on_click="checkStatus"><i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Check connection</span></button>
            </div>
        <?php } else { ?>
            <p class="cmsHint"><span>Open the <strong>Server Config</strong> address from your setup. Paste the link, choose <strong>Connect to CMS</strong> and return here to check the connection.</span></p>
            <label class="field"><span>Connection link</span>
                <input type="text" readonly value="<?= $e($this->pairingLink) ?>" onclick="this.select()" autocomplete="off" spellcheck="false">
            </label>
            <div class="cmsBoxActions is-start">
                <button type="button" class="button submit" data-copy="<?= $e($this->pairingLink) ?>" data-copy-feedback="signage-copy-result"><i class="cmsIcon cmsIcon-copy" aria-hidden="true"></i><span>Copy connection link</span></button>
                <button type="button" class="button" data-cms-action data-on_click="checkStatus"><i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Check connection</span></button>
                <button type="button" class="button" data-cms-action data-focus-id="renew-link" data-on_click="createPairingLink"><i class="cmsIcon cmsIcon-link" aria-hidden="true"></i><span>Get a new link</span></button>
            </div>
            <p class="cmsHint" id="signage-copy-result" role="status">The link works once and expires in 10 minutes.</p>
            <details class="cmsBox">
                <summary><h2>Use a code instead</h2></summary>
                <div class="cmsBoxBody fieldGrid is-stack">
                    <p class="cmsHint">Enter the CMS address and code in Server Config. Using either option invalidates both.</p>
                    <label class="field"><span>CMS address</span><input type="text" readonly value="<?= $e(HubEndpoint::url()) ?>"></label>
                    <label class="field"><span>One-time code</span><input type="text" readonly autocomplete="off" value="<?= $e($this->pairingCode) ?>"></label>
                </div>
            </details>
        <?php } ?>
    </main>
</section>
