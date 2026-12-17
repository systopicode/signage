<?php
use Systopic\Signage\Gui\DevServer;
?>
<details class="widget" data-kind="server" data-object_id="<?= (int) $server->id ?>" data-advanced_group="server-terminal">
    <summary><h2>Terminal setup</h2></summary>
    <main class="fieldGrid is-stack">
        <h3>fluxo SERVER</h3>
        <?php if (str_starts_with($hubUrl, 'https://')) { ?>
            <p class="tagsHint">For a SERVER that needs terminal setup, run <code>sudo fluxo-server cms-connect</code> and paste this line at the prompt.</p>
            <pre class="signageCode"><?= $e((string) json_encode(['hub' => $hubUrl, 'key' => (string) $server->key], JSON_UNESCAPED_SLASHES)) ?></pre>
        <?php } else { ?>
            <p class="tagsHint">Configure an HTTPS hub address to connect a fluxo SERVER.</p>
        <?php } ?>
        <h3>Separate DEV SERVER</h3>
        <p class="tagsHint">On the DEV host, run this from <code>vendor/systopic/signage/server/</code>.</p>
        <pre class="signageCode"><?= $e('bash install.sh --hub ' . $hubUrl . ' --key ' . $server->key) ?></pre>
        <?php if (DevServer::applies($server)) { ?>
            <h3>On this machine</h3>
            <p class="tagsHint">Run a local test SERVER with Python 3, or use <em>Start</em> under Activity. Press Ctrl+C to stop the command.</p>
            <pre class="signageCode"><?= $e(DevServer::command($server)) ?></pre>
            <?php if ($players !== []) { ?>
                <p class="tagsHint">Open the test PLAYERS in a separate browser window.</p>
                <pre class="signageCode"><?= $e(implode("\n", array_map(static fn($p): string => DevServer::playerUrl($server, $p), $players))) ?></pre>
                <p class="tagsHint">Append <code>&amp;debug=1</code> to a PLAYER URL to open its debug tools.</p>
            <?php } ?>
        <?php } ?>
    </main>
</details>
