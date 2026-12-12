<?php

/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Cleanup;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Hub\Push;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Queries\Activity\Activity;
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
                    $problem = 'Server ' . $other->name . ' has this name already.';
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
        }
        $this->redraw();
        break;

    case 'build':
        if ($kind !== 'server' || $object === null) {
            break;
        }
        // a first build copies all media and makes missing image formats
        set_time_limit(0);
        ignore_user_abort(true);
        \http::sessionWriteClose();
        $builder = Builder::forProject($this->scope, (string) \http::$siteUrl);
        $notesOf = static fn(Builder $b): string => implode('<br>', array_map(static fn(string $n): string => htmlspecialchars($n, ENT_QUOTES), $b->notes));
        try {
            $version = $builder->build($object, Signage::userId());
        } catch (\Throwable $e) {
            $notes = $notesOf($builder);
            \message::error('Build failed: ' . htmlspecialchars($e->getMessage(), ENT_QUOTES) . ($notes !== '' ? "<br>$notes" : ''));
            $this->redraw();
            break;
        }
        $notes = $notesOf($builder);
        if ($version === null) {
            \message::info($notes !== '' ? $notes : 'Nothing changed.');
        } else {
            $summary = 'v' . (int) $version->number . ' built: ' . (int) $version->files . ' files, ' . \str::formatbytes((int) ($version->size?->value ?? 0)) . '.';
            $notes === '' ? \message::info($summary) : \message::warning($summary . '<br>' . $notes);
        }
        $this->redraw();
        break;

    case 'deliver':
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
            \message::info('The server fetches v' . (int) $version->number . ' ' . Push::when($object) . '.');
        }
        $this->redraw();
        break;

    case 'consolidate':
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
        if ($kind !== 'server' || $object === null) {
            break;
        }
        $versions = $this->versions;
        $versionOf = static fn(int $n): ?Version => $versions->version($object, $n);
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
            \message::info('The server switches ' . Push::when($object) . '.');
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
        if ($server->contentOnly) {
            \message::error('Use the site maintenance tools for this device action.');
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
            \message::info($command->label . ': the server gets it ' . Push::when($server) . '.');
        }
        $this->redraw();
        break;

    // a DEV server: start its daemon here, without a console; else say how to start it by hand
    case 'startDev':
        if ($kind !== 'server' || $object === null || !DevServer::emulated($object)) {
            break;
        }
        $manual = static fn(string $why): string => htmlspecialchars($why, ENT_QUOTES)
            . '<br>Start it in a console instead (Ctrl+C stops it there):<pre class="signageCode">'
            . htmlspecialchars(DevServer::command($object), ENT_QUOTES) . '</pre>';
        if (DevServer::running($object, true) === true) {
            \message::info('The DEV server runs already.');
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
                $this->scope->save(EventOperator::create('command', 'Started the DEV server', $object, null, Signage::userId()));
                \message::info('The DEV server runs.');
            } elseif ($running === null) {
                \message::info('Launched; without relay the CMS cannot see whether it runs. Its output: ' . DevServer::logFile($object));
            } else {
                $tail = DevServer::logTail($object);
                \message::warning($manual('It did not come up within 8 s.' . ($tail !== '' ? "\nIts output (" . DevServer::logFile($object) . "):\n" . $tail : '')));
            }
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
        \message::info('Give it a page. It shows the page once a new version of the server is built and delivered.');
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
