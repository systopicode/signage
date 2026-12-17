<?php

declare(strict_types=1);

namespace Systopic\Signage\Gui;

use Systopic\Db\Scope;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Events\Operator as EventOperator;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Servers\Operator as ServerOperator;
use Systopic\Signage\Tables\Versions\Model as Version;
use Systopic\System\Auth\Session;

/** Pages and Devices publish through the same export and activation checks. */
final class Publication
{
    public const NOTICE = 'Publishing includes all assigned pages for all PLAYERS on this SERVER.';

    /** The passkey review already confirms the target and version. */
    public static function buttonAction(Server $server, string $action): string
    {
        if (\Systopic\Signage\Hub\PublicationApproval::required($server)) {
            return 'data-on_click="' . htmlspecialchars($action, ENT_QUOTES) . '"';
        }
        return 'data-on_click="userConfirm" data-action="' . htmlspecialchars($action, ENT_QUOTES)
            . '" data-confirm="Publish all assigned pages for all PLAYERS on ' . htmlspecialchars((string)$server->name, ENT_QUOTES) . '?"';
    }

    public static function allowed(): bool
    {
        return Session::id() !== null && Session::active() && Session::hasRole('cmsAdmin');
    }

    public static function players(Server $server, Version $version): array
    {
        return (array) (self::structure($server, $version)['players'] ?? []);
    }

    public static function structure(Server $server, Version $version): array
    {
        $manifest = Builder::manifestOf($server, (int) $version->number);
        $file = $manifest === null ? null : Builder::fileOf($server, $manifest, 'structure.json');
        $structure = $file !== null && is_file($file) ? json_decode((string) file_get_contents($file), true) : null;
        return is_array($structure) ? $structure : [];
    }

    /** Compare against the version the SERVER actually activated. A pending build is not a baseline.
     * @param list<\Systopic\Signage\Tables\Players\Model> $players
     * @return array<int,array> changed pages keyed by node, including shared pages only once */
    public static function changedPages(array $players, PageChoice $pages, array $active, ?\DateTimeImmutable $built): array
    {
        $changed = $current = $previous = [];
        foreach ($players as $player) {
            $root = (int) $player->relationId('node');
            $old = $active['players'][(string)$player->key] ?? [];
            $same = $root === (int) ($old['node'] ?? 0);
            if ($root && !$same && isset($pages->pages[$root])) {
                $changed[$root] = $pages->pages[$root] + ['reason'=>'New assignment'];
            }
            if ($root) {
                foreach ($pages->pages as $id => $page) {
                    if ($pages->isWithin($id, $root)) $current[$id] = true;
                }
            }
            foreach ($old['pages'] ?? [] as $id) {
                $previous[$id] = true;
                if ($same && $player->reach === $player::REACH_LINKS && isset($pages->pages[$id])) $current[$id] = true;
            }
        }
        $cutoff = $built?->format('Y-m-d H:i:s');
        foreach ($current as $id => $_) {
            $page = $pages->pages[$id];
            $old = $active['pages'][$id] ?? null;
            $saved = $page['saved'] ?? null;
            // Releases built before per-page dates were stored have only the build date.
            if (!$old || (int)($old['parent'] ?? 0) !== $page['parent']
                || (array_key_exists('saved', $old) ? $old['saved'] !== $saved : $saved > $cutoff)) {
                $changed[$id] ??= $page + ['reason' => $old ? 'Edited' : 'New page'];
            }
        }
        foreach (array_diff_key($previous, $current) as $id => $_) {
            $old = $active['pages'][$id] ?? [];
            $changed[$id] = ['label'=>($old['title'] ?? '') ?: ($old['url'] ?? '#'.$id), 'reason'=>'Removed'];
        }
        return $changed;
    }

    public static function run(Scope $scope, Server $server, bool $publish): void
    {
        if (!self::allowed()) return;
        $actor = Session::current()?->id;
        $devices = Devices::of($scope);
        // A first build copies all media and makes missing image formats.
        set_time_limit(0);
        ignore_user_abort(true);
        \http::sessionWriteClose();
        $queue = $publish ? static function (Version $version) use ($server, $devices, $scope, $actor): void {
            $exported = self::players($server, $version);
            foreach ($devices->playersOf($server) as $player) {
                $node = $player->relationId('node');
                if ($node !== null && (int) ($exported[(string) $player->key]['node'] ?? 0) !== $node) {
                    throw new \RuntimeException('The assigned page for ' . $player->name
                        . ' could not be exported. Check its publishing status in Pages.');
                }
            }
            $number = (int) $version->number;
            $active = (int) ($server->reported['active'] ?? 0);
            $requested = (int) ($server->activateVersion?->number ?? 0);
            if ($active === $number && ($requested === 0 || $requested === $number)) {
                \message::info($server->standalone ? "v$number is already active." : "The current content is already active on the SERVER (v$number).");
                return;
            }
            if ($server->autoActivate && $requested === $number && !\Systopic\Signage\Hub\PublicationApproval::required($server)) {
                \message::info("v$number is already queued. The SERVER checks and activates it when ready.");
                return;
            }
            $problem = ServerOperator::deliver($server, $version);
            if ($problem !== null) {
                throw new \RuntimeException($problem);
            }
            Activity::prepare($scope);
            $play = $server->autoActivate;
            $event = EventOperator::create($play ? 'activate' : 'deliver',
                $play ? "Requested activation of v$number" : "Requested delivery of v$number for manual activation",
                $server, null, $actor);
            $scope->save($server, $event);
            if (\Systopic\Signage\Hub\PublicationApproval::required($server)) {
                \message::info($play ? "Confirm v$number with your passkey within two minutes to publish to all assigned screens."
                    : "Confirm delivery of v$number with your passkey. Select Activate after the SERVER verifies it.");
                return;
            }
            \message::info($play ? "v$number is queued. The SERVER checks and activates it when ready."
                : "v$number is queued. Select Activate after the SERVER verifies it.");
        } : null;
        $builder = Builder::forProject($scope, (string) \http::$siteUrl);
        $notesOf = static fn(Builder $b): string => implode('<br>', array_map(static fn(string $n): string => htmlspecialchars($n, ENT_QUOTES), $b->notes));
        try {
            $version = $builder->build($server, $actor, $queue);
        } catch (\Throwable $e) {
            $notes = $notesOf($builder);
            \message::error(($publish ? 'Publish failed: ' : 'Build failed: ') . htmlspecialchars($e->getMessage(), ENT_QUOTES) . ($notes !== '' ? "<br>$notes" : ''));
            return;
        }
        $notes = $notesOf($builder);
        if ($publish) {
            if ($notes !== '' && $version !== null) {
                \message::warning($notes);
            }
        } elseif ($version === null) {
            \message::info($notes !== '' ? $notes : 'Nothing changed.');
        } else {
            $summary = 'v' . (int) $version->number . ' built: ' . (int) $version->files . ' files, ' . \str::formatbytes((int) ($version->size?->value ?? 0)) . '.';
            $notes === '' ? \message::info($summary) : \message::warning($summary . '<br>' . $notes);
        }
    }
}
