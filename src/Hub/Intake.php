<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

use DateTimeImmutable;
use Systopic\Db\Schema\Schema;
use Systopic\Db\Scope;
use Systopic\Db\TableRow;
use Systopic\Db\Type\Text;
use Systopic\Signage\Tables\Commands\Model as Command;
use Systopic\Signage\Tables\Commands\Operator as CommandOperator;
use Systopic\Signage\Tables\Events\Operator as EventOperator;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Servers\Operator as ServerOperator;
use Systopic\Signage\Tables\Versions\Model as Version;

/**
 * Takes a report of an agent in (hub protocol v1): the server and its
 * players get what it says, confirmed commands are settled, and what
 * changed since the report before becomes an event.
 *
 * An agent reports every few seconds, mostly the same. Only a report that
 * changes what the CMS shows is saved: a commit tells every window that
 * shows devices to render again (systopic/relay). A device that was merely
 * seen again gets the time of its last report, written past the ORM (seen()).
 */
final class Intake
{
    /** A device counts as online this long after its last report. */
    public const ONLINE_SECONDS = 120;

    /**
     * @param array<string, mixed> $report
     * @param callable(int): ?Version $versionOf
     * @param list<Player> $players the players of the server
     * @param list<Command> $open its commands not confirmed yet
     * @return array{save: list<TableRow>, seen: list<Server|Player>} what is to be saved, and the devices only seen again (seen())
     */
    public static function take(Server $server, array $report, callable $versionOf, array $players, array $open, DateTimeImmutable $now): array
    {
        $before = $server->reported;
        $lastSeen = $server->lastSeen;
        // Keep the last ID of an absent PLAYER for display only. Never retain a control route.
        unset($report['lastPlayerIds']);
        $device = DeviceMetrics::deviceId($report);
        if ($device !== null && $device === DeviceMetrics::deviceId($before)) {
            foreach ($players as $player) {
                $key = (string) $player->key;
                $digest = hash('sha256', $key);
                if (($report['players'][$key]['online'] ?? false) === true) continue;
                if (isset($report['managedPlayers'][$key]) || isset($report['screenshotRoutes']['players'][$digest])) continue;
                $number = DeviceMetrics::deviceId($before, $key);
                if ($number !== null) $report['lastPlayerIds'][$digest] = $number;
            }
        }
        // Timestamp the first continuous CMS observation. Never accept device clocks for this.
        $active = (int) ($report['active'] ?? 0);
        unset($report['activeSince']);
        if ($active > 0) {
            $report['activeSince'] = self::since($now, $lastSeen, $active === ($before['active'] ?? null)
                ? ($before['activeSince'] ?? null) : null);
        }
        ServerOperator::report($server, $report, $versionOf, $now);
        $save = [];
        $seen = [];
        // an event of the server, or one of a player, marks that row as changed
        $told = [];
        $event = static function (string $type, string $message, ?Player $player = null) use (&$save, &$told, $server): void {
            $save[] = EventOperator::create($type, $message, $server, $player);
            $told[spl_object_id($player ?? $server)] = true;
        };

        if (($report['integrity'] ?? null) === 'changed' && ($before['integrity'] ?? null) !== 'changed') {
            $event('error', 'SERVER software change detected');
        }
        if ($lastSeen === null) {
            $event('online', 'First report (agent ' . ($report['agent'] ?? '?') . ')');
        } elseif ($now->getTimestamp() - $lastSeen->getTimestamp() > self::ONLINE_SECONDS) {
            $event('online', 'Back after ' . self::duration($now->getTimestamp() - $lastSeen->getTimestamp()));
        }
        $heldBefore = array_map('intval', (array) ($before['versions'] ?? []));
        foreach (ServerOperator::held($server) as $n) {
            if ($before !== [] && !in_array($n, $heldBefore, true)) {
                $event('held', "v$n fetched and checked");
            }
        }
        if ($active > 0 && $active !== (int) ($before['active'] ?? 0)) {
            $event('active', "Plays v$active");
        }
        $error = trim((string) ($report['error'] ?? ''));
        $errorBefore = trim((string) ($before['error'] ?? ''));
        if ($error !== '' && $error !== $errorBefore) {
            $event('error', $error);
        } elseif ($error === '' && $errorBefore !== '') {
            $event('recovered', 'No error any more');
        }

        // commands the agent carried out
        $byId = [];
        foreach ($open as $command) {
            $byId[(int) $command->id] = $command;
        }
        foreach ((array) ($report['done'] ?? []) as $done) {
            $id = $done['id'] ?? null;
            $command = is_int($id) ? ($byId[$id] ?? null) : null;
            if ($command === null || $command->sent === null || $command->done !== null) {
                continue;
            }
            $ok = ($done['ok'] ?? null) === true;
            $message = self::text($done['message'] ?? null, 2000) ?? '';
            CommandOperator::settle($command, $ok, $message, $now);
            $save[] = $command;
            $target = $command->player?->name ?? ($command->player === null && isset(Command::PLAYER[(string) $command->command]) ? 'all PLAYERS' : '');
            $event($ok ? 'done' : 'failed', $command->label . ($target !== '' ? " ($target)" : '') . ($message !== '' ? ": $message" : ''), $command->player);
        }

        foreach ($open as $command) {
            if ($command->done !== null) {
                continue;
            }
            $player = $command->player;
            $problem = match (true) {
                CommandOperator::expired($command, $now) => 'Command expired without confirmation.',
                $server->contentOnly => 'Device actions are disabled on this SERVER.',
                $command->relationId('player') !== null && $player?->relationId('server') !== (int) $server->id
                    => 'PLAYER is no longer assigned to this SERVER.',
                default => null,
            };
            if ($problem !== null) {
                CommandOperator::settle($command, false, $problem, $now);
                $save[] = $command;
                $event('failed', $command->label . ': ' . $problem, $player);
            }
        }

        if (isset($told[spl_object_id($server)]) || self::shown($before) !== self::shown($server->reported)) {
            $save[] = $server;
        } else {
            $seen[] = $server;
        }

        // the players, as the server sees them
        $said = (array) ($report['players'] ?? []);
        foreach ($players as $player) {
            $info = $said[(string) $player->key] ?? null;
            if (!is_array($info)) {
                continue;
            }
            // A disconnect carries no fresh readings. Replace the whole snapshot on reconnect.
            $was = $player->lastSeen;
            $old = $player->reported;
            $online = ($info['online'] ?? null) === true;
            $metrics = DeviceMetrics::validated($online ? $info : ($was ? $old : []));
            $info = [
                'online' => $online,
                'url' => self::text($info['url'] ?? null, 255),
                'version' => is_int($info['version'] ?? null) && $info['version'] > 0 && $info['version'] <= 2_147_483_647
                    ? $info['version'] : null,
                'error' => self::text($info['error'] ?? null, 255),
                'time' => self::text($info['time'] ?? null, 40),
                'screen' => in_array($info['screen'] ?? null, ['on', 'off'], true) ? $info['screen'] : null,
                'display' => self::text($info['display'] ?? null, 80),
                'rotation' => self::text($info['rotation'] ?? null, 80),
                'pointer_visible' => is_bool($info['pointer_visible'] ?? null) ? $info['pointer_visible'] : null,
                'page_scrolling' => is_bool($info['page_scrolling'] ?? null) ? $info['page_scrolling'] : null,
            ] + self::displayReport($info) + $metrics;
            if (($info['integrity'] ?? null) === 'changed' && ($old['integrity'] ?? null) !== 'changed') {
                $event('error', 'PLAYER software change detected', $player);
            }
            $since = $old['playingSince'] ?? null;
            if ($info['online'] && $info['version'] && $info['url'] && !$info['error'] && $info['screen'] !== 'off') {
                $samePage = ($old['version'] ?? null) === $info['version'] && ($old['url'] ?? null) === $info['url'];
                $info['playingSince'] = self::since($now, $was, $samePage ? $since : null);
            }
            $old = ['online' => !empty($old['online']), 'url' => $old['url'] ?? null, 'version' => $old['version'] ?? null,
                'error' => $old['error'] ?? null, 'screen' => $old['screen'] ?? null, 'display' => $old['display'] ?? null,
                'rotation' => $old['rotation'] ?? null, 'pointer_visible' => $old['pointer_visible'] ?? null, 'page_scrolling' => $old['page_scrolling'] ?? null]
                + self::displayReport($old) + DeviceMetrics::validated($old);
            if ($since !== null) {
                $old['playingSince'] = $since;
            }
            $same = self::shown($old) === self::shown($info);
            if (!empty($info['online'])) {
                if ($was === null) {
                    $event('online', 'PLAYER online for the first time', $player);
                } elseif ($now->getTimestamp() - $was->getTimestamp() > self::ONLINE_SECONDS) {
                    $event('online', 'PLAYER back after ' . self::duration($now->getTimestamp() - $was->getTimestamp()), $player);
                }
            }
            if ($same && !isset($told[spl_object_id($player)])) {
                if (!empty($info['online'])) {
                    $seen[] = $player;
                }
                continue;
            }
            $player->report = new Text((string) json_encode($info, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE));
            if (!empty($info['online'])) {
                $player->lastSeen = $now;
            }
            $save[] = $player;
        }
        return ['save' => $save, 'seen' => $seen];
    }

