<?php
declare(strict_types=1);

use Systopic\Signage\Gui\PageLinks;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\System\Tables\Nodes\Model as Node;

require $argv[1];
class http { public static string $root = '/test/'; }
class PageSession {
    public static bool $admin = true;
    public static bool $editor = true;
    public static function hasOneRole(...$roles): bool { return self::$admin || self::$editor; }
    public static function hasRole($role): bool { return self::$admin && $role === 'cmsAdmin'; }
    public static function active(): bool { return true; }
    public static function id(): int { return 7; }
}
class_alias(PageSession::class, 'Systopic\System\Auth\Session');
$devices = new Devices;
$players = [];
foreach ([1, 2] as $i) {
    $servers[$i] = Server::withId($i);
    $servers[$i]->name = "Server $i";
    foreach ([1, 2, 3] as $j) {
        $p = Player::withId(10*$i+$j);
        $p->server = $servers[$i];
        $p->name = "Insel $i$j & <Player>";
        if ($j < 3) $p->node = Node::withId(9);
        $players[$i][] = $p;
    }
}
(new ReflectionProperty(Devices::class, 'players'))->setValue($devices, $players);
(new ReflectionProperty(Devices::class, 'servers'))->setValue($devices, [1 => $servers]);
$groups = PageLinks::group($devices);
if (array_keys($groups) !== [9] || count($groups[9]) !== 2) throw new RuntimeException('Wrong page or server');
$marker = PageLinks::icon($groups[9]);
if (str_contains($marker, '<Player>') || str_contains($marker, 'Insel 13')) throw new RuntimeException('Incorrect marker');
foreach ([[true,true,2], [true,false,0], [false,true,0]] as [$admin, $editable, $buttons]) {
    PageSession::$admin = $admin;
    ob_start();
    PageLinks::sidebar($groups[9], 9, $editable);
    $html = ob_get_clean();
    if (substr_count($html, 'data-server_id') !== $buttons || substr_count($html, 'Never seen') !== 4
        || str_contains($html, '<Player>') || (!$admin && str_contains($html, '/devices/'))
        || str_contains($html, 'all assigned pages') !== (bool) $buttons) throw new RuntimeException('Sidebar role or scope');
    if ($buttons && isset($argv[2])) file_put_contents($argv[2], $marker . $html);
}
if (PageLinks::header([]) !== '' || !str_contains(PageLinks::header($groups[9]), 'No report yet'))
    throw new RuntimeException('Empty or unseen header');
$scope = new \Systopic\Db\Scope();
$scope->objectFor(PageLinks::class, 'pages', static fn() => $groups);
PageSession::$editor = false;
if (PageLinks::index($scope)) throw new RuntimeException('Unauthorized page status');
PageSession::$editor = true;
$one = $players[1][0];
$one->lastSeen = new DateTimeImmutable('-10 minutes');
if (!str_contains(PageLinks::header([1=>[$one]]), 'Offline')) throw new RuntimeException('Stale report');
$one->lastSeen = new DateTimeImmutable();
$one->report = new \Systopic\Db\Type\Text('{"version":3,"url":"/first/","online":true}');
$status = new ReflectionMethod(PageLinks::class,'status');
if ($status->invoke(null,$one,3,9) !== 'Playing v3' || $status->invoke(null,$one,3,10) !== 'Assignment not confirmed'
    || $status->invoke(null,$one,4,9) === 'Playing v4') throw new RuntimeException('Playback confirmation');
$one->report = new \Systopic\Db\Type\Text('{"error":"unavailable"}');
if (!str_contains(PageLinks::header($groups[9]), '0/4 playing')) throw new RuntimeException('Mixed header count');
if (!str_contains(PageLinks::header($groups[9]), 'data-tone="error"')) throw new RuntimeException('Missing warning');
echo "PASS Pages marker, grouping, admin and read-only views, escaping and server-wide notice\n";
