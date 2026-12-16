<?php
declare(strict_types=1);

use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Hub\Maintenance;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

// Only use a fresh, disposable directory. No CMS login or project data.
class fs {
    public static string $projectRoot;
    public static function toNative(string $path): string { return $path; }
}
if (PHP_SAPI !== 'cli') exit(1);
// Substitute only the remote approval transport in this standalone fixture.
final class TestAuthority {
    public static string $secret;
    public static string $body;
    public static function submit(string $body): void { self::$body=$body; }
    public static function proof(string $body): ?string {
        if (self::$body!==$body) throw new RuntimeException('Request changed.');
        return bin2hex(sodium_crypto_sign_detached("fluxo-approval-v1\n".$body,self::$secret));
    }
}
TestAuthority::$secret=sodium_crypto_sign_secretkey(sodium_crypto_sign_keypair());
class_alias(TestAuthority::class, 'Systopic\\System\\Auth\\Approval');
require $argv[1];
fs::$projectRoot = $argv[2];
if (!mkdir(fs::$projectRoot, 0700)) throw new RuntimeException('Expected a new fixture directory.');
$server = Server::withId(7);
$player = Player::withId(8);
$player->server = $server;
$player->key = 'island3';
$player->name = 'Insel 03';
$window = json_decode(Maintenance::setup($server), true) + ['id' => bin2hex(random_bytes(16)), 'until' => time()+120, 'player' => '1003'];
$report = ['contentOnly' => true, 'maintenanceGrant' => $window,
    'screenshotRoutes' => ['server' => '1001', 'players' => [hash('sha256', $player->key) => '1003']],
    'players' => ['island3' => ['online' => true, 'playback_controls' => true]]];
Intake::take($server, $report, static fn(int $v) => null, [$player], [], new DateTimeImmutable);
$modes = [['key' => '1920x1080:1114636288', 'width' => 1920, 'height' => 1080, 'millihertz' => 60000]];
$key = Maintenance::matchMode($modes, '1920', '1080', '60,000');
if ($key !== $modes[0]['key'] || Maintenance::matchMode($modes, '1920', '1080', '59.94') !== ''
    || Maintenance::matchMode($modes, '0', '1080', '60') !== '') throw new RuntimeException('Unexpected mode.');
$orders = [];
foreach (['scrollOn', 'scrollOff', 'reload', 'play', 'label', 'display', 'startDemo', 'endDemo'] as $action) {
    $id = Maintenance::queue($player, 5, $action, $action === 'display' ? ['mode' => $key] : []);
    $orders[] = Maintenance::order($server);
    if (Maintenance::view($player, 6) !== null || !Maintenance::complete($server, $id, true, '')) {
        throw new RuntimeException('Mailbox result isolation or acknowledgement failed.');
    }
}
echo json_encode([$window, $orders, bin2hex(sodium_crypto_sign_publickey_from_secretkey(TestAuthority::$secret))], JSON_THROW_ON_ERROR);
