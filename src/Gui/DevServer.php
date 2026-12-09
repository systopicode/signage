<?php

declare(strict_types=1);

namespace Systopic\Signage\Gui;

use Systopic\Signage\Hub\Endpoint;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

/**
 * A server of a `local` hub played on the machine of the CMS (DEV, plan
 * §10 phase 6): `server/dev/signage-dev.py` runs the agent and a Centrifugo
 * of its own; the active version appears below `public/var/signage/`
 * (`public/var` is neither synced nor in git), the players are browser
 * windows on the same machine.
 */
final class DevServer
{
    public const PORT = 8400;
    public const CENTRIFUGO = 'C:/laragon/bin/centrifugo/centrifugo.exe';

    public static function applies(Server $server): bool
    {
        return $server->hub?->type === 'local';
    }

    /**
     * The folder of the server below `var/signage-dev/` and `public/var/signage/`:
     * its name as a slug (`dekarium-01`), `server-<id>` without a name. Renaming
     * the server starts a new folder; two servers of the same name share one.
     */
    public static function folder(Server $server): string
    {
        $name = strtr(mb_strtolower(trim((string) $server->name)), ['ä' => 'ae', 'ö' => 'oe', 'ü' => 'ue', 'ß' => 'ss']);
        $slug = trim((string) preg_replace('/[^a-z0-9]+/', '-', $name), '-');
        return $slug !== '' ? $slug : 'server-' . (int) $server->id;
    }

    /** The command, run in the project folder. */
    public static function command(Server $server): string
    {
        $folder = self::folder($server);
        return 'python vendor/systopic/signage/server/dev/signage-dev.py'
            . ' --hub ' . Endpoint::url()
            . ' --key ' . $server->key
            . " --data var/signage-dev/$folder"
            . " --link public/var/signage/$folder"
            . ' --centrifugo ' . self::CENTRIFUGO
            . (str_starts_with(Endpoint::url(), 'https:') ? ' --insecure' : '');
    }

    public static function projectFolder(): string
    {
        return rtrim(\fs::toNative((string) \fs::$projectRoot), '\\/');
    }

    public static function playerUrl(Server $server, Player $player): string
    {
        return rtrim((string) \http::$siteUrl, '/') . '/var/signage/' . self::folder($server) . '/player/?key=' . $player->key
            . '&ws=ws://127.0.0.1:' . self::PORT . '/connection/websocket';
    }
}
