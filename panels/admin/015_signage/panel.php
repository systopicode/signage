<?php

declare(strict_types=1);

namespace Systopic\Signage\Panels\Root\Admin\Signage;

use DateTimeImmutable;
use Systopic\System\Panels\Root\Admin\Panel as CmsPanel;

/**
 * admin/signage — hubs, servers and players (`devices/`), and the packages
 * they play (`packages/`). See .cursor/plans/signage.plan.md §8.
 */
class Panel extends CmsPanel
{
    public $showSubnavi = false;
    public $icon = 'cmsIcon cmsIcon-tv';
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
            : ['is-offline', 'Offline since ' . \Systopic\System\Sys\LocalTime::format($lastSeen, \Systopic\System\Sys\LocalTime::DATETIME)];
    }

    /** The id of the user acting — for created stamps and events. */
    public static function userId(): ?int
    {
        $id = \Systopic\System\Auth\Session::current()?->id ?? null;
        return $id === null ? null : (int) $id;
    }

    public static function dot(?DateTimeImmutable $lastSeen): string
    {
        [$class, $title] = self::status($lastSeen);
        $title = htmlspecialchars($title, ENT_QUOTES);
        return "<span class='signageDot $class' title='$title' role='img' aria-label='$title'></span>";
    }
}
