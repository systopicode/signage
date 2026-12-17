<?php
declare(strict_types=1);

namespace Systopic\Signage\Hub;

use DateTimeImmutable;
use Systopic\Db\Scope;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Files;
use Systopic\Signage\Http\Send;
use Systopic\Signage\Preview\Access;
use Systopic\Signage\Preview\Server as Preview;
use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Hubs\Model as Hub;

/** The CMS hosts the launcher. Only the isolated content host serves exported JS. */
final class Standalone
{
    private static function channel(Server $target): string
    {
        return 'signage:solo.'.hash('sha256', Endpoint::url().'|'.$target->key);
    }

    private static function notify(Server $target): void
    {
        if (class_exists(\Systopic\Relay\Relay::class)) {
            \Systopic\Relay\Relay::tell(self::channel($target), ['type'=>'reload']);
        }
    }

    private static function dir(Server $target): string
    {
        return Builder::workDir().'/standalone/'.(int)$target->id.'-'.hash('sha256',(string)$target->key);
    }

    private static function read(Server $target): array
    {
        return json_decode((string) @file_get_contents(self::dir($target).'/state.json'), true) ?: [];
    }

    public static function connected(Server $target): bool
    {
        return isset(self::read($target)['digest']);
    }

    public static function available(): bool
    {
        return str_starts_with(Endpoint::url(), 'https://') && Preview::available();
    }

    public static function link(Server $target, bool $revoke): ?string
    {
        if (!$target->standalone || (!$revoke && (!self::available() || $target->hub?->type !== Hub::LOCAL))) {
            throw new \RuntimeException('Standalone playback requires a local CMS hub and a separate HTTPS content host.');
        }
        $dir = self::dir($target);
        return Files::exclusively($dir, static function () use ($dir, $target, $revoke) {
            $state = self::read($target);
            unset($state['digest']);
            $secret = bin2hex(random_bytes(32));
            if (!$revoke) {
                $state['digest'] = hash('sha256', $secret);
                $state['origin'] = 'https://'.explode('/', substr(Endpoint::url(), 8))[0];
            }
            Files::write($dir.'/state.json', json_encode($state, JSON_THROW_ON_ERROR));
            self::notify($target);
            return $revoke ? null : Endpoint::url().'standalone/'.(int)$target->id.'/#'.$secret;
        });
    }

    /** Persist only an approved release. A canceled or stale build never supersedes it. */
    public static function release(Server $target): void
    {
        if (!$target->standalone || !$target->activateVersion) return;
        $version = $target->activateVersion;
        $number = (int)$version->number;
        $dir = self::dir($target);
        if ((self::read($target)['version'] ?? 0) >= $number) return;
        Files::exclusively($dir, static function () use ($target, $dir, $number, $version) {
            $state = self::read($target);
            if (($state['version'] ?? 0) >= $number || !$target->autoActivate
                || (Endpoint::instructions($target)['activate'] ?? null) !== $number
                || Builder::manifestOf($target, $number)?->contentHash() !== $version->manifestHash) return;
            $state['version'] = $number;
            $state['hash'] = $version->manifestHash;
            Files::write($dir.'/state.json', json_encode($state, JSON_THROW_ON_ERROR));
            self::notify($target);
        });
    }

    private static function ticket(array $state, string $base): string
    {
        return 'live.'.hash_hmac('sha256', $base.$state['hash'], $state['digest']);
    }

    public static function frameOrigin(Server $target, int $number, string $base, string $token): ?string
    {
        if (!$target->standalone || $target->hub?->type !== Hub::LOCAL) return null;
        $state = self::read($target);
        return isset($state['digest'], $state['hash']) && ($state['version'] ?? null) === $number
            && hash_equals(self::ticket($state, $base), $token)
            && Builder::manifestOf($target, $number)?->contentHash() === $state['hash']
            && preg_match('~^https://[a-z0-9.-]+(:[0-9]+)?$~iD', $state['origin'] ?? '') ? $state['origin'] : null;
    }

