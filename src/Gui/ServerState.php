<?php

declare(strict_types=1);

namespace Systopic\Signage\Gui;

use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Hub\PublicationApproval;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Servers\Operator as ServerOperator;

/**
 * The versions of a server in words — what it plays and holds (its report),
 * what the CMS wants, a transfer under way. For Overview and Devices.
 */
final class ServerState
{
    /** @param ?list<int> $known the versions the hub still has (null: all held count) */
    public function __construct(private readonly Server $server, private readonly ?array $known = null) {}

    /** @return list<int> held, without what the hub removed (the server drops those) */
    private function heldKnown(): array
    {
        return array_values(array_filter(ServerOperator::held($this->server), fn(int $n): bool => $this->known === null || in_array($n, $this->known, true)));
    }

    /** `v2`, or `—` before the first report. */
    public function plays(): string
    {
        $active = (int) ($this->server->reported['active'] ?? 0);
        return $active > 0 ? "v$active" : '—';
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
        $report = $this->server->reported;
        $t = $report['transfer'] ?? null;
        if (!is_array($t) || !empty($report['error']) || !empty($report['stopped'])
            || ($this->server->lastSeen?->getTimestamp() ?? 0) < time() - Intake::ONLINE_SECONDS) {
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

    /** A release waiting for approval has not reached the SERVER yet. */
    public function progress(): array
    {
        $server = $this->server;
        $active = (int) ($server->reported['active'] ?? 0);
        $manual = $server->activateVersion === null && $server->deliverVersion !== null;
        $next = (int) ($server->activateVersion ?? $server->deliverVersion)?->number;
        $pending = $next > 0 && $next !== $active;
        $online = empty($server->reported['stopped'])
            && ($server->lastSeen?->getTimestamp() ?? 0) >= time() - Intake::ONLINE_SECONDS;
        $transfer = $this->transfer();
        $issue = PublicationApproval::keyIssue($server);
        $ready = $manual && $pending && in_array($next, $this->heldKnown(), true);
        $status = $ready ? 'ready' : ($pending && !$issue && !$transfer ? PublicationApproval::status($server) : '');
        $canActivate = $ready && $online && !$issue && !$transfer && $this->error() === '';
        $retry = ($server->standalone || $online) && in_array($status, ['expired','declined','cancelled'], true);
        $detail = $active ? ($online ? 'Active' : 'Last seen') . " · v$active" : 'No active version reported';
        [$tone, $label, $note] = match (true) {
            !$online && $server->standalone && !$pending => ['idle', 'Waiting for PLAYER', $detail],
            !$online && !$server->standalone => ['error', 'SERVER offline', 'Check the SERVER connection. '.$detail],
            $transfer !== '' => ['busy', 'Downloading', $transfer],
            $issue !== null => ['error', 'Check project key', $issue],
            $status === 'cancelled' => ['warning', 'Publication cancelled', "v$next not published. ".($active ? "v$active remains active." : $detail)],
            $status === 'expired' => ['warning', "v$next not published", "Approval expired · ".$detail],
            $status === 'declined' => ['error', "v$next not published", "Approval declined · ".$detail],
            $status === 'unavailable' => ['error', 'Cannot check approval', 'Check Sign-in & Security. '.$detail],
            $status === 'pending' => ['warning', "v$next awaiting passkey", $detail],
            $this->error() !== '' => ['error', 'Delivery failed', $this->error()],
            $ready => ['warning', "v$next ready to activate", "Verified · ".$detail],
            $pending && $manual => ['queued', "v$next queued for delivery", $detail],
            $pending => ['queued', "v$next queued", ($status === 'approved' ? 'Approved · ' : '').$detail],
            $active > 0 => ['done', "v$active active", $server->standalone ? 'Available from the CMS' : 'SERVER confirmed this version'],
            default => ['idle', 'Ready to publish', $detail],
        };
        return compact('tone','label','note','pending','next','active','retry','online','status','manual','canActivate');
    }

    public function error(): string
    {
        return (string) ($this->server->reported['error'] ?? '');
    }

    /** The version *Activate* would switch to: the newest it holds, if newer than the active one. */
    public function activatable(): ?int
    {
        $active = (int) ($this->server->reported['active'] ?? 0);
        $newer = array_filter($this->heldKnown(), static fn(int $n): bool => $n > $active);
        return $newer === [] ? null : max($newer);
    }

    /** The version *Roll back* would switch to. */
    public function rollBackTo(): ?int
    {
        return ServerOperator::rollbackNumber($this->server, $this->known);
    }
}
