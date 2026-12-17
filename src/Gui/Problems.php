<?php

declare(strict_types=1);

namespace Systopic\Signage\Gui;

use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

/**
 * What needs a look, for the Overview and the dashboard: servers offline or
 * with an error, servers behind their latest version, players offline,
 * kiosk browsers with a key that is no player yet.
 */
final class Problems
{
    /** @var list<array{level: string, server: Server, player: ?Player, text: string}> errors first */
    public array $list = [];

    public int $servers = 0;
    public int $serversOnline = 0;
    public int $players = 0;
    public int $playersOnline = 0;
    public int $assigned = 0;
    public int $confirmed = 0;
    public ?\DateTimeImmutable $lastReport = null;

    public static function of(Devices $devices, Versions $versions, ?int $now = null): self
    {
        $now ??= time();
        $online = static fn(?\DateTimeImmutable $seen): bool => $seen !== null && $now - $seen->getTimestamp() <= Intake::ONLINE_SECONDS;
        $out = new self();
        $known = array_map(static fn(Player $p): string => (string) $p->key, $devices->players());
        foreach ($devices->servers() as $server) {
            if (!$server->standalone) $out->servers++;
            if ($server->lastSeen !== null && ($out->lastReport === null || $server->lastSeen > $out->lastReport)) {
                $out->lastReport = $server->lastSeen;
            }
            $players = $devices->playersOf($server);
            $out->players += count($players);
            // a DEV server: whether its daemon runs now (relay), not two minutes later
            $dev = $server->standalone ? null : DevServer::status($server);
            $up = $dev !== null ? $dev[0] === 'is-online' : $online($server->lastSeen);
            if (!$up && !$server->standalone) {
                $out->add('error', $server, null, $dev !== null ? $dev[1] : ($server->lastSeen === null ? 'Has never reported' : 'Offline since ' . Activity::when($server->lastSeen)));
            } elseif (!$server->standalone) {
                $out->serversOnline++;
                $out->readings($server);
            }
            $reported = $server->reported;
            if (($reported['integrity'] ?? '') === 'changed') {
                $out->add('error', $server, null, 'SERVER software change detected');
            }
            $error = trim((string) ($reported['error'] ?? ''));
            if ($error !== '') {
                $out->add('error', $server, null, $error);
            }
            $latest = $versions->latest($server);
            $active = (int) ($reported['active'] ?? 0);
            $recipient = $server->standalone ? ($players[0] ?? null) : null;
            if ($latest === null) {
                $out->add('warning', $server, $recipient, 'No version built yet');
            } elseif ($active !== (int) $latest->number) {
                $out->add('warning', $server, $recipient, ($active > 0 ? "Plays v$active" : 'Plays nothing yet') . ', the latest is v' . (int) $latest->number);
            }
            foreach ($players as $player) {
                $onlinePlayer = $up && Intake::playerOnline($player, $now);
                if ($onlinePlayer) {
                    $out->playersOnline++;
                    $out->readings($server, $player);
                } elseif ($up || $server->standalone) {
                    // a server offline says nothing about its players
                    $out->add('warning', $server, $player, $player->lastSeen === null ? 'Has never been online' : 'Offline since ' . Activity::when($player->lastSeen));
                }
                $playback = $player->reported;
                if (($playback['integrity'] ?? '') === 'changed') {
                    $out->add('error', $server, $player, 'PLAYER software change detected');
                }
                if (!empty($playback['error'])) {
                    $out->add('warning', $server, $player, 'Script error: ' . $playback['error']);
                }
                if ($player->relationId('node') !== null) {
                    $out->assigned++;
                    if ($onlinePlayer && Intake::confirms($player, $active, $now)) {
                        $out->confirmed++;
                    } elseif ($onlinePlayer && $active > 0 && empty($playback['error'])) {
                        $out->add('warning', $server, $player, ($playback['screen'] ?? '') === 'off'
                            ? 'Screen off' : "Playback of v$active not confirmed");
                    }
                }
            }
            $unknown = array_diff(array_filter((array) ($reported['unknown'] ?? []), 'is_string'), $known);
            if ($up && $unknown !== []) {
                $out->add('warning', $server, null, count($unknown) . ' new PLAYER' . (count($unknown) === 1 ? '' : 'S') . ' to add');
            }
        }
        usort($out->list, static fn(array $a, array $b): int => ($a['level'] === 'error' ? 0 : 1) <=> ($b['level'] === 'error' ? 0 : 1));
        return $out;
    }

    private function readings(Server $server, ?Player $player = null): void
    {
        $data = DeviceMetrics::validated(($player ?? $server)->reported);
        $alerts = [];
        foreach (DeviceMetrics::levels($data) as $key => $level) {
            if ($level === 'success') continue;
            $alerts[$level][] = match ($key) {
                'temperatureC' => 'CPU '.$data['temperatureC'].' °C',
                'memory' => 'Low RAM ('.$data['overview']['memory'].' available)',
                'disk' => 'Storage '.round(100 * $data['disk']['free'] / $data['disk']['total'], 1).'% free',
            };
        }
        foreach ($alerts as $level => $items) {
            $this->add($level, $server, $player, ($level === 'error' ? 'Critical' : 'Warning').' · '.implode(' · ', $items));
        }
    }

    private function add(string $level, Server $server, ?Player $player, string $text): void
    {
        $this->list[] = ['level' => $level, 'server' => $server, 'player' => $player, 'text' => $text];
    }
}
