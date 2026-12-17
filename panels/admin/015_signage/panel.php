<?php

declare(strict_types=1);

namespace Systopic\Signage\Panels\Root\Admin\Signage;

use DateTimeImmutable;
use Systopic\Signage\Gui\Activity;
use Systopic\System\Auth\Session;
use Systopic\System\Panels\Root\Admin\Panel as CmsPanel;

/**
 * admin/signage — the overview (`overview/`), and hubs, servers and players
 * with the versions of each server (`devices/`). See .cursor/plans/signage.plan.md §8, §12.
 */
class Panel extends CmsPanel
{
    public $showSubnavi = false;
    public $icon = 'cmsIcon cmsIcon-duotone cmsIcon-monitor-play';
    public ?int $naviOrder = 15;

    /** A device counts as online this long after its last status message. */
    public const ONLINE_SECONDS = \Systopic\Signage\Hub\Intake::ONLINE_SECONDS;

    public function __construct($name, $parent = null)
    {
        parent::__construct($name, $parent);
        $this->label = 'Signage';
    }

    function onLoad()
    {
        if ($this->inPath()) {
            $this->updateView('pylon');
        }
        $this->rememberOrOpenChild();
    }

    function getDefaultState()
    {
        $state = parent::getDefaultState();
        $state->openChild = null;
        return $state;
    }

    /**
     * The state of a device from its last message: [css class, text].
     *
     * @return array{0: string, 1: string}
     */
    public static function status(?DateTimeImmutable $lastSeen): array
    {
        if ($lastSeen === null) {
            return ['is-unknown', 'Never seen'];
        }
        $seconds = time() - $lastSeen->getTimestamp();
        return $seconds <= self::ONLINE_SECONDS
            ? ['is-online', 'Online']
            : ['is-offline', 'Offline since ' . Activity::when($lastSeen)];
    }

    /**
     * The state of a server: a DEV server from the relay (does its daemon
     * run now, Gui\DevServer::status()), any other from its last report.
     *
     * @return array{0: string, 1: string}
     */
    public static function serverStatus(\Systopic\Signage\Tables\Servers\Model $server): array
    {
        return \Systopic\Signage\Gui\DevServer::status($server) ?? self::status($server->lastSeen);
    }

    public static function serverDot(\Systopic\Signage\Tables\Servers\Model $server): string
    {
        return self::dotOf(self::serverStatus($server));
    }

    /**
     * The state of a player: offline at once when its server said it is
     * gone (its connection ended), else from the last report that saw it.
     *
     * @return array{0: string, 1: string}
     */
    public static function playerStatus(\Systopic\Signage\Tables\Players\Model $player): array
    {
        $seen = $player->lastSeen;
        if ($seen !== null && !\Systopic\Signage\Hub\Intake::playerOnline($player, $seen->getTimestamp())) {
            return ['is-offline', 'Offline since ' . Activity::when($seen)];
        }
        return self::status($seen);
    }

    public static function playerDot(\Systopic\Signage\Tables\Players\Model $player): string
    {
        return self::dotOf(self::playerStatus($player));
    }

    /** @return array{0: string, 1: string} */
    public static function playbackStatus(\Systopic\Signage\Tables\Players\Model $player, ?int $publishedNode): array
    {
        $server = $player->server;
        $active = (int) ($server?->reported['active'] ?? 0);
        $report = $player->reported;
        $assigned = $player->relationId('node');

        return match (true) {
            // A new assignment or an unsigned request does not interrupt verified playback.
            \Systopic\Signage\Hub\Intake::confirms($player, $active) => ['playing', 'Playing'],
            $assigned === null => ['waiting', 'Choose a page'],
            $assigned !== $publishedNode => ['waiting', 'Ready to publish'],
            self::playerStatus($player)[0] !== 'is-online' => ['waiting', 'Waiting for player'],
            !empty($report['error']) => ['error', 'Playback problem'],
            ($report['screen'] ?? '') === 'off' => ['waiting', 'Screen off'],
            isset($report['version']) && (int) $report['version'] !== $active => ['waiting', 'Player is updating'],
            empty($report['url']) => ['waiting', 'Waiting for playback'],
            !isset($report['version']) => ['waiting', 'Picture not confirmed'],
            default => ['playing', 'Playing'],
        };
    }

    public static function playbackIcon(string $state): string
    {
        $icon = match ($state) {
            'playing' => 'circle-check is-success',
            'error' => 'triangle-exclamation is-error',
            default => 'clock is-warning',
        };
        return '<i class="cmsIcon cmsIcon-' . $icon . '" aria-hidden="true"></i>';
    }

    /** The id of the user acting — for created stamps and events. */
    public static function userId(): ?int
    {
        $id = \Systopic\System\Auth\Session::current()?->id ?? null;
        return $id === null ? null : (int) $id;
    }

    public static function mayOperateDevices(): bool
    {
        return \Systopic\Signage\Gui\Publication::allowed();
    }

    public static function dot(?DateTimeImmutable $lastSeen): string
    {
        return self::dotOf(self::status($lastSeen));
    }

    /** @param array{0: string, 1: string} $status */
    private static function dotOf(array $status): string
    {
        [$class, $title] = $status;
        $title = htmlspecialchars($title, ENT_QUOTES);
        return "<span class='signageDot $class' title='$title' role='img' aria-label='$title'></span>";
    }
}