    private static function since(DateTimeImmutable $now, ?DateTimeImmutable $last, ?string $previous): string
    {
        $gap = $last === null ? -1 : $now->getTimestamp() - $last->getTimestamp();
        return $previous !== null && $gap >= 0 && $gap <= self::ONLINE_SECONDS ? $previous : $now->format(DATE_ATOM);
    }

    private static function displayReport(array $info): array
    {
        $size = static fn(mixed $value, int $max = 16384): bool => is_int($value) && $value >= 1 && $value <= $max;
        $area = is_array($info['playback_area'] ?? null) ? $info['playback_area'] : [];
        $modes = [];
        foreach (array_slice((array) ($info['display_modes'] ?? []), 0, 64) as $mode) {
            if (!is_array($mode) || !is_string($mode['key'] ?? null)
                || !preg_match('~^[1-9][0-9]{0,4}x[1-9][0-9]{0,4}:[1-9][0-9]{0,9}$~D', $mode['key'])
                || !$size($mode['width'] ?? null) || !$size($mode['height'] ?? null)
                || !$size($mode['millihertz'] ?? null, 1000000)) {
                continue;
            }
            $modes[$mode['key']] = array_intersect_key($mode, array_flip(['key', 'width', 'height', 'millihertz']));
        }
        $hardware = [];
        foreach (explode(' ', "board architecture kernel os output monitor vendor product preferred dimensions year") as $key) {
            $value = $info['hardware'][$key] ?? null;
            if (is_string($value) && preg_match('#^[a-zA-Z0-9 ._+()/:~-]{1,80}$#D', $value)) {
                $hardware[$key] = $value;
            }
        }
        $selected = $info['preferred_display_mode'] ?? null;
        $rotation = $info['display_rotation'] ?? null;
        return [
            'label' => self::text($info['label'] ?? null, 80),
            'usbInputs' => Maintenance::usbInputs($info['usbInputs'] ?? null, 'PLAYER'),
            'projectFingerprint' => is_string($info['projectFingerprint'] ?? null)
                && preg_match('/^(missing|[a-f0-9]{64})$/D', $info['projectFingerprint']) ? $info['projectFingerprint'] : null,
            'playback_controls' => ($info['playback_controls'] ?? null) === true,
            'playback_area' => $size($area['width'] ?? null) && $size($area['height'] ?? null)
                ? ['width' => $area['width'], 'height' => $area['height']] : null,
            'hardware' => $hardware,
            'display_modes' => array_values($modes),
            'preferred_display_mode' => is_string($selected) && isset($modes[$selected]) ? $selected : null,
            'display_rotation' => is_int($rotation) && $rotation >= 0 && $rotation <= 3 ? $rotation : null,
        ];
    }

