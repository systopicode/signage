<?php

declare(strict_types=1);

namespace Systopic\Signage\Gui;

use DateTimeImmutable;
use Systopic\Signage\Tables\Commands\Model as Command;
use Systopic\Signage\Tables\Events\Model as Event;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Sys\LocalTime;

/** Events and commands as tables — for Devices (one server) and the Overview (all). */
final class Activity
{
    /**
     * @param list<Event> $events newest first
     * @param callable(string $kind, int $id): string $link address of a device
     */
    public static function events(array $events, callable $link, bool $withServer): string
    {
        if ($events === []) {
            return '<main><p class="tagsHint">Nothing yet.</p></main>';
        }
        $rows = '';
        foreach ($events as $event) {
            $type = (string) $event->type;
            $device = [];
            if ($withServer) {
                $device[] = self::device($event->server, $link);
            }
            if ($event->player !== null) {
                $device[] = self::device($event->player, $link);
            }
            $by = $event->createdBy?->name;
            $rows .= '<tr class="signageEvent is-' . self::e($type) . '">'
                . '<td class="signageWhen">' . self::e(self::when($event->created)) . '</td>'
                . '<td>' . self::e($event->typeLabel) . '</td>'
                . '<td>' . implode(' ▸ ', array_filter($device)) . '</td>'
                . '<td data-table-subject>' . self::e($event->message) . ($by ? ' <small>' . self::e($by) . '</small>' : '') . '</td>'
                . '</tr>';
        }
        return '<div class="tableScroll"><table class="hover signageActivity">'
            . '<thead><tr><th>When</th><th>What</th><th>' . ($withServer ? 'Device' : 'Player') . '</th><th>Message</th></tr></thead>'
            . "<tbody>$rows</tbody></table></div>";
    }

    /**
     * @param list<Command> $commands open ones first
     * @param callable(string $kind, int $id): string $link address of a device
     */
    public static function commands(array $commands, callable $link): string
    {
        if ($commands === []) {
            return '<main><p class="tagsHint">No commands given yet.</p></main>';
        }
        $rows = '';
        foreach ($commands as $command) {
            [$class, $state] = self::stateOf($command);
            $target = $command->player !== null
                ? self::device($command->player, $link)
                : (isset(Command::PLAYER[(string) $command->command]) ? 'All players' : 'Server');
            $result = trim((string) ($command->result?->value ?? ''));
            $by = $command->createdBy?->name;
            $rows .= '<tr class="signageCommand ' . $class . '">'
                . '<td class="signageWhen">' . self::e(self::when($command->created)) . '</td>'
                . '<td data-table-subject>' . self::e($command->label) . ($by ? ' <small>' . self::e($by) . '</small>' : '') . '</td>'
                . '<td>' . $target . '</td>'
                . '<td>' . self::e($state) . ($result !== '' ? ' <small>' . self::e($result) . '</small>' : '') . '</td>'
                . '</tr>';
        }
        return '<div class="tableScroll"><table class="hover signageActivity">'
            . '<thead><tr><th>Given</th><th>Command</th><th>For</th><th>State</th></tr></thead>'
            . "<tbody>$rows</tbody></table></div>";
    }

    /** @return array{0: string, 1: string} css class, words */
    public static function stateOf(Command $command): array
    {
        return match (true) {
            $command->done !== null && $command->ok => ['is-done', 'Done ' . self::when($command->done)],
            $command->done !== null => ['is-failed', 'Failed ' . self::when($command->done)],
            $command->sent !== null => ['is-sent', 'Sent ' . self::when($command->sent) . ', waiting for the answer'],
            default => ['is-waiting', 'Waiting for the server'],
        };
    }

    /** `14:02:11` today, `07.12.2026 14:02` before. */
    public static function when(?DateTimeImmutable $time): string
    {
        if ($time === null) {
            return '—';
        }
        $local = LocalTime::of($time);
        return $local->format('Y-m-d') === LocalTime::now()->format('Y-m-d')
            ? $local->format('H:i:s')
            : LocalTime::format($time, LocalTime::DATETIME);
    }

    /** A time as a player reported it (ISO 8601), or `—`. */
    public static function reported(mixed $time): string
    {
        if (!is_string($time) || $time === '') {
            return '—';
        }
        try {
            return self::when(new DateTimeImmutable($time));
        } catch (\Exception) {
            return '—';
        }
    }

    /** A device by name, linked when `$link` gives an address (`''`: no access to Devices). */
    public static function device(Server|Player|null $device, callable $link): string
    {
        // a device removed since: the row is gone, the reference stays in old events
        if ($device === null || $device->id === null || (string) $device->name === '') {
            return '';
        }
        $href = $link($device instanceof Server ? 'server' : 'player', (int) $device->id);
        return $href === ''
            ? self::e($device->name)
            : '<a class="ajax" href="' . self::e($href) . '">' . self::e($device->name) . '</a>';
    }

    private static function e(mixed $value): string
    {
        return htmlspecialchars((string) $value, ENT_QUOTES);
    }
}
