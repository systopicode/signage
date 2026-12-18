<?php

/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Cleanup;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Gui\Publication;
use Systopic\Signage\Hub\Maintenance;
use Systopic\Signage\Hub\ManagedPlayers;
use Systopic\Signage\Hub\Pairing;
use Systopic\Signage\Hub\Standalone;
use Systopic\Signage\Hub\Push;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Tables\Commands\Operator as CommandOperator;
use Systopic\Signage\Tables\Events\Model as Event;
use Systopic\Signage\Tables\Events\Operator as EventOperator;
use Systopic\Signage\Tables\Hubs\Operator as HubOperator;
use Systopic\Signage\Tables\Versions\Model as Version;
use Systopic\Signage\Tables\Players\Operator as PlayerOperator;
use Systopic\Signage\Tables\Servers\Operator as ServerOperator;

$devices = $this->devices;
$kind = (string) \http::dataset('kind', '');
$id = (int) \http::dataset('object_id', 0);
$object = match ($kind) {
    'hub' => $devices->hub($id),
    'server' => $devices->server($id),
    'player' => $devices->player($id),
    default => null,
};

// The private delivery target has no SERVER settings, pairing or additional screens.
$targetId = (int)\http::dataset('server_id', 0);
if (($kind === 'server' && $object?->standalone)
    || ($targetId && $devices->server($targetId)?->standalone
        && !in_array($this->action, ['publish','retryPublication','publicationStatus'], true))) return;
if ($kind === 'player' && $object?->server?->standalone && in_array($this->action,
    ['command','usbInput','maintenanceOrder','maintenanceLabel','maintenanceDisplay'], true)) return;

$changes = [
    'addStandalone'=>'Add standalone PLAYER', 'linkStandalone'=>'Create or replace PLAYER playback link',
    'revokeStandalone'=>'Revoke PLAYER playback link',
    'addHub'=>'Add a hub', 'addServer'=>'Add a SERVER',
    'addPlayer'=>'Create a PLAYER', 'addManagedPlayer'=>'Add a verified PLAYER',
    'addUnknownPlayer'=>'Add a discovered PLAYER', 'confirmPlayer'=>'Connect a PLAYER', 'remove'=>'Remove device',
];
if (isset($changes[$this->action])) {
    if (\http::method() !== 'PUT' || !Signage::mayOperateDevices()) {
        \message::error('An active CMS administrator session is required for device actions.');
        return;
    }
    if ($this->action === 'remove' && $object && in_array($kind, ['player', 'server'], true)) {
        $changes['remove'] = 'Remove and disconnect ' . strtoupper($kind);
        $site = $kind === 'server' ? $object : $object->server;
        if ($kind === 'server' && $devices->playersOf($site)) {
            \message::error('Remove the PLAYERS of this SERVER first.');
            return;
        }
        // Standalone links and manually created kiosk entries have no LAN pairing.
        if ($site?->contentOnly && !$site->standalone && $site->lastSeen !== null
            && ($kind === 'server' || str_starts_with((string) $object->key, 'fx-')
                || \Systopic\Signage\Hub\DeviceMetrics::deviceId($site->reported, (string) $object->key))) {
            try {
                $actor = Signage::userId();
                if (!$actor) throw new \RuntimeException('An active administrator session is required.');
                $order = Maintenance::disconnect($object, $actor);
                Activity::prepare($this->scope);
                $this->scope->save(EventOperator::create('command', $changes['remove'].' · '.$order, $site, null, $actor));
                \message::info('Waiting for disconnection. The CMS entry stays until the SERVER confirms.');
            } catch (\RuntimeException $error) {
                \message::error($error->getMessage());
            }
            $this->redraw();
            return;
        }
    }
    $parentId = (int) \http::dataset('server_id', 0);
    $parent = $parentId ? $devices->server($parentId) : null;
    $hubId = (int) \http::dataset('hub_id', 0);
    $key = (string) \http::dataset('key', '');
    $target = ['change'=>$changes[$this->action]];
    if ($object) $target[$kind] = (string) $object->name . ' (#' . $id . ')';
    if ($parent) $target['serverName'] = (string) $parent->name . ' (#' . $parentId . ')';
    if ($hubId) $target['hubName'] = (string) $devices->hub($hubId)?->name . ' (#' . $hubId . ')';
    if ($this->action === 'addManagedPlayer') {
        $candidate = $parent ? (ManagedPlayers::candidates($parent)[$key] ?? null) : null;
        if (!$candidate) {
            \message::error('This SERVER has not recently reported that PLAYER. Check for PLAYERS again.');
            return;
        }
        $target['playerName'] = $candidate['name'];
        if ($candidate['id'] !== '') $target['device'] = 'fluxo-' . $candidate['id'];
    }
    if ($this->action === 'confirmPlayer') $target['device'] = 'fluxo-' . (string) \http::posted('device', '');
    if (!\Systopic\System\Auth\Approval::change($this->action==='remove'?'signage.remove':'signage.manage', $target,
        [$this->action,$kind,$id,$parentId,$hubId,$key,$parent?->key,
            $this->action==='confirmPlayer' ? (string) \http::posted('code','') : null])) {
        $this->redraw();
        return;
    }
}