    /**
     * Seen again with nothing new to show: only the time of the last report,
     * written past the ORM. A commit would tell every window that shows
     * devices to render again, every round of every server.
     *
     * @param list<Server|Player> $devices
     */
    public static function seen(Scope $scope, array $devices, DateTimeImmutable $now): void
    {
        foreach ($devices as $device) {
            if ($device->id === null) {
                continue;
            }
            $table = Schema::of($device::class);
            $scope->connection->run(
                "UPDATE {$table->name} SET {$table->propertyToColumn['lastSeen']} = :now WHERE {$table->primary} = :id",
                ['now' => $now->format('Y-m-d H:i:s'), 'id' => (int) $device->id],
            );
        }
    }

    /** An online PLAYER still reporting a different release after the SERVER switched. */
    public static function catchingUp(Player $player, int $active, ?int $now = null): bool
    {
        $reported = (int) ($player->reported['version'] ?? 0);
        return $active > 0 && $reported > 0 && $reported !== $active && self::confirms($player, $reported, $now);
    }

    /** A pending version or a draft reassignment does not interrupt current playback. */
    public static function confirms(Player $player, int $active, ?int $now = null): bool
    {
        $report = $player->reported;
        return $active > 0 && ($report['version'] ?? null) === $active
            && !empty($report['url']) && empty($report['error']) && ($report['screen'] ?? '') !== 'off'
            && self::playerOnline($player, $now);
    }

    /**
     * Is the player online: seen within ONLINE_SECONDS, and its server has
     * not said since that it is gone (the report after its connection ended).
     */
    public static function playerOnline(Player $player, ?int $now = null): bool
    {
        $seen = $player->lastSeen;
        return $seen !== null
            && ($now ?? time()) - $seen->getTimestamp() <= self::ONLINE_SECONDS
            && ($player->reported['online'] ?? null) !== false;
    }

    /**
     * Small filesystem changes must not refresh the whole Devices editor.
     * Compare at the precision displayed in Devices.
     *
     * @param array<string, mixed> $report
     * @return array<string, mixed>
     */
    private static function shown(array $report): array
    {
        unset($report['time'], $report['done']);
        if (isset($report['disk'])) {
            $disk = DeviceMetrics::validated($report)['disk'] ?? null;
            $report['disk'] = $disk ? [round(100 * $disk['used'] / $disk['total']), $disk['total'],
                round($disk['used'] / 1073741824, 1), round($disk['free'] / 1073741824, 1), DeviceMetrics::levels(['disk'=>$disk])['disk']] : null;
        }
        return $report;
    }

    private static function text(mixed $value, int $length): ?string
    {
        return is_string($value) && $value !== '' ? mb_substr($value, 0, $length) : null;
    }

    /** `3 min`, `2 h 5 min`, `4 d`. */
    public static function duration(int $seconds): string
    {
        return match (true) {
            $seconds < 120 => "$seconds s",
            $seconds < 7200 => intdiv($seconds, 60) . ' min',
            $seconds < 172800 => intdiv($seconds, 3600) . ' h ' . intdiv($seconds % 3600, 60) . ' min',
            default => intdiv($seconds, 86400) . ' d',
        };
    }
}
