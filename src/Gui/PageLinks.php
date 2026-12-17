<?php
declare(strict_types=1);

namespace Systopic\Signage\Gui;

use Systopic\Db\Scope;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\System\Auth\Session;

/** Direct assignments only. Descendants and links in an export are not assignments. */
final class PageLinks
{
    /** @return array<int,array<int,list<Player>>> node, then server */
    public static function index(Scope $scope): array
    {
        if (!Session::hasOneRole('cmsAdmin', 'cmsEditor')) return [];
        return $scope->objectFor(self::class, 'pages', static fn() => self::group(Devices::of($scope)));
    }

    /** The source of the last edit within a directly assigned screen. */
    public static function latestEdit(Scope $scope, int $node): ?int
    {
        if (empty(self::index($scope)[$node])) return null;
        return PageChoice::of($scope)->pages[$node]['modifiedNode'] ?? null;
    }

    public static function group(Devices $devices): array
    {
        $index = [];
        foreach ($devices->servers() as $server) {
            foreach ($devices->playersOf($server) as $player) {
                if ($node = $player->relationId('node')) {
                    $index[$node][(int) $server->id][] = $player;
                }
            }
        }
        return $index;
    }

    public static function icon(array $groups): string
    {
        $names = [];
        foreach ($groups as $players) {
            foreach ($players as $player) $names[] = $player->name;
        }
        $title = htmlspecialchars('Signage · ' . implode(', ', $names), ENT_QUOTES);
        return "<i class='cmsIcon cmsIcon-monitor-play pagePlayer' role='img' title='$title' aria-label='$title'></i>";
    }

    /** Snapshot of the last report. A newly assigned page may not be in the active release. */
    private static function reports(array $groups): array
    {
        $rows = [];
        foreach ($groups as $players) {
            $server = $players[0]->server;
            $active = (int) ($server->reported['active'] ?? 0);
            $version = $server->activeVersion;
            $published = $version && (int) $version->number === $active
                ? Publication::players($server, $version) : [];
            foreach ($players as $player) {
                $node = $published[$player->key]['node'] ?? null;
                $rows[(int) $player->id] = self::status($player, $active, $node === null ? null : (int) $node);
            }
        }
        return $rows;
    }

    public static function header(array $groups): string
    {
        if (!$groups) return '';
        $reports = self::reports($groups);
        $total = count($reports);
        $playing = count(array_filter($reports, static fn($status) => str_starts_with($status, 'Playing v')));
        $unique = array_unique($reports);
        $label = count($unique) === 1 ? reset($unique) : "$playing/$total playing";
        $label = match ($label) {
            'Never seen' => 'No report yet',
            'Assignment not confirmed', 'Online · playback unconfirmed' => 'Not confirmed',
            default => $label,
        };
        $tone = match (true) {
            $playing === $total => 'ok',
            in_array('Offline', $reports, true), in_array('Playback error', $reports, true) => 'error',
            default => 'pending',
        };
        $title = htmlspecialchars("Signage · $label · $total " . ($total === 1 ? 'player' : 'players')
            . ' · View latest reports', ENT_QUOTES);
        return '<button type="button" class="pageSignage" data-tone="' . $tone . '" data-on_click="sidebar/showSignage"'
            . ' title="' . $title . '" aria-label="' . $title . '"><i class="cmsIcon cmsIcon-monitor-play" aria-hidden="true"></i>'
            . '<span>Signage · ' . htmlspecialchars($label, ENT_QUOTES) . '</span></button>';
    }

    public static function sidebar(array $groups, int $node, bool $editable): void
    {
        if (!$groups) return;
        $reports = self::reports($groups);
        $admin = Publication::allowed();
        $e = static fn($s) => htmlspecialchars((string) $s, ENT_QUOTES);
        include __DIR__ . '/pageLinks.tpl.php';
    }

    private static function status(Player $player, int $active, ?int $publishedNode): string
    {
        $report = $player->reported;
        return match (true) {
            $player->lastSeen === null => 'Never seen',
            !Intake::playerOnline($player) => 'Offline',
            !empty($report['error']) => 'Playback error',
            ($report['screen'] ?? '') === 'off' => 'Screen off',
            !$active => 'Awaiting release',
            $publishedNode !== $player->relationId('node') => 'Assignment not confirmed',
            Intake::confirms($player, $active) => "Playing v$active",
            default => 'Online · playback unconfirmed',
        };
    }
}
