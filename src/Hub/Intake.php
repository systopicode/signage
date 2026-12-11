<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

use DateTimeImmutable;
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
     * @return list<TableRow> what is to be saved
     */
    public static function take(Server $server, array $report, callable $versionOf, array $players, array $open, DateTimeImmutable $now): array
    {
        $before = $server->reported;
        $lastSeen = $server->lastSeen;
        ServerOperator::report($server, $report, $versionOf, $now);
        $save = [$server];
        $event = static function (string $type, string $message, ?Player $player = null) use (&$save, $server): void {
            $save[] = EventOperator::create($type, $message, $server, $player);
        };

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
        $active = (int) ($report['active'] ?? 0);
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
            if ($command === null) {
                continue;
            }
            $ok = ($done['ok'] ?? null) === true;
            $message = self::text($done['message'] ?? null, 2000) ?? '';
            CommandOperator::settle($command, $ok, $message, $now);
            $save[] = $command;
            $target = $command->player?->name ?? ($command->player === null && isset(Command::PLAYER[(string) $command->command]) ? 'all players' : '');
            $event($ok ? 'done' : 'failed', $command->label . ($target !== '' ? " ($target)" : '') . ($message !== '' ? ": $message" : ''), $command->player);
        }

        // the players, as the server sees them
        $seen = (array) ($report['players'] ?? []);
        foreach ($players as $player) {
            $info = $seen[(string) $player->key] ?? null;
            if (!is_array($info)) {
                continue;
            }
            // what the player said comes from the player: kept to what the GUI shows
            $info = [
                'online' => ($info['online'] ?? null) === true,
                'url' => self::text($info['url'] ?? null, 255),
                'error' => self::text($info['error'] ?? null, 255),
                'time' => self::text($info['time'] ?? null, 40),
                'screen' => in_array($info['screen'] ?? null, ['on', 'off'], true) ? $info['screen'] : null,
            ];
            $was = $player->lastSeen;
            $player->report = new Text((string) json_encode($info, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE));
            if (!empty($info['online'])) {
                if ($was === null) {
                    $event('online', 'Player online for the first time', $player);
                } elseif ($now->getTimestamp() - $was->getTimestamp() > self::ONLINE_SECONDS) {
                    $event('online', 'Player back after ' . self::duration($now->getTimestamp() - $was->getTimestamp()), $player);
                }
                $player->lastSeen = $now;
            }
            $save[] = $player;
        }
        return $save;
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
