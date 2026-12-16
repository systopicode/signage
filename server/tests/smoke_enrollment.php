<?php
declare(strict_types=1);

use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Hub\Pairing;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Hubs\Model as Hub;

class fs {
    public static string $projectRoot;
    public static function toNative(string $path): string { return $path; }
}
class http { public static string $siteUrl = 'https://fixture.invalid'; }
require $argv[1];
fs::$projectRoot = $argv[2];
if (!mkdir(fs::$projectRoot, 0700)) throw new RuntimeException('Use a fresh fixture.');
$server = Server::withId(7);
$server->hub = Hub::withId(1);
$server->hub->type = Hub::LOCAL;
$server->key = bin2hex(random_bytes(16));
$find = static fn(int $id) => $id === 7 ? $server : null;
$check = static function(bool $success): void {
    if (!$success) throw new RuntimeException('Pairing assertion failed.');
};
$link = Pairing::issue($server, $code);
$check(Pairing::redeem($code, $find)['server']['id'] === 7);
$check(Pairing::redeem(explode('#', $link)[1], $find) === null);
$check(Pairing::redeem($code, $find) === null);
$token = bin2hex(random_bytes(16));
$ready = ['contentOnly'=>true, 'pairReady'=>['1002'=>$token]];
Intake::take($server, $ready, static fn(int $v) => null, [], [], new DateTimeImmutable);
Pairing::start($server, '1002');
$check(Pairing::takeStart($server, []) === null);
Pairing::start($server, '1002');
$check(Pairing::takeStart($server, $ready)['id'] === $token);
$check(Pairing::takeStart($server, $ready) === null);
$report = ['contentOnly' => true, 'pairRequests' => ['1002' => $token]];
Intake::take($server, $report, static fn(int $v) => null, [], [], new DateTimeImmutable);
Pairing::confirm($server, '1002', '01234567');
$order = Pairing::takeConfirmation($server, $report);
$check($order['device'] === '1002' && $order['proof'] === hash('sha256', "$token:01234567"));
$check(Pairing::takeConfirmation($server, $report) === null);
Pairing::confirm($server, '1002', '01234567');
$check(Pairing::takeConfirmation($server, []) === null);
$old = $server->key;
Pairing::confirm($server, '1002', '01234567');
Pairing::disconnect($server, static function (Server $row) use ($check, $old): void {
    $check($row->key !== $old && $row->lastSeen === null && $row->report === null);
});
$check(Pairing::takeConfirmation($server, $report) === null);
$check(Pairing::available($server));
$new = Pairing::issue($server);
$check(Pairing::redeem(explode('#', $new)[1], $find)['key'] === $server->key);
echo "PASS shared server code and link consumption, scoped one-time player confirmation\n";
