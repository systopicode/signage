<?php

declare(strict_types=1);

use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\Endpoint;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

// Pass the Composer autoloader of a local test project. No database writes.
require $argv[1];

$server = new Server;
$player = new Player;
$player->server = $server;
$player->key = 'lobby';
$filter = new ReflectionMethod(Endpoint::class, 'reportFields');
$take = static fn(array $report) => Intake::take(
    $server, $filter->invoke(null, $report), static fn(int $version) => null, [$player], [], new DateTimeImmutable
);
$discovery = ['contentOnly' => true, 'managedPlayers' => [],
    'playerHints' => ['fluxo-1002', 'fluxo-1002', '<script>', '172.27.73.76', ['key' => 'fake']]];
$take($discovery + ['factoryAssigned' => true]);
if (($server->reported['factoryAssigned'] ?? false) !== true
    || isset($filter->invoke(null, $discovery + ['factoryAssigned' => 'true'])['factoryAssigned'])) {
    throw new RuntimeException('Invalid factory assignment report');
}
$take($discovery);
if (($server->reported['playerHints'] ?? null) !== ['fluxo-1002']
    || $server->reported['managedPlayers'] !== []
    || isset($filter->invoke(null, ['contentOnly' => false] + $discovery)['playerHints'])) {
    throw new RuntimeException('Invalid discovery report');
}
$disk = ['total' => 8 << 30, 'used' => 3 << 30, 'free' => 4 << 30];
$report = [
    'contentOnly' => true, 'overview' => ['usb' => 'Input, Storage', 'memory' => '<html>'], 'integrity' => 'unchanged', 'temperatureC' => 47, 'disk' => ['total' => 100, 'free' => 30],
    'players' => ['lobby' => ['online' => true, 'integrity' => 'changed', 'temperatureC' => 53, 'disk' => $disk]],
];
$take($report);
if (($server->reported['overview'] ?? null) !== ['usb' => 'Input, Storage']
    || !str_contains(Field::deviceMetrics($server->reported, true), 'Input, Storage')
    || !str_contains(Field::deviceMetrics($server->reported, true), 'Matches installation')
    || !str_contains(Field::deviceMetrics($player->reported, true), 'Change detected')
    || $server->reported['temperatureC'] !== 47 || $server->reported['disk']['used'] !== 70
    || $player->reported['temperatureC'] !== 53 || $player->reported['disk'] !== $disk
    || !str_contains(Field::deviceMetrics($player->reported, false), 'Last reported CPU temperature')) {
    throw new RuntimeException('Unexpected server or player values.');
}
$report['players']['lobby']['disk']['used']++;
if (count($take($report)['seen']) !== 2) {
    throw new RuntimeException('A one-byte difference triggered a CMS refresh.');
}
$invalid = ['integrity' => '<script>', 'temperatureC' => true, 'disk' => ['total' => 10, 'used' => 9, 'free' => 2]];
$take($invalid + ['players' => ['lobby' => $invalid + ['online' => true]]]);
foreach ([$player, $server] as $device) {
    if (isset($device->reported['integrity']) || isset($device->reported['disk']) || isset($device->reported['temperatureC'])
        || substr_count(Field::deviceMetrics($device->reported, true), 'Unavailable') !== 2) {
        throw new RuntimeException('Invalid readings must not be shown.');
    }
}
echo "PASS CMS reports, legacy disk usage, refresh limits and unavailable sensors\n";
