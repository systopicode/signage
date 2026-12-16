<?php
use Systopic\Signage\Gui\Activity;
use Systopic\Signage\Hub\SecurityLog;
use Systopic\System\Auth\Session;

if (!Session::isSuperuser() || !$this->server?->contentOnly) return;
$rows = SecurityLog::latest((int) $this->server->id);
?>
<section class="widget is-list logList" aria-label="Denied access">
    <header><h2>Denied access</h2></header>
    <main><p class="tagsHint">Last 40 reported attempts · 90 days of history · Logging is rate limited.</p></main>
    <?php if (!$rows) { ?>
        <main><p class="tagsHint">No denied connections reported.</p></main>
    <?php } else { ?>
        <div class="tableScroll">
            <table class="hover">
                <thead><tr><th>Date / time</th><th>Service</th><th>Source IP</th></tr></thead>
                <tbody>
                <?php foreach ($rows as [$stamp, $kind, $ip]) { ?>
                    <tr>
                        <td><?= Activity::when(new DateTimeImmutable('@' . intdiv($stamp, 1000000))) ?></td>
                        <td><?= match ($kind) { 'ssh' => 'SSH', 'config' => 'Config', default => 'WAN' } ?></td>
                        <td style="overflow-wrap:anywhere"><?= htmlspecialchars($ip, ENT_QUOTES) ?></td>
                    </tr>
                <?php } ?>
                </tbody>
            </table>
        </div>
    <?php } ?>
</section>
