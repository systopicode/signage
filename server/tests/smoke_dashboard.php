<?php
declare(strict_types=1);

use Systopic\Db\Type\Text;
use Systopic\Signage\Gui\Problems;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Versions\Model as Version;
use Systopic\System\Tables\Nodes\Model as Node;

require $argv[1];

class http { public static string $root = '/demo/'; }
class DashboardSession {
    public static bool $admin = true;
    public static function hasOneRole(string $role): bool { return self::$admin && $role === 'cmsAdmin'; }
}
class_alias(DashboardSession::class, 'Systopic\System\Auth\Session');
function verify(bool $ok, string $test): void {
    if (!$ok) throw new RuntimeException($test);
}

$panel = new class {
    public Devices $devices;
    public Problems $problems;
    public function deviceLink(string $kind, int $id): string {
        return DashboardSession::$admin ? http::$root . "admin/signage/devices/?$kind=$id" : '';
    }
    public function render(Versions $versions): string {
        $this->problems = Problems::of($this->devices, $versions);
        ob_start();
        include dirname(__DIR__, 2) . '/panels/admin/015_signage/005_overview/dashboard.tpl.php';
        return ob_get_clean();
    }
};
$panel->devices = new Devices;
$versions = new Versions;
$views['empty'] = $panel->render($versions);
verify(str_contains($views['empty'], 'No SERVERS') && !str_contains($views['empty'], 'dashFigures'), 'empty dashboard');
$server = Server::withId(1);
$server->name = 'Foyer & Café';
$server->lastSeen = new DateTimeImmutable;
$server->report = new Text('{"active":3,"temperatureC":51,"disk":{"total":1000,"free":180}}');
$version = Version::withId(3);
$version->number = 3;
(new ReflectionProperty(Versions::class, 'byServer'))->setValue($versions, [1 => [$version]]);
(new ReflectionProperty(Devices::class, 'servers'))->setValue($panel->devices, [1 => [$server]]);
$players = [];
foreach ([2, 3, 4] as $id) {
    $player = Player::withId($id);
    $player->name = "Insel 0$id";
    $player->key = "island$id";
    $player->server = $server;
    if ($id !== 4) $player->node = Node::withId($id);
    $player->report = new Text('{"online":true,"version":3,"url":"/island/"}');
    $player->lastSeen = $server->lastSeen;
    $players[$id] = $player;
}
(new ReflectionProperty(Devices::class, 'players'))->setValue($panel->devices, [1 => $players]);
$original = $server->report;
$server->report = new Text('{"active":3,"integrity":"changed"}');
$clean = $players[2]->report;
$players[2]->report = new Text('{"online":true,"version":3,"url":"/island/","integrity":"changed"}');
$alert = $panel->render($versions);
verify(str_contains($alert, 'SERVER software change detected') && str_contains($alert, 'PLAYER software change detected'), 'integrity alerts');
$server->report = $original;
$players[2]->report = $clean;
$players[2]->report = new Text('{"online":true,"version":3,"url":"/island/","temperatureC":82,"overview":{"memory":"100 / 1000 MiB"}}');
$server->report = new Text('{"active":3,"disk":{"total":1000,"used":760,"free":40}}');
$views['pressure']=$panel->render($versions);
verify(str_contains($views['pressure'],'Critical · CPU 82 °C') && str_contains($views['pressure'],'Storage 4% free')
    && str_contains($views['pressure'],'Low RAM') && count($panel->problems->list)===3, 'online readings and reserved space');
$server->lastSeen=new DateTimeImmutable('-10 minutes');
verify(!str_contains($panel->render($versions),'Critical'), 'stale readings stay neutral');
$server->lastSeen=new DateTimeImmutable;
$server->report=$original;
$players[2]->report=$clean;
$views['healthy'] = $panel->render($versions);
verify($panel->problems->list === [] && $panel->problems->lastReport == $server->lastSeen, 'current report');
foreach (['2 of 2 assigned', '3 / 3', '51 °C', '82% disk used', 'Active v3', 'Foyer &amp; Café'] as $label) {
    verify(str_contains($views['healthy'], $label), $label);
}
$players[3]->report = new Text('{"version":2,"url":"/island/"}');
$views['behind'] = $panel->render($versions);
verify(str_contains($views['behind'], '1 of 2 assigned') && str_contains($views['behind'], 'Playback of v3 not confirmed'), 'different version');
$players[3]->report = new Text('{"version":3,"url":"/island/","screen":"off"}');
$views['off'] = $panel->render($versions);
verify(str_contains($views['off'], 'Screen off') && str_contains($views['off'], 'devices/?player=3'), 'screen off and link');
DashboardSession::$admin = false;
$views['editor'] = $panel->render($versions);
verify(!str_contains($views['editor'], 'devices/') && str_contains($views['editor'], 'Screen off'), 'read-only navigation');
DashboardSession::$admin = true;
$players[2]->report = new Text('{"error":"<script>alert(1)</script>"}');
$views['error'] = $panel->render($versions);
verify(str_contains($views['error'], '&lt;script&gt;') && count($panel->problems->list) === 2, 'escaped error, no duplicate playback warning');
$server->lastSeen = new DateTimeImmutable('-10 minutes');
$views['offline'] = $panel->render($versions);
verify($panel->problems->playersOnline === 0 && $panel->problems->confirmed === 0 && $panel->problems->list[0]['level'] === 'error', 'stale server');
$server->lastSeen = new DateTimeImmutable;
$server->report = new Text(json_encode(['active' => 2, 'error' => str_repeat('TransferFailed', 20), 'unknown' => ['new']]));
$views['long'] = $panel->render($versions);
verify(!str_contains($views['long'], str_repeat('TransferFailed', 10)), 'bounded error preview');
verify(substr_count($views['long'], '<li>') === 4 && str_contains($views['long'], 'All 5 issues'), 'bounded issue list');
if (isset($argv[2])) file_put_contents($argv[2], json_encode($views, JSON_THROW_ON_ERROR));
echo "PASS Signage dashboard availability, playback, reports, issues and permissions\n";
