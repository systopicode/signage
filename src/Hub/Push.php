<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

use Systopic\Relay\Relay;
use Systopic\Signage\Gui\DevServer;
use Systopic\Signage\Tables\Servers\Model as Server;

/**
 * Tells a server that something waits for it (Deliver, Activate, a
 * command): a poke on `signage:<prefix>agent` of its Centrifugo. The agent
 * listens there and reports at once instead of at its next round
 * (server/agent/signage-agent.py, listen()). Without it nothing breaks:
 * the round every Endpoint::POLL seconds stays.
 *
 * LIVE: the CMS and the server each have their own Centrifugo, joined over
 * the VPN — the poke goes to the server's API there (plan §10, with the
 * VPN; not yet). DEV: the server is played on this machine on the
 * Centrifugo of the CMS (systopic/relay), the poke goes through it.
 */
final class Push
{
    /** @return bool whether the poke went out (else the server learns it at its next round) */
    public static function poke(Server $server): bool
    {
        if (!DevServer::emulated($server) || !class_exists(Relay::class) || !Relay::enabled()) {
            return false;
        }
        try {
            Relay::publishNow('signage:' . DevServer::channels($server) . 'agent', ['type' => 'poke']);
            return true;
        } catch (\Throwable $e) {
            // the round brings it anyway
            error_log('systopic/signage: poke: ' . $e->getMessage());
            return false;
        }
    }

    /** For a message: `now`, or `at its next report (within 10 s)`. */
    public static function when(Server $server): string
    {
        return self::poke($server) ? 'now' : 'at its next report (within ' . Endpoint::POLL . ' s)';
    }
}
