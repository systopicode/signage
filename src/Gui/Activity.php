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
    public static function commandIcon(string $command): string
    {
        return match ($command) {
            'identify' => 'fingerprint',
            'screenOn' => 'eye',
            'screenOff' => 'eye-slash',
            'stop' => 'stop',
            default => 'arrows-rotate',
        };
    }

    /** @param array<string, string> $devices device IDs and their labels */
    public static function eventFilters(string $type, string $device, array $devices): string
    {
        return self::filterSelect('type', 'Event type', $type, ['' => 'All events'] + Event::TYPES)
            . self::filterSelect('device', 'Device', $device, ['' => 'All devices'] + $devices);
    }

    /** @param array<string, string> $options option values and labels */
    private static function filterSelect(string $filter, string $label, string $selected, array $options): string
    {
        $html = '<select class="listSearch" name="value" aria-label="' . self::e($label)
            . '" data-on_change="filterEvents" data-filter="' . self::e($filter) . '" data-feedback="none">';
        foreach ($options as $value => $text) {
            $html .= '<option value="' . self::e($value) . '"' . ($value === $selected ? ' selected' : '')
                . '>' . self::e($text) . '</option>';
        }
        return $html . '</select>';
    }

    /**
     * @param list<Event> $events newest first
     * @param callable(string $kind, int $id): string $link address of a device
     */
    public static function events(array $events, callable $link, bool $withServer, bool $filtered = false): string
    {
        if ($events === []) {
            $message = $filtered ? 'No events match these filters.' : 'Nothing yet.';
            return '<main><p class="tagsHint">' . $message . '</p></main>';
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
            . '<thead><tr><th>Date / time</th><th>What</th><th>' . ($withServer ? 'Device' : 'PLAYER') . '</th><th>Message</th></tr></thead>'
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
                : (isset(Command::PLAYER[(string) $command->command]) ? 'All PLAYERS' : 'SERVER');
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
            default => ['is-waiting', 'Waiting for the SERVER'],
        };
    }

    /** A full date and time in the CMS user's time zone. */
    public static function when(?DateTimeImmutable $time): string
    {
        return $time === null ? '—' : LocalTime::format($time, LocalTime::DATETIME_SECONDS);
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
        if ($device instanceof Server && $device->standalone) return 'Standalone PLAYER';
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
