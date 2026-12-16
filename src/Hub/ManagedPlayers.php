<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

use Systopic\Signage\Tables\Servers\Model as Server;

/** Candidates from the reporting appliance's verified Player LAN. */
final class ManagedPlayers
{
    /** @return list<string> Unverified DHCP labels must never become player keys. */
    public static function hints(mixed $labels): array
    {
        $labels = array_slice(is_array($labels) ? $labels : [], 0, 32);
        return array_values(array_unique(array_filter($labels,
            static fn($label): bool => is_string($label) && preg_match('~^fluxo-[0-9]{4}$~D', $label) === 1
        )));
    }

    /** @return array<string, array{id: string, name: string}> */
    public static function validated(mixed $players): array
    {
        $valid = [];
        foreach (array_slice(is_array($players) ? $players : [], 0, 32, true) as $key => $player) {
            if (!is_string($key) || preg_match('~^fx-[0-9a-f]{28}$~D', $key) !== 1 || !is_array($player)) {
                continue;
            }
            $id = $player['id'] ?? '';
            $id = is_string($id) && preg_match('~^[0-9]{4}$~D', $id) === 1 ? $id : '';
            $name = $player['name'] ?? '';
            $name = is_string($name) ? trim(mb_substr($name, 0, 80)) : '';
            $valid[$key] = ['id' => $id, 'name' => $name !== '' ? $name : ($id !== '' ? "fluxo-$id" : 'New player')];
        }
        return $valid;
    }

    /** @return array<string, array{id: string, name: string}> */
    public static function candidates(Server $server): array
    {
        $seen = $server->lastSeen;
        if (!$server->contentOnly || $seen === null || time() - $seen->getTimestamp() > Intake::ONLINE_SECONDS) {
            return [];
        }
        return self::validated($server->reported['managedPlayers'] ?? null);
    }
}
