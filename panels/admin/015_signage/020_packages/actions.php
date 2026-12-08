<?php

/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Packages\Panel $this */

use Systopic\Signage\Export\Builder;
use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Tables\Packages\Operator as PackageOperator;
use Systopic\Signage\Tables\Events\Operator as EventOperator;
use Systopic\Signage\Tables\Servers\Operator as ServerOperator;

$package = $this->packages->package((int) \http::dataset('package_id', 0));

switch ($this->action) {
    case 'addPackage':
        $package = PackageOperator::create();
        $this->scope->save($package);
        $this->state->id = (int) $package->id;
        $this->redraw();
        break;

    case 'saveField':
        if ($package === null) {
            break;
        }
        $problem = PackageOperator::assign($package, (string) \http::dataset('field', ''), (string) \http::values('value', ''), $this->pages);
        if ($problem !== null) {
            \message::error($problem);
        } else {
            $this->scope->save($package);
        }
        $this->redraw();
        break;

    case 'build':
        if ($package === null) {
            break;
        }
        // a first build copies all media and makes missing image formats
        set_time_limit(0);
        ignore_user_abort(true);
        \http::sessionWriteClose();
        $builder = Builder::forProject($this->scope, (string) \http::$siteUrl);
        $notesOf = static fn(Builder $b): string => implode('<br>', array_map(static fn(string $n): string => htmlspecialchars($n, ENT_QUOTES), $b->notes));
        try {
            $version = $builder->build($package, $this->userId());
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
        $version = $package === null ? null : $this->packages->version($package, (int) \http::dataset('number', 0));
        if ($version === null) {
            break;
        }
        $servers = $this->devices->serversWithPackage((int) $package->id);
        Activity::prepare($this->scope);
        $events = [];
        foreach ($servers as $server) {
            ServerOperator::deliver($server, $version);
            $events[] = EventOperator::create('deliver', 'v' . (int) $version->number . ' to fetch', $server, null, $this->userId());
        }
        $this->scope->save(...$servers, ...$events);
        \message::info('v' . (int) $version->number . ' goes to ' . count($servers) . ' server(s) at their next report (within ' . \Systopic\Signage\Hub\Endpoint::POLL . ' s).');
        $this->redraw();
        break;

    case 'remove':
        if ($package === null) {
            break;
        }
        if ($this->devices->serversWithPackage((int) $package->id) !== []) {
            \message::error('Servers play this package. Choose another package for them first.');
            $this->redraw();
            break;
        }
        $this->scope->remove(...$this->packages->versionsOf($package), ...[$package]);
        $this->state->id = 0;
        $this->redraw();
        break;
}
