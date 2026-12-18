<?php

declare(strict_types=1);

use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\Signage\Hub\Endpoint;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

// Pass the Composer autoloader of a local test project. No database writes.
require $argv[1];

foreach ([[1920,1200,'16:10'], [1280,800,'16:10'], [1366,768,'16:9'], [1600,1200,'4:3'],
          [1280,1024,'5:4'], [720,480,'3:2'], [720,576,'5:4'], [1080,1920,'9:16']] as [$w,$h,$ratio]) {
    if (Field::aspectRatio($w,$h) !== $ratio) throw new RuntimeException("Unexpected ratio for $w x $h");
}
$server = new Server;
$player = new Player;
$player->server = $server;
$player->key = 'lobby';
$filter = new ReflectionMethod(Endpoint::class, 'reportFields');
$take = static fn(array $report) => Intake::take(
    $server, $filter->invoke(null, $report), static fn(int $version) => null, [$player], [], new DateTimeImmutable
);
foreach (['10.26.5.12'=>'10.26.5.12', ''=>'Not configured', 'tunnel.example'=>'Not reported',
          '10.26.5.12/32'=>'Not reported', '256.0.0.1'=>'Not reported'] as $address=>$expected) {
    $take(['contentOnly'=>true,'vpnAddress'=>$address]);
    if (DeviceMetrics::vpnAddress($server->reported) !== $expected) throw new RuntimeException('VPN address');
}
$take(['vpnAddress'=>'10.26.5.12']);
if (isset($server->reported['vpnAddress'])) throw new RuntimeException('Unexpected VPN source');
if (\Systopic\Signage\Tables\Servers\Operator::assign($server, 'vpnAddress','10.26.5.13',[])===null)
    throw new RuntimeException('VPN address must be read only');