    public static function handle(int $id, string $method): never
    {
        if (!self::available()) Send::fail(503, 'Standalone playback unavailable');
        $origin = Access::configuredOrigin();
        header('Cache-Control: private, no-store');
        header('Referrer-Policy: no-referrer');
        header('X-Robots-Tag: noindex, nofollow');
        if ($method === 'GET') {
            Send::clearOutput();
            $nonce = bin2hex(random_bytes(16));
            $host = explode('/', substr(Endpoint::url(), 8))[0];
            if (!preg_match('~^[a-z0-9.-]+(:[0-9]+)?$~iD', $host)) Send::fail(503, 'Invalid CMS origin');
            header('Content-Type: text/html; charset=utf-8');
            header("Content-Security-Policy: default-src 'none'; script-src 'nonce-$nonce'; style-src 'nonce-$nonce'; frame-src $origin; connect-src 'self' wss://$host; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");
            include __DIR__.'/standalone.tpl.php';
            exit;
        }
        $key = $_SERVER['HTTP_X_FLUXO_SCREEN'] ?? '';
        if ($method !== 'POST' || !preg_match('/^[a-f0-9]{64}$/D', $key)) Send::fail(403, 'Access denied');
        $scope = Scope::default();
        $devices = Devices::of($scope);
        $target = $devices->server($id);
        if (!$target?->standalone || $target->hub?->type !== Hub::LOCAL
            || !hash_equals(self::read($target)['digest'] ?? '', hash('sha256', $key))) Send::fail(403, 'Access denied');
        $players = array_values($devices->playersOf($target));
        if (count($players) !== 1) Send::fail(409, 'Invalid assignment');
        $player = $players[0];
        self::release($target);
        $state = self::read($target);
        if (!hash_equals($state['digest'] ?? '', hash('sha256', $key))) Send::fail(403, 'Access denied');
        $n = $state['version'] ?? 0;
        $base = Preview::baseOf($id, $n);
        $src = $n ? $origin.$base.self::ticket($state, $base).'/player/?key='.rawurlencode((string)$player->key) : null;
        $playing = $n && ($_SERVER['HTTP_X_FLUXO_PLAYING'] ?? '') === (string)$n;
        $versionOf = static fn(int $v) => Versions::of($scope)->version($target, $v);
        $version = $n ? $versionOf($n) : null;
        if ($n && $version?->manifestHash !== $state['hash']) Send::fail(409, 'Release unavailable');
        $page = $playing ? \Systopic\Signage\Gui\Publication::structure($target, $version)['players'][(string)$player->key] ?? null : null;
        $report = ['agent'=>'Standalone PLAYER', 'contentOnly'=>true, 'active'=>$n, 'versions'=>$n ? [$n] : [],
            'players'=>[(string)$player->key=>['online'=>true, 'version'=>$playing ? $n : null, 'url'=>$page['url'] ?? null]]];
        Activity::prepare($scope);
        $now = new DateTimeImmutable();
        $result = Intake::take($target, $report, $versionOf, $players, [], $now);
        if ($result['save']) $scope->save(...$result['save']);
        Intake::seen($scope, $result['seen'], $now);
        if (($_SERVER['HTTP_X_FLUXO_REPORT'] ?? '') === '1') {
            http_response_code(204);
            exit;
        }
        $events = null;
        if (class_exists(\Systopic\Relay\Relay::class) && \Systopic\Relay\Relay::enabled()) {
            $client = (string)\Systopic\Relay\Relay::config('client', '/connection/');
            $secret = (string)\Systopic\Relay\Relay::config('secret');
            if ($secret !== '' && preg_match('~^/[a-zA-Z0-9._/-]+/$~D', $client) && !str_starts_with($client,'//')) {
                $channel = self::channel($target);
                $events = ['path'=>$client.'websocket/', 'channel'=>$channel,
                    'token'=>\Systopic\Relay\Token::listener($channel, 43200, $secret)];
            }
        }
        Send::json(['version'=>$n, 'src'=>$src, 'events'=>$events]);
    }
}
