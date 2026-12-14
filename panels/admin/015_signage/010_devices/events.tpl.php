<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Activity as ActivityView;
use Systopic\Signage\Queries\Activity\Activity;

$server = $this->server;
if ($server === null) {
    return;
}
$devices = $this->eventDevices($server);
$type = $this->state->eventType ?? '';
$device = $this->state->eventDevice ?? '';
if (!isset($devices[$device])) {
    $device = '';
}
$playerId = match ($device) {
    '' => null,
    'server' => 0,
    default => (int) substr($device, 1),
};
$events = Activity::eventsOf($this->scope, (int) $server->id, $type, $playerId);
?>
<section class="widget is-list logList" aria-label="Events" data-kind="server" data-object_id="<?= (int) $server->id ?>">
    <header>
        <h2>Events</h2>
        <?= ActivityView::eventFilters($type, $device, $devices) ?>
    </header>
    <?= ActivityView::events($events, $this->link(...), false, $type !== '' || $device !== '') ?>
</section>