foreach (['connected'=>'Recent hub contact', 'disconnected'=>'No confirmed hub contact', 'inactive'=>'Not configured'] as $state=>$text) {
    $take(['contentOnly'=>true, 'vpnAddress'=>$state === 'inactive' ? '' : '10.26.5.12', 'wireguard'=>$state]);
    if (!str_contains(Field::maintenanceTunnel($server->reported,true), $text)
        || !str_contains(Field::maintenanceTunnel($server->reported,false), 'Status unavailable')) {
        throw new RuntimeException('Unexpected maintenance VPN status');
    }
}
foreach ([[false,'10.26.5.12','connected'],[true,'','connected'],[true,'10.26.5.12',['connected']],[true,'10.26.5.12','other']] as [$contentOnly,$vpnAddress,$wireguard]) {
    $take(compact('contentOnly','vpnAddress','wireguard'));
    if (isset($server->reported['wireguard'])) throw new RuntimeException('Invalid maintenance VPN report');
}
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
    'softwareVersion'=>'0.1.72', 'agent'=>'0.7.11', 'contentOnly' => true, 'overview' => ['usb' => 'Input, Storage', 'memory' => '<html>'], 'integrity' => 'unchanged', 'temperatureC' => 47, 'disk' => ['total' => 100, 'free' => 30],
    'players' => ['lobby' => ['online' => true, 'version'=>10, 'softwareVersion'=>'0.1.21', 'softwarePackage'=>'DEB', 'integrity' => 'changed', 'temperatureC' => 53, 'disk' => $disk,
        'hardware'=>['monitor'=>'SMS24A450','vendor'=>'SAM','serial'=>'private','board'=>'<invalid>']]],
];
$take($report);
if (($server->reported['overview'] ?? null) !== ['usb' => 'Input, Storage']
    || !str_contains(Field::deviceMetrics($server->reported, true), 'Input, Storage')
    || !str_contains(Field::deviceMetrics($server->reported, true), 'Matches installation')
    || !str_contains(Field::deviceMetrics($player->reported, true), 'Change detected')
    || $server->reported['temperatureC'] !== 47 || $server->reported['disk']['used'] !== 70
    || $player->reported['hardware'] !== ['monitor'=>'SMS24A450','vendor'=>'SAM']
    || !str_contains(Field::screenInfo($player->reported),'Samsung SMS24A450')
    || $player->reported['temperatureC'] !== 53 || $player->reported['disk'] !== $disk
    || !str_contains(Field::deviceMetrics($player->reported, false), 'Last reported CPU temperature')) {
    throw new RuntimeException('Unexpected server or player values.');
}
$report['players']['lobby']['disk']['used']++;
if (count($take($report)['seen']) !== 2) {
    throw new RuntimeException('A one-byte difference triggered a CMS refresh.');
}
if (Field::softwareVersion($server->reported)!=='0.1.72' || Field::softwareVersion($player->reported)!=='0.1.21 · DEB'
    || $player->reported['version']!==10 || !str_contains(Field::deviceMetrics($player->reported,false),'Last reported software version')) {
    throw new RuntimeException('Unexpected software or content version');
}
$report['players']['lobby']['softwareVersion']='0.1.82-debug';
$report['players']['lobby']['softwarePackage']='APK';
if (!in_array($player,$take($report)['save'],true) || Field::softwareVersion($player->reported)!=='0.1.82-debug · APK') {
    throw new RuntimeException('Player software change did not refresh');
}
if (Field::softwareVersion(['version'=>10,'agent'=>'0.7.11'])!=='Not reported') throw new RuntimeException('Guessed software version');
$invalid = ['softwareVersion'=>'<script>', 'softwarePackage'=>'APK', 'integrity' => '<script>', 'temperatureC' => true, 'disk' => ['total' => 10, 'used' => 9, 'free' => 2]];
$take($invalid + ['players' => ['lobby' => $invalid + ['online' => true]]]);
foreach ([$player, $server] as $device) {
    if (Field::softwareVersion($device->reported)!=='Not reported' || isset($device->reported['integrity']) || isset($device->reported['disk']) || isset($device->reported['temperatureC'])
        || substr_count(Field::deviceMetrics($device->reported, true), 'Unavailable') !== 5) {
        throw new RuntimeException('Invalid readings must not be shown.');
    }
}
foreach ([[69,16,'success'],[70,15,'warning'],[79,6,'warning'],[80,5,'error'],[90,0,'error']] as [$temp,$free,$level]) {
    $data = ['temperatureC'=>$temp,'overview'=>['memory'=>"$free / 100 MiB"],'disk'=>['total'=>100,'free'=>$free]];
    if (substr_count(Field::deviceMetrics($data,true),'signageReading is-'.$level)!==3
        || substr_count(Field::deviceMetrics($data,false),'cmsIcon-clock')!==3
        || substr_count(Field::playerHealth($data,true),'signageReading is-'.$level)!==3
        || !str_contains(Field::playerHealth($data,false),'Last reported')) throw new RuntimeException('Unexpected level '.$level);
}
foreach (['0 / 0 MiB','200 / 100 MiB','Unavailable'] as $ram) {
    if (str_contains(Field::deviceMetrics(['overview'=>['memory'=>$ram]], true),'signageReading')) throw new RuntimeException('Invalid RAM');
}
$take(['players'=>['lobby'=>['online'=>true]+$data]]);
$lastSeen = $player->lastSeen;
$take(['players'=>['lobby'=>['online'=>false]]]);
if (Intake::playerOnline($player) || $player->lastSeen !== $lastSeen
    || substr_count(Field::playerHealth($player->reported,false),'cmsIcon-clock')!==3) {
    throw new RuntimeException('Offline report lost the last readings or changed the connection status');
}
$take(['players'=>['lobby'=>['online'=>true]]]);
if (Field::playerHealth($player->reported,true)!=='Unavailable') throw new RuntimeException('Stale values after reconnect');
$near = ['total'=>10000000000,'free'=>500000001];
$take(['disk'=>$near]);
$near['free']--;
if (in_array($server,$take(['disk'=>$near])['seen'],true)) throw new RuntimeException('Hidden change in severity');
$digest = hash('sha256', 'lobby');
$routes = ['contentOnly'=>true, 'screenshotRoutes'=>['server'=>'0010', 'players'=>[$digest=>'0011']]];
$take($routes);
if (DeviceMetrics::deviceId($server->reported) !== '0010' || DeviceMetrics::deviceId($server->reported, 'lobby') !== '0011') {
    throw new RuntimeException('Lost device ID or leading zeros');
}
$routes['screenshotRoutes']['players'] = [];
$take($routes);
$take($routes);
if (DeviceMetrics::deviceId($server->reported, 'lobby') !== '0011' || $server->reported['screenshotRoutes']['players'] !== []) {
    throw new RuntimeException('Must retain only the last ID of an absent PLAYER');
}
$routes['screenshotRoutes']['server'] = '0012';
$take($routes);
if (DeviceMetrics::deviceId($server->reported, 'lobby') !== null) throw new RuntimeException('Old SERVER identity reused');
$managedKey = 'fx-'.str_repeat('c', 28);
$take(['contentOnly'=>true,'managedPlayers'=>[$managedKey=>['id'=>'0013','name'=>'fluxo-1111']]]);
if (DeviceMetrics::deviceId($server->reported, $managedKey) !== '0013') throw new RuntimeException('Missing ID before publication');
$conflict = $server->reported + ['screenshotRoutes'=>['server'=>'0012','players'=>[hash('sha256',$managedKey)=>'0014']]];
if (DeviceMetrics::deviceId($conflict, $managedKey) !== null) throw new RuntimeException('Conflicting identities');
$take($discovery + ['lastPlayerIds'=>[$digest=>'0015'], 'screenshotRoutes'=>['server'=>'fake','players'=>[$digest=>'0015']]]);
if (DeviceMetrics::deviceId($server->reported) !== null || DeviceMetrics::deviceId($server->reported, 'lobby') !== null) {
    throw new RuntimeException('Unverified device hint or injected history');
}
echo "PASS CMS reports, device IDs, legacy disk usage, refresh limits and unavailable sensors\n";
