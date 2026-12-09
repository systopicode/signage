<?php

/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Queries\Packages\Packages;
use Systopic\Signage\Tables\Commands\Operator as CommandOperator;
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

switch ($this->action) {
    case 'addHub':
        $hub = HubOperator::create();
        $this->scope->save($hub);
        $this->select('hub', (int) $hub->id);
        $this->redraw();
        break;

    case 'addServer':
        $hub = $devices->hub((int) \http::dataset('hub_id', 0));
        if ($hub === null) {
            break;
        }
        $server = ServerOperator::create($hub);
        $this->scope->save($server);
        $this->select('server', (int) $server->id);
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
        $this->redraw();
        break;

    case 'saveField':
        if ($object === null) {
            break;
        }
        $field = (string) \http::dataset('field', '');
        $value = (string) \http::values('value', '');
        $problem = match ($kind) {
            'hub' => HubOperator::assign($object, $field, $value),
            'server' => ServerOperator::assign($object, $field, $value, $this->hubsById(), $this->packagesById()),
            'player' => PlayerOperator::assign($object, $field, $value, $this->serversById(), $this->pages, $this->sourceOf($object->server)),
        };
        if ($problem !== null) {
            \message::error($problem);
        } else {
            $this->scope->save($object);
        }
        $this->redraw();
        break;

    case 'activate':
    case 'rollBack':
        if ($kind !== 'server' || $object === null || $object->package === null) {
            break;
        }
        $packages = Packages::of($this->scope);
        $versionOf = static fn(int $n): ?Version => $packages->version($object->package, $n);
        if ($this->action === 'rollBack') {
            $problem = ServerOperator::rollBack($object, $versionOf);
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
            \message::info('The server switches at its next report (within ' . \Systopic\Signage\Hub\Endpoint::POLL . ' s).');
        }
        $this->redraw();
        break;

    // a command for the server, a player, or all players of a server
    case 'command':
        $server = match ($kind) {
            'server' => $object,
            'player' => $object?->server,
            default => null,
        };
        if ($server === null) {
            break;
        }
        $player = $kind === 'player' ? $object : null;
        $command = CommandOperator::create($server, $player, (string) \http::dataset('command', ''), Signage::userId());
        if (is_string($command)) {
            \message::error($command);
        } else {
            Activity::prepare($this->scope);
            $target = $player?->name ?? (isset($command::PLAYER[(string) $command->command]) ? 'all players' : '');
            $event = EventOperator::create('command', $command->label . ($target !== '' ? " ($target)" : ''), $server, $player, Signage::userId());
            $this->scope->save($command, $event);
            \message::info($command->label . ': the server gets it at its next report (within ' . \Systopic\Signage\Hub\Endpoint::POLL . ' s).');
        }
        $this->redraw();
        break;

    // a key that said hello to the server but is no player in the CMS yet
    case 'addUnknownPlayer':
        $server = $devices->server((int) \http::dataset('server_id', 0));
        $key = (string) \http::dataset('key', '');
        if ($server === null) {
            break;
        }
        if (!preg_match('~^[A-Za-z0-9_-]{4,64}$~', $key)) {
            \message::error('This key cannot be used: 4 to 64 letters, digits, - or _.');
            $this->redraw();
            break;
        }
        foreach ($devices->players() as $existing) {
            if ((string) $existing->key === $key) {
                \message::error('A player with this key exists: ' . $existing->name . '.');
                $this->redraw();
                break 2;
            }
        }
        $player = PlayerOperator::create($server);
        $player->key = $key;
        $this->scope->save($player);
        \message::info('Give it a page. It shows the page once a new version of the package is built and delivered.');
        $this->select('player', (int) $player->id);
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
            \message::error($kind === 'hub' ? 'Remove the servers of this hub first.' : 'Remove the players of this server first.');
            $this->redraw();
            break;
        }
        $parent = match ($kind) {
            'server' => ['hub', $object->relationId('hub')],
            'player' => ['server', $object->relationId('server')],
            default => ['', 0],
        };
        $this->scope->remove($object);
        $this->select($parent[0], (int) $parent[1]);
        $this->redraw();
        break;
}
