<?php

declare(strict_types=1);

namespace Systopic\Signage\Gui;

use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Servers\Operator as ServerOperator;

/**
 * The versions of a server in words — what it plays and holds (its report),
 * what the CMS wants, a transfer under way. For Devices and Packages.
 */
final class ServerState
{
    public function __construct(private readonly Server $server) {}

    /** `v2`, or `—` before the first report. */
    public function plays(): string
    {
        $active = (int) ($this->server->reported['active'] ?? 0);
        return $active > 0 ? "v$active" : '—';
    }

    /** `v1, v2` — complete and checked. */
    public function holds(): string
    {
        $held = ServerOperator::held($this->server);
        rsort($held);
        return $held === [] ? '—' : implode(', ', array_map(static fn(int $n): string => "v$n", $held));
    }

    /** `fetch v3 · play v3`, or `—` when it has what it is to have. */
    public function wanted(): string
    {
        $parts = [];
        $deliver = $this->server->deliverVersion;
        if ($deliver !== null && !in_array((int) $deliver->number, ServerOperator::held($this->server), true)) {
            $parts[] = 'fetch v' . (int) $deliver->number;
        }
        $activate = $this->server->activateVersion;
        if ($activate !== null && (int) $activate->number !== (int) ($this->server->reported['active'] ?? 0)) {
            $parts[] = 'play v' . (int) $activate->number;
        }
        return $parts === [] ? '—' : implode(' · ', $parts);
    }

    /** `v3: 12 / 40 files, 1.2 GB / 2.8 GB`, or '' when none is under way. */
    public function transfer(): string
    {
        $t = $this->server->reported['transfer'] ?? null;
        if (!is_array($t)) {
            return '';
        }
        return sprintf(
            'v%d: %d / %d files, %s / %s',
            (int) ($t['version'] ?? 0),
            (int) ($t['filesDone'] ?? 0),
            (int) ($t['files'] ?? 0),
            \str::formatbytes((int) ($t['bytesDone'] ?? 0)),
            \str::formatbytes((int) ($t['bytes'] ?? 0)),
        );
    }

    public function error(): string
    {
        return (string) ($this->server->reported['error'] ?? '');
    }

    /** The version *Activate* would switch to: the newest it holds, if newer than the active one. */
    public function activatable(): ?int
    {
        $active = (int) ($this->server->reported['active'] ?? 0);
        $newer = array_filter(ServerOperator::held($this->server), static fn(int $n): bool => $n > $active);
        return $newer === [] ? null : max($newer);
    }

    /** The version *Roll back* would switch to. */
    public function rollBackTo(): ?int
    {
        $active = (int) ($this->server->reported['active'] ?? 0);
        $older = array_filter(ServerOperator::held($this->server), static fn(int $n): bool => $n < $active);
        return $older === [] ? null : max($older);
    }
}