switch ($this->action) {
    case 'configureServer':
    case 'revokeMaintenance':
    case 'usbInput':
        $actor = Signage::userId();
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices() || $actor === null
            || !in_array($kind, ['player','server'], true) || !$object) break;
        try {
            if ($this->action === 'configureServer') {
                if ($kind !== 'server' || $this->kind !== 'server' || (int)$this->state->id !== $id) break;
                $operation = (string) \http::posted('operation','');
                $input = [];
                foreach (['name','url','minutes','player','hosts','instance','address','window'] as $field) {
                    $input[$field] = \http::posted($field, '');
                }
                if ($operation === 'Set PLAYER website' && is_string($input['player'])) {
                    [$input['player'], $input['fingerprint']] = array_pad(explode(':',$input['player'],2),2,'');
                }
                $order = Maintenance::configure($object, $actor, (string) \http::posted('binding',''), $operation, $input);
            } elseif ($this->action === 'revokeMaintenance') {
                if ($kind !== 'server') break;
                $operation = Maintenance::REVOKE;
                $order = Maintenance::revoke($object, $actor, (string) \http::dataset('binding', ''));
            } else {
                $operation = (string) \http::dataset('operation', '');
                $order = Maintenance::usb($object, $actor, (string) \http::dataset('instance', ''), $operation);
            }
            Activity::prepare($this->scope);
            $this->scope->save(EventOperator::create('command', $operation.' · '.$order,
                $kind === 'player' ? $object->server : $object, $kind === 'player' ? $object : null, $actor));
        } catch (\RuntimeException $error) {
            \message::error($error->getMessage());
        }
        $this->redraw();
        break;

    case 'maintenanceOrder':
    case 'maintenanceLabel':
    case 'maintenanceDisplay':
        $actor = Signage::userId();
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices() || $actor === null || $kind !== 'player' || $object?->server === null) break;
        $action = match ($this->action) {
            'maintenanceLabel' => 'label',
            'maintenanceDisplay' => 'display',
            default => (string) \http::dataset('operation', ''),
        };
        $parameters = $action === 'label' ? ['name'=>(string)\http::posted('deviceName', '')] : [];
        if ($action === 'display') {
            $mode = (string) \http::posted('mode', '');
            $rotation = (string) \http::posted('rotation', '');
            $reported = $object->reported;
            $resolution = (string) \http::posted('resolution', '');
            if ($resolution !== '' && $resolution !== (explode(':', $mode, 2)[0])) {
                \message::error('Select a refresh rate for the chosen resolution.');
                break;
            }
            if ($mode === 'custom') {
                $mode = Maintenance::matchMode((array) ($reported['display_modes'] ?? []),
                    (string) \http::posted('width', ''), (string) \http::posted('height', ''), (string) \http::posted('hz', ''));
            }
            if (empty($reported['display_modes']) || ($mode !== 'auto' && !in_array($mode, array_column((array) ($reported['display_modes'] ?? []), 'key'), true))
                || ($rotation !== '' && (!isset($reported['display_rotation']) || !in_array($rotation, ['0', '1', '2', '3'], true)))) {
                \message::error('Choose an output mode and rotation supported by the PLAYER.');
                break;
            }
            $parameters = ['mode' => $mode];
            if ($rotation !== '') $parameters['rotation'] = $rotation;
        }
        try {
            $id = Maintenance::queue($object, $actor, $action, $parameters);
            if ($action === 'screenshot') $this->screenshotOrder = $id;
        } catch (\RuntimeException $error) {
            if (in_array($action, ['pointerOn','pointerOff','scrollOn','scrollOff'], true)) {
                $this->updateView('displayControls');
            }
            if ($action === 'screenshot') $this->screenshotOrder = 'rejected';
            \message::error($error->getMessage());
            $this->redraw();
            break;
        }
        Activity::prepare($this->scope);
        $this->scope->save(EventOperator::create('command', $action . ' · ' . $id, $object->server, $object, $actor));
        $this->redraw();
        break;

    case 'maintenanceResult':
        $actor = Signage::userId();
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices() || $actor === null
            || !in_array($kind,['player','server'],true) || !$object || $this->kind !== $kind || (int)$this->state->id !== $id) break;
        // The signed mailbox result is a file, so it may arrive without a Relay event.
        if ((Maintenance::view($object, $actor)['state'] ?? '') !== 'pending') $this->redraw();
        break;

    case 'filterEvents':
        $server = $this->server;
        if (\http::method() !== 'PUT' || $server === null || $kind !== 'server' || $id !== (int) $server->id) {
            break;
        }
        $value = (string) \http::values('value', '');
        switch (\http::dataset('filter')) {
            case 'type':
                $this->state->eventType = isset(Event::TYPES[$value]) ? $value : '';
                break;
            case 'device':
                $this->state->eventDevice = isset($this->eventDevices($server)[$value]) ? $value : '';
                break;
        }
        $this->updateView('events');
        break;

    case 'searchAssignmentPages':
        if ($kind !== 'player' || $object === null) {
            break;
        }
        $term = mb_substr(trim((string) \http::values('search', '')), 0, 100);
        $html = '';
        $matches = \Systopic\Cms\Queries\PageSearch\PageSearch::byLabel($this->scope, $term, \Systopic\Cms\Tables\Pages\Languages::default());
        foreach (array_slice($matches, 0, 12) as $row) {
            $id = (int) $row->relationId('node');
            if (!isset($this->pages->pages[$id])) {
                continue;
            }
            $html .= \Systopic\Signage\Gui\Field::pageChoice($this->pages->pages[$id],
                \Systopic\Signage\Queries\PageChoice\PageChoice::link($this->scope, $id));
        }
        if ($html === '' && $term !== '') {
            $html = '<p class="tagsHint">No pages match.</p>';
        }
        \client::replaceInner('#assignment-pages-' . (int) $object->id, $html);
        break;

    case 'updatePylonWidth':
        $width = (int) \http::put('width');
        if ($width >= 220) {
            $this->state->treeWidth = min($width, 1200);
        }
        break;

    case 'fold':
        if ($object !== null && in_array($kind, ['hub', 'server'], true)) {
            $folds = $kind === 'hub' ? 'closedHubs' : 'openServers';
            $ids = $this->state->$folds;
            $this->state->$folds = in_array($id, $ids, true)
                ? array_values(array_diff($ids, [$id]))
                : [...$ids, $id];
            $this->redraw();
            \client::trigger(".signageTree button.fold[data-kind='$kind'][data-object_id='$id']:visible", 'focus');
        }
        break;

    case 'openAllFolds':
    case 'closeAllFolds':
        $expand = $this->action === 'openAllFolds';
        $this->state->closedHubs = $expand ? [] : array_map(static fn($hub): int => (int) $hub->id, $devices->hubs);
        $this->state->openServers = $expand
            ? array_map(static fn($server): int => (int) $server->id, $devices->servers())
            : [];
        $this->redraw();
        break;

    case 'addHub':
        $hub = HubOperator::create();
        $this->scope->save($hub);
        $this->select('hub', (int) $hub->id);
        \client::pushState($this->link('hub', (int) $hub->id));
        $this->redraw();
        break;

    case 'linkStandalone':
    case 'revokeStandalone':
        if ($kind !== 'player' || !$object?->server?->standalone || $this->kind !== 'player'
            || $id !== (int)$this->state->id) break;
        try {
            $this->standaloneLink = Standalone::link($object->server, $this->action === 'revokeStandalone');
            Activity::prepare($this->scope);
            $this->scope->save(EventOperator::create('command', $changes[$this->action], $object->server, $object, Signage::userId()));
        } catch (\RuntimeException $error) {
            \message::error($error->getMessage());
        }
        $this->redraw();
        break;

    case 'addStandalone':
    case 'addServer':
        $hubId = (int) \http::dataset('hub_id', 0);
        $hub = $devices->hub($hubId);
        if ($hubId === 0) {
            foreach ($devices->hubs as $existingHub) {
                if ($existingHub->type === $existingHub::LOCAL && $existingHub->endpoint === '') {
                    $hub = $existingHub;
                    break;
                }
            }
            if ($hub === null) {
                $hub = HubOperator::create();
                $hub->name = 'This CMS';
                $this->scope->save($hub);
            }
        }
        if ($hub === null) {
            break;
        }
        $server = ServerOperator::create($hub);
        if ($this->action === 'addStandalone') {
            if ($hub->type !== $hub::LOCAL) break;
            $server->key = 'solo-'.bin2hex(random_bytes(13));
            $server->name = 'Standalone PLAYER '.bin2hex(random_bytes(6));
            $server->autoActivate = true;
            $player = PlayerOperator::create($server);
            $player->name = 'Standalone PLAYER';
            $this->scope->save($server, $player);
            $this->select('player', (int)$player->id);
            \client::pushState($this->link('player', (int)$player->id));
            $this->redraw();
            break;
        }
        $folders = array_map(static fn($existing): string => $existing->folder, $devices->servers());
        for ($i = 2; in_array($server->folder, $folders, true); $i++) {
            $server->name = "New SERVER $i";
        }
        $this->scope->save($server);
        $this->select('server', (int) $server->id);
        \client::pushState($this->link('server', (int) $server->id));
        $this->redraw();
        break;

    case 'createPairingLink':
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices()
            || $kind !== 'server' || $object === null || !Pairing::available($object)) {
            break;
        }
        if (!\Systopic\System\Auth\Approval::change('signage.manage', [
            'change'=>'Create connection link', 'serverName'=>(string) $object->name, 'serverId'=>$id,
        ], [(string) $object->key])) {
            $this->redraw();
            return;
        }
        try {
            $this->pairingLink = Pairing::issue($object, $this->pairingCode);
        } catch (\RuntimeException $error) {
            \message::error(htmlspecialchars($error->getMessage(), ENT_QUOTES));
        }
        $this->redraw();
        break;

    case 'startPlayer':
    case 'confirmPlayer':
        $actor = Signage::userId();
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices() || $actor === null
            || $kind !== 'server' || !$object || $this->server?->id !== $object->id) break;
        try {
            $device = (string) \http::posted('device', '');
            if ($this->action === 'startPlayer') {
                Pairing::start($object, $device);
                Activity::prepare($this->scope);
                $this->scope->save(EventOperator::create('command', 'Request pairing display fluxo-' . $device, $object, null, $actor));
                Push::poke($object);
                \message::info('Request sent. Check the PLAYER display, then refresh the device list.');
                $this->redraw();
                break;
            }
            Pairing::confirm($object, $device, trim((string) \http::posted('code', '')));
            Activity::prepare($this->scope);
            $this->scope->save(EventOperator::create('command', 'Confirm PLAYER fluxo-' . $device, $object, null, $actor));
            Push::poke($object);
            \message::info('Confirmation sent. The SERVER has 40 seconds to collect it. The PLAYER connects automatically. Check for PLAYERS in a minute.');
        } catch (\RuntimeException $error) {
            \message::error('Check the code and try again after the next SERVER report.');
        }
        $this->redraw();
        break;

    case 'discoverPlayers':
        if ($kind !== 'server' || !$object || $this->kind !== 'server' || $id !== (int) $this->state->id
            || Pairing::available($object)) {
            break;
        }
        Push::poke($object);
        $this->redraw();
        break;

    case 'publicationStatus':
    case 'activatePublication':
    case 'retryPublication':
        $server = $kind === 'player' ? $object?->server : ($kind === 'server' ? $object : null);
        if (!$server || !$object || $this->kind !== $kind || (int)$this->state->id !== $id) break;
        if ($this->action !== 'publicationStatus') {
            $state = (new \Systopic\Signage\Gui\ServerState($server))->progress();
            $activate = $this->action === 'activatePublication';
            $version = $state['manual'] ? $server->deliverVersion : $server->activateVersion;
            if (\http::method() !== 'PUT' || !Signage::mayOperateDevices() || !$version
                || (int)$server->id !== (int)\http::dataset('server_id',0)
                || (int)$version->number !== (int)\http::dataset('number',0)
                || !($activate ? $state['canActivate'] : $state['retry'])) {
                \message::error('This publication has changed or cannot be approved. Refresh its status.');
            } else {
                // A retry preserves the original decision even if the default changed.
                $stageOnly = !$activate && $state['manual'];
                $problem = $stageOnly ? ServerOperator::deliver($server, $version, stageOnly: true)
                    : ServerOperator::activate($server, $version);
                if ($problem !== null) {
                    \message::error(htmlspecialchars($problem, ENT_QUOTES));
                } else {
                    Activity::prepare($this->scope);
                    $event = EventOperator::create($stageOnly ? 'deliver' : 'activate',
                        'Requested '.($stageOnly ? 'delivery' : 'activation').' of v'.(int)$version->number, $server, null, Signage::userId());
                    $this->scope->save($server, $event);
                    Push::poke($server);
                    \message::info(\Systopic\Signage\Hub\PublicationApproval::required($server)
                        ? 'Confirm the request with your passkey within two minutes.' : 'Activation queued.');
                }
            }
        }
        if ($server->standalone) Standalone::release($server);
        \client::replaceInner("#publication-$kind-$id > [role=status]", $this->publicationStatus($server, $kind === 'player' ? $object : null));
        break;

    case 'checkStatus':
        if ($kind === 'server' && $object !== null && Pairing::available($object)) {
            \message::info('Still waiting for the SERVER. Check that SERVER Config says Connected, then try again.');
            break;
        }
        $this->redraw();
        break;

    case 'addPlayer':
        $server = $devices->server((int) \http::dataset('server_id', 0));
        if ($server === null) {
            break;
        }
        $player = PlayerOperator::create($server);
        $this->scope->save($player);
        $this->select('player', (int) $player->id);
        \client::pushState($this->link('player', (int) $player->id));
        $this->redraw();
        break;

    case 'saveField':
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices() || $object === null) {
            break;
        }
        $field = (string) \http::dataset('field', '');
        $value = (string) \http::values('value', '');
        if (in_array($field,['server','hub','endpoint','key','type','autoActivate','contentOnly'],true)
            && !\Systopic\System\Auth\Approval::confirmed('signage.manage',['type'=>$kind,'id'=>$id,'field'=>$field,
                'value'=>in_array($field,['key','endpoint'],true)?hash('sha256',$value):$value])) {
            $this->redraw();
            return;
        }
        if (($kind === 'player' && $field === 'server' && $object->server?->standalone)
            || ($kind === 'hub' && $field === 'type' && array_filter($devices->serversOf($object), static fn($s) => $s->standalone))) {
            \message::error('Standalone PLAYERS must stay on the local CMS hub.');
            break;
        }
        $folder = $kind === 'server' ? $object->folder : '';
        $problem = match ($kind) {
            'hub' => HubOperator::assign($object, $field, $value),
            'server' => ServerOperator::assign($object, $field, $value, $this->hubsById()),
            'player' => PlayerOperator::assign($object, $field, $value, $this->serversById(), $this->pages),
        };
        // the name is the folder of its versions: one per server
        if ($problem === null && $kind === 'server' && $object->folder !== $folder) {
            foreach ($devices->servers() as $other) {
                if ((int) $other->id !== (int) $object->id && $other->folder === $object->folder) {
                    $problem = 'SERVER ' . $other->name . ' has this name already.';
                }
            }
        }
        if ($problem !== null) {
            \message::error($problem);
        } else {
            $this->scope->save($object);
            if ($kind === 'server' && $object->folder !== $folder) {
                Builder::renameServer($folder, $object->folder);
            }
            if (($kind === 'server' && $field === 'hub') || ($kind === 'player' && $field === 'server')) {
                $this->revealSelection();
            }
        }
        $this->redraw();
        break;

    case 'saveAssignment':
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices() || $kind !== 'player' || !$object) break;
        $node = (string) \http::posted('value', '');
        if ($node === '' || (string) (int) $node !== $node || !isset($this->pages->pages[(int) $node])) {
            \message::error('Choose a page from the search results.');
            break;
        }
        $problem = PlayerOperator::assign($object, 'node', $node, $this->serversById(), $this->pages);
        if ($problem !== null) {
            \message::error($problem);
            break;
        }
        $this->scope->save($object);
        $this->redraw();
        \message::info('Page assigned. Publish to update the screen.');
        break;

    case 'publish':
    case 'build':
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices()) break;
        $server = $kind === 'server' ? $object : null;
        if ($kind === 'player' && $this->action === 'publish') {
            $server = $object?->server;
            $node = $object?->relationId('node');
            if (!$server || (int)$server->id !== (int)\http::dataset('server_id', 0)
                || !$node || $node !== (int)\http::dataset('node', 0) || !isset($this->pages->pages[$node])) {
                \message::error('The assignment changed. Refresh the PLAYER and check its page before publishing.');
                break;
            }
        }
        if ($server === null) break;
        Publication::run($this->scope, $server, $this->action !== 'build');
        $this->redraw();
        break;

    case 'deliver':
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices()) break;
        $version = $kind === 'server' && $object !== null ? $this->versions->version($object, (int) \http::dataset('number', 0)) : null;
        if ($version === null) {
            break;
        }
        $problem = ServerOperator::deliver($object, $version);
        if ($problem !== null) {
            \message::error($problem);
        } else {
            Activity::prepare($this->scope);
            $event = EventOperator::create('deliver', 'v' . (int) $version->number . ' to fetch', $object, null, Signage::userId());
            $this->scope->save($object, $event);
            \message::info(\Systopic\Signage\Hub\PublicationApproval::required($object) ? 'Delivery requires approval within two minutes. Pending requests are in Profile → Sign-in & Security.' : 'The SERVER fetches v' . (int) $version->number . ' ' . Push::when($object) . '.');
        }
        $this->redraw();
        break;

    case 'consolidate':
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices()) break;
        // the latest version again, every file in its own folder: the older ones can go then
        if ($kind !== 'server' || $object === null) {
            break;
        }
        set_time_limit(0);
        ignore_user_abort(true);
        \http::sessionWriteClose();
        try {
            $version = Builder::forProject($this->scope, (string) \http::$siteUrl)->consolidate($object, Signage::userId());
        } catch (\Throwable $e) {
            \message::error('Consolidate failed: ' . htmlspecialchars($e->getMessage(), ENT_QUOTES));
            $this->redraw();
            break;
        }
        Activity::prepare($this->scope);
        $this->scope->save(EventOperator::create('consolidate', 'v' . (int) $version->number . ': all files in one folder', $object, null, Signage::userId()));
        \message::info('v' . (int) $version->number . ' holds all its files itself (' . \str::formatbytes((int) ($version->size?->value ?? 0)) . '). Deliver it; then the older versions can be removed.');
        $this->redraw();
        break;

    case 'removeVersion':
    case 'removeUnused':
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices()) break;
        // a version goes with the versions whose folders it uses; nothing is left half
        if ($kind !== 'server' || $object === null) {
            break;
        }
        $versions = $this->versions->forServer($object);
        $number = (int) \http::dataset('number', 0);
        if ($this->action === 'removeUnused') {
            $numbers = Cleanup::unused($object, $versions);
            $problem = $numbers === [] ? 'every version is in use' : null;
        } else {
            $option = Cleanup::options($object, $versions)[$number] ?? ['state' => 'gone'];
            $numbers = $option['state'] === 'remove' ? [$number, ...$option['with']] : [];
            $problem = match ($option['state']) {
                'remove' => null,
                'kept' => "v$number is kept ({$option['why']})",
                'used' => "v$number is used by " . implode(', ', array_map(static fn(int $n): string => "v$n", $option['by'])) . '; remove that one',
                default => "v$number is gone",
            };
        }
        try {
            $result = $problem === null ? Cleanup::remove($this->scope, $object, $numbers) : ['removed' => [], 'bytes' => 0];
        } catch (\RuntimeException $error) {
            \message::warning(htmlspecialchars($error->getMessage(), ENT_QUOTES));
            $this->redraw();
            break;
        }
        if ($result['removed'] === []) {
            \message::warning('Nothing removed: ' . ($problem ?? 'every version is in use') . '.');
        } else {
            $list = implode(', ', array_map(static fn(int $n): string => "v$n", $result['removed']));
            Activity::prepare($this->scope);
            $this->scope->save(EventOperator::create('removeVersions', $list . ' removed, ' . \str::formatbytes($result['bytes']) . ' freed', $object, null, Signage::userId()));
            \message::info("$list removed, " . \str::formatbytes($result['bytes']) . ' freed.');
        }
        $this->redraw();
        break;

    case 'activate':
    case 'rollBack':
        if (!Signage::mayOperateDevices() || \http::method() !== 'PUT' || $kind !== 'server' || $object === null) {
            break;
        }
        $versions = $this->versions;
        $versionOf = static fn(int $n): ?Version => $versions->version($object, $n);
        if ($this->action === 'rollBack') {
            $number = (int) \http::dataset('number', 0);
            $known = $number > 0 ? [$number] : array_map(static fn(Version $v): int => (int) $v->number, $versions->forServer($object));
            $target = ServerOperator::rollbackNumber($object, $known);
            $version = $target === null ? null : $versionOf($target);
            $problem = $version === null ? 'No older version is available for this SERVER.' : ServerOperator::activate($object, $version);
        } else {
            $version = $versionOf((int) \http::dataset('number', 0));
            $problem = $version === null ? 'This version does not exist.' : ServerOperator::activate($object, $version);
        }
        if ($problem !== null) {
            \message::error($problem);
        } else {
            Activity::prepare($this->scope);
            $event = EventOperator::create($this->action, 'Switch to v' . (int) $object->activateVersion?->number, $object, null, Signage::userId());
            $this->scope->save($object, $event);
            \message::info(\Systopic\Signage\Hub\PublicationApproval::required($object) ? 'This version requires approval within two minutes. Pending requests are in Profile → Sign-in & Security.' : 'The SERVER switches ' . Push::when($object) . '.');
        }
        $this->redraw();
        break;

    // a command for the server, a player, or all players of a server
    case 'command':
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices()) {
            \message::error('An active CMS administrator session is required for device actions.');
            break;
        }
        $server = match ($kind) {
            'server' => $object,
            'player' => $object?->server,
            default => null,
        };
        if ($server === null) {
            break;
        }
        if ($server->contentOnly) {
            \message::error('Use the site maintenance tools for this device action.');
            break;
        }
        $player = $kind === 'player' ? $object : null;
        if (!\Systopic\System\Auth\Approval::confirmed('signage.command',
            ['server'=>(int)$server->id,'player'=>(int)$player?->id,'command'=>(string)\http::dataset('command','')])) {
            $this->redraw();
            return;
        }
        $command = CommandOperator::create($server, $player, (string) \http::dataset('command', ''), Signage::userId());
        if (is_string($command)) {
            \message::error($command);
        } else {
            Activity::prepare($this->scope);
            $target = $player?->name ?? (isset($command::PLAYER[(string) $command->command]) ? 'all PLAYERS' : '');
            $event = EventOperator::create('command', $command->label . ($target !== '' ? " ($target)" : ''), $server, $player, Signage::userId());
            $this->scope->save($command, $event);
            \message::info($command->label . ': the SERVER gets it ' . Push::when($server) . '.');
        }
        $this->redraw();
        break;

    // a DEV server: start its daemon here, without a console; else say how to start it by hand
    case 'startDev':
        if (\http::method() !== 'PUT' || !Signage::mayOperateDevices()) {
            \message::error('An active CMS administrator session is required for device actions.');
            break;
        }
        if ($kind !== 'server' || $object === null || !DevServer::emulated($object)) {
            break;
        }
        $manual = static fn(string $why): string => htmlspecialchars($why, ENT_QUOTES)
            . '<br>Start it in a console instead (Ctrl+C stops it there):<pre class="signageCode">'
            . htmlspecialchars(DevServer::command($object), ENT_QUOTES) . '</pre>';
        if (DevServer::running($object, true) === true) {
            \message::info('The DEV SERVER runs already.');
        } elseif (($problem = DevServer::start($object)) !== null) {
            \message::warning($manual($problem));
        } else {
            // it checks Centrifugo and listens within a second or two
            $running = null;
            for ($i = 0; $i < 16 && $running !== true; $i++) {
                usleep(500000);
                $running = DevServer::running($object, true);
            }
            if ($running === true) {
                Activity::prepare($this->scope);
                $this->scope->save(EventOperator::create('command', 'Started the DEV SERVER', $object, null, Signage::userId()));
                \message::info('The DEV SERVER runs.');
            } elseif ($running === null) {
                \message::info('Launched; without relay the CMS cannot see whether it runs. Its output: ' . DevServer::logFile($object));
            } else {
                $tail = DevServer::logTail($object);
                \message::warning($manual('It did not come up within 8 s.' . ($tail !== '' ? "\nIts output (" . DevServer::logFile($object) . "):\n" . $tail : '')));
            }
        }
        $this->redraw();
        break;

    case 'addManagedPlayer':
    case 'addUnknownPlayer':
        $server = $devices->server((int) \http::dataset('server_id', 0));
        $key = (string) \http::dataset('key', '');
        if ($server === null) {
            break;
        }
        $candidate = ManagedPlayers::candidates($server)[$key] ?? null;
        $managed = $this->action === 'addManagedPlayer';
        $reported = !$server->contentOnly && preg_match('~^[A-Za-z0-9_-]{4,32}$~D', $key) === 1
            && in_array($key, (array) ($server->reported['unknown'] ?? []), true);
        if ($managed ? $candidate === null : !$reported) {
            \message::error('This SERVER has not recently reported that PLAYER.');
            $this->redraw();
            break;
        }
        foreach ($devices->players() as $existing) {
            if ((string) $existing->key === $key) {
                \message::error('A PLAYER with this key exists: ' . $existing->name . '.');
                $this->redraw();
                break 2;
            }
        }
        $player = PlayerOperator::create($server);
        $player->key = $key;
        if ($managed) {
            $player->name = $candidate['name'];
        }
        $this->scope->save($player);
        \message::info('PLAYER added. Open it to choose a page.');
        $this->select('server', (int) $server->id);
        $this->redraw();
        break;

    case 'remove':
        if ($object === null) {
            break;
        }
        $below = match ($kind) {
            'hub' => $devices->serversOf($object),
            'server' => $devices->playersOf($object),
            default => [],
        };
        if ($below !== []) {
            \message::error($kind === 'hub' ? 'Remove the SERVERS of this hub first.' : 'Remove the PLAYERS of this SERVER first.');
            $this->redraw();
            break;
        }
        $parent = match ($kind) {
            'server' => ['hub', $object->relationId('hub')],
            'player' => ['server', $object->relationId('server')],
            default => ['', 0],
        };
        if ($kind === 'player' && $object->server?->standalone) {
            $target = $object->server;
            $parent = ['hub', $target->relationId('hub')];
            Standalone::link($target, true);
            $this->scope->remove($object, $target);
        } else {
            $this->scope->remove($object);
        }
        $this->select($parent[0], (int) $parent[1]);
        \client::pushState($this->link($parent[0], (int) $parent[1]));
        $this->redraw();
        break;
}
