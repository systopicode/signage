<details class="widget" data-kind="server" data-object_id="<?= (int)$server->id ?>" data-advanced_group="server-network"<?= $this->advancedGroup === 'server-network' ? ' open' : '' ?>>
    <summary><h2>Live data and website access</h2></summary>
    <main class="fieldGrid is-stack">
        <h3>SERVER live data</h3>
        <p class="tagsHint">Save a public JSON feed or replace a feed using the same name. Only host names are shown here. Use public URLs without passwords or tokens.</p>
        <?php foreach ($settings['feeds'] as $feed) { ?>
            <form class="cmsBoxActions is-start" method="put" action="configureServer" data-signal>
                <?php $settingFields('Remove feed',['name'=>$feed['name']]); ?>
                <strong><?= $e($feed['name']) ?></strong>
                <span><?= $e($feed['host']) ?> · <?= (int)$feed['minutes'] ?> min<?= $feed['failed'] ? ' · Last refresh failed' : '' ?></span>
                <?php $settingButton('Remove feed','trash',false); ?>
            </form>
        <?php } ?>
        <form class="fieldGrid is-stack" method="put" action="configureServer" data-signal>
            <?php $settingFields('Save feed'); ?>
            <div class="cmsBoxSplit">
                <label class="field"><span>Feed name</span><input name="name" pattern="[a-z][a-z0-9\-]{0,31}" maxlength="32" placeholder="weather" required></label>
                <label class="field"><span>Refresh interval in minutes</span><input name="minutes" type="number" value="10" min="5" max="1440" required></label>
            </div>
            <label class="field"><span>Public JSON source</span><input name="url" type="url" maxlength="1024" placeholder="https://example.com/weather.json" required></label>
            <div class="cmsBoxActions is-start"><?php $settingButton('Save feed'); ?></div>
        </form>
        <h3>Website access</h3>
        <p class="tagsHint">Allow a public HTTPS website for a verified PLAYER. Playback requires a PLAYER that supports the SERVER website policy.</p>
        <?php foreach ($settings['websites'] as $site) { ?>
            <form class="cmsBoxActions is-start" method="put" action="configureServer" data-signal>
                <?php $settingFields('Remove PLAYER website',['player'=>$site['player']]); ?>
                <strong>fluxo-<?= $e($site['player']) ?></strong>
                <span><?= $e($site['host']) ?><?= $site['stale'] ? ' · Verify device again' : '' ?></span>
                <?php $settingButton('Remove website','trash',false); ?>
            </form>
        <?php } ?>
        <?php if ($settings['verified']) { ?>
            <form class="fieldGrid is-stack" method="put" action="configureServer" data-signal>
                <?php $settingFields('Set PLAYER website'); ?>
                <div class="cmsBoxSplit">
                    <label class="field"><span>PLAYER</span><select name="player" required>
                        <option value="">Choose a PLAYER</option>
                        <?php foreach ($settings['verified'] as $unit) { ?>
                            <option value="<?= $e($unit['player'].':'.$unit['fingerprint']) ?>">fluxo-<?= $e($unit['player']) ?></option>
                        <?php } ?>
                    </select></label>
                    <label class="field"><span>Website URL</span><input name="url" type="url" maxlength="1024" placeholder="https://example.com/" required></label>
                </div>
                <label class="field"><span>Additional hosts (optional)</span><input name="hosts" maxlength="768" placeholder="images.example.com fonts.example.com"></label>
                <div class="cmsBoxActions is-start"><?php $settingButton('Save website access'); ?></div>
            </form>
        <?php } else { ?>
            <p class="tagsHint">Waiting for a verified PLAYER.</p>
        <?php } ?>
        <h3>Other devices on the PLAYER LAN</h3>
        <p class="tagsHint">Granting full internet access requires the SERVER password in SERVER Config.</p>
        <?php foreach ($settings['internet'] as $access) { ?>
            <form class="cmsBoxActions is-start" method="put" action="configureServer" data-signal>
                <?php $settingFields('Revoke internet access',$access); ?>
                <strong><?= $e($access['address']) ?></strong>
                <?php $settingButton('Revoke internet access','lock',false); ?>
            </form>
        <?php } ?>
    </main>
</details>
