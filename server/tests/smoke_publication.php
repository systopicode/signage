<?php
declare(strict_types=1);

use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Tables\Nodes\Model as Node;

require $argv[1];

function checkPublication(bool $result, string $test): void
{
    if (!$result) throw new RuntimeException($test);
}

$server = Server::withId(1);
$pages = new PageChoice;
$devices = new Devices;
foreach ([2, 3, 4] as $id) {
    $player = Player::withId($id);
    $player->server = $server;
    $player->key = "island$id";
    if ($id !== 4) {
        $pages->pages[$id] = ['node' => $id, 'label' => "Island $id", 'parent' => 0, 'depth' => 0, 'modified' => '2026-12-01 09:00:00'];
        $player->node = Node::withId($id);
    }
    $list[$id] = $player;
}
(new ReflectionProperty(Devices::class, 'players'))->setValue($devices, [1 => array_values($list)]);
checkPublication($devices->assignedPlayers($server, $pages) === [$list[2], $list[3]], 'scope');
checkPublication($devices->assignedPlayers(Server::withId(2), $pages) === [], 'other server');
$player = $list[3];
$now = new DateTimeImmutable('2026-12-15T12:00:00Z');
$take = static function (int $offset, array $change = []) use ($server, $player, $now) {
    $info = $change + ['version' => 1, 'url' => '/insel_03/', 'online' => true, 'playingSince' => 'fake', 'playback_controls' => true];
    return Intake::take($server, ['active' => 1, 'activeSince' => 'fake', 'players' => ['island3' => $info]],
        static fn(int $version) => null, [$player], [], $now->modify("+$offset seconds"));
};
$take(0);
$start = $now->format(DATE_ATOM);
checkPublication($server->reported['activeSince'] === $start && $player->reported['playingSince'] === $start, 'clock');
checkPublication(count($take(5)['seen']) === 2, 'heartbeat caused rewrite');
checkPublication($player->reported['playback_controls'] === true, 'controls lost');
checkPublication(Intake::confirms($player, 1, $now->getTimestamp()) && !Intake::confirms($player, 2, $now->getTimestamp()), 'confirmed active version');
$take(10, ['url' => '/other/']);
checkPublication($player->reported['playingSince'] !== $start && $server->reported['activeSince'] === $start, 'page change');
$take(11, ['online' => false]);
checkPublication(!isset($player->reported['playingSince']), 'stale playback');
$take(12, ['screen' => 'off']);
checkPublication(!isset($player->reported['playingSince']), 'screen off');
$take(13, ['error' => 'failed']);
checkPublication(!isset($player->reported['playingSince']), 'error');
$take(14);
$take(1000);
checkPublication($server->reported['activeSince'] === $player->reported['playingSince']
    && $server->reported['activeSince'] !== $start, 'offline gap');
checkPublication(!str_contains(Field::publication([['file', '<b>', '<b>', '<b>']], false), '<b>'), 'escaping');
$transfer = ['transfer' => ['version' => 2, 'files' => 12, 'filesDone' => 4]];
$state = new ServerState($server);
foreach ([['error' => 'failed'], ['stopped' => true], []] as $flags) {
    Intake::take($server, $flags + $transfer, static fn(int $version) => null, [], [], new DateTimeImmutable('-3 minutes'));
    checkPublication($state->transfer() === '', 'stale transfer');
    if ($flags !== []) {
        $server->lastSeen = new DateTimeImmutable;
        checkPublication($state->transfer() === '', 'failed or stopped transfer');
    }
}
echo "PASS server publication scope, observation times, controls and escaping\n";
