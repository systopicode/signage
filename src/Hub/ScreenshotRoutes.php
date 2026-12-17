<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

/** Links to authenticated playback capture on the site server. */
final class ScreenshotRoutes
{
    public static function validate(mixed $routes): ?array
    {
        if (!is_array($routes) || !is_string($routes['server'] ?? null)
            || preg_match('~^[0-9]{4}$~D', $routes['server']) !== 1
            || !is_array($routes['players'] ?? null)) {
            return null;
        }
        $players = [];
        foreach (array_slice($routes['players'], 0, 32, true) as $key => $number) {
            if (is_string($key) && preg_match('~^[0-9a-f]{64}$~D', $key) === 1
                && is_string($number) && preg_match('~^[0-9]{4}$~D', $number) === 1) {
                $players[$key] = $number;
            }
        }
        return ['server' => $routes['server'], 'players' => $players];
    }

    public static function forPlayer(Player $player): ?string
    {
        $server = $player->server;
        $seen = $server?->lastSeen;
        if ($seen === null || !$server->contentOnly || time() - $seen->getTimestamp() > Intake::ONLINE_SECONDS) {
            return null;
        }
        $routes = self::validate($server->reported['screenshotRoutes'] ?? null);
        $number = $routes['players'][hash('sha256', (string) $player->key)] ?? null;
        if ($number === null) {
            return null;
        }
        $version = $server->reported['softwareVersion'] ?? null;
        $legacy = is_string($version) && version_compare($version, '0.1.80', '<');
        if (($player->reported['softwarePackage'] ?? null) === 'DEB'
            && ($legacy || version_compare((string) ($player->reported['softwareVersion'] ?? '0'), '0.1.25', '<'))) {
            return null;
        }
        // Keep Android links working while the site is still awaiting its SERVER update.
        $path = $legacy ? "/config/$number/" : "/$number/config/";
        return "https://fluxo-{$routes['server']}.local{$path}#screenshot";
    }

    public static function applianceOrigin(?Server $server): ?string
    {
        $routes = self::validate($server?->reported['screenshotRoutes'] ?? null);
        return $routes === null ? null : "https://fluxo-{$routes['server']}.local";
    }
}
