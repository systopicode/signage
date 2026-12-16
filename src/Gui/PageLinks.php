<?php
declare(strict_types=1);

namespace Systopic\Signage\Gui;

use Systopic\Db\Scope;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Queries\Devices\Devices;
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
        return "<i class='cmsIcon cmsIcon-desktop pagePlayer' role='img' title='$title' aria-label='$title'></i>";
    }

    public static function sidebar(array $groups, int $node, bool $editable): void
    {
        if (!$groups) return;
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
            $publishedNode !== $player->relationId('node') => 'Assignment not confirmed',
            Intake::confirms($player, $active) => "Playing v$active",
            default => 'Online · playback unconfirmed',
        };
    }
}
