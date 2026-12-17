<?php
declare(strict_types=1);

use Systopic\Signage\Gui\Field;
use Systopic\Signage\Gui\Publication;
use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Tables\Nodes\Model as Node;

require $argv[1];
if (isset($argv[2])) { class http { public static string $root = '/test/', $siteRoot = '/preview/'; } }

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
checkPublication(Intake::catchingUp($player, 2, $now->getTimestamp()) && !Intake::catchingUp($player, 1, $now->getTimestamp()), 'waiting for player to switch');
$take(10, ['url' => '/other/']);
checkPublication($player->reported['playingSince'] !== $start && $server->reported['activeSince'] === $start, 'page change');
$take(11, ['online' => false]);
checkPublication(!isset($player->reported['playingSince']), 'stale playback');
checkPublication(!Intake::catchingUp($player, 2, $now->getTimestamp()+11), 'no animation for disconnected PLAYER');
$take(12, ['screen' => 'off']);
checkPublication(!isset($player->reported['playingSince']), 'screen off');
checkPublication(!Intake::catchingUp($player, 2, $now->getTimestamp()+12), 'no animation for sleeping screen');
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
$version = \Systopic\Signage\Tables\Versions\Model::withId(9);
$version->number = 9;
if (!class_exists('str', false)) {
    class str { public static function formatbytes($n) { return "$n B"; } }
}
if (!class_exists('fs', false)) {
    class fs {
        public static string $projectRoot = '/nonexistent/fluxo-publication-fixture';
        public static function toNative($path) { return $path; }
    }
}
$server->deliverVersion = $server->activateVersion = $version;
$server->name = 'fluxo-1001';
class PublicationAdminFixture {}
class_alias(PublicationAdminFixture::class, 'Systopic\System\Panels\Root\Admin\Panel');
require dirname(__DIR__,2).'/panels/admin/015_signage/panel.php';
Intake::take($server, ['active'=>8,'players'=>['island3'=>['version'=>8,'url'=>'/insel_03/','online'=>true]]],
    static fn(int $version)=>null, [$player], [], new DateTimeImmutable);
checkPublication(\Systopic\Signage\Panels\Root\Admin\Signage\Panel::playbackStatus($player, 2) === ['playing','Playing'],
    'Screen still plays the confirmed version while a new assignment awaits approval');
$progress = static function(array $report, int $age=0) use ($server,$state) {
    $time = new DateTimeImmutable("-$age seconds");
    Intake::take($server,$report+['active'=>8,'contentOnly'=>true],static fn(int $n)=>null,[],[],$time);
    return $state->progress();
};
$server->activateVersion = null;
$ready = $progress(['versions'=>[8,9]]);
checkPublication($ready['canActivate'] && $ready['tone']==='warning' && $ready['active']===8 && $ready['next']===9,'verified and waiting');
checkPublication(!$progress(['versions'=>[8]])['canActivate'], 'unverified version');
checkPublication(!$progress(['versions'=>[8,9]],3600)['canActivate'], 'offline version');
$server->activateVersion = $version;
checkPublication(!$progress(['versions'=>[8,9]])['canActivate'], 'activation already requested');
$missing = $progress(['projectFingerprint'=>'missing']);
checkPublication(!$missing['retry'] && $missing['tone']==='error', 'missing SERVER key');
$wrong = $progress(['projectFingerprint'=>str_repeat('f',64)]);
checkPublication(!$wrong['retry'] && $wrong['tone']==='error', 'different project');
$expired = $progress([]);
checkPublication($expired['retry'] && $expired['next']===9 && $expired['active']===8,'renew expired v9 without rebuilding');
$offline = $progress([],3600);
checkPublication(!$offline['retry'] && $offline['tone']==='error','offline');
$busy = $progress(['transfer'=>['version'=>9,'files'=>12,'filesDone'=>4,'bytes'=>100,'bytesDone'=>30]]);
checkPublication(!$busy['retry'] && $busy['tone']==='busy','transfer');
$done = $progress(['active'=>9]);
checkPublication(!$done['retry'] && $done['tone']==='done','server activated');
$pages->pages[3]['modifiedNode'] = 11;
$pages->pages[3]['modified'] = '2026-12-17 14:31:00';
$pages->pages[3]['saved'] = '2026-12-10 09:00:00';
$pages->pages[11] = ['node'=>11, 'parent'=>3, 'label'=>'Detail & text', 'saved'=>$pages->pages[3]['modified']];
$active = ['players'=>['island3'=>['node'=>3, 'pages'=>[3,11]]],
    'pages'=>[3=>['parent'=>null,'saved'=>$pages->pages[3]['saved']],11=>['parent'=>3,'saved'=>'2026-12-16 12:00:00']]];
$changed = Publication::changedPages([$player],$pages,$active,null);
checkPublication(array_keys($changed)===[11], 'only the actual child changed');
$active['pages'][11]['saved']=$pages->pages[11]['saved'];
checkPublication(!Publication::changedPages([$player],$pages,$active,null),'matching confirmed snapshot');
unset($active['pages'][11]['saved']);
checkPublication(array_keys(Publication::changedPages([$player],$pages,$active,new DateTimeImmutable('2026-12-16'))) === [11], 'older release');
$active['players']['island2']=$active['players']['island3'];
$list[2]->node=Node::withId(3);
checkPublication(count(Publication::changedPages([$player,$list[2]],$pages,$active,new DateTimeImmutable('2026-12-16')))===1,'shared page only once');
$list[2]->node=Node::withId(2);
checkPublication(isset(Publication::changedPages([$list[2]],$pages,$active,null)[2]), 'new assignment');
checkPublication(!str_contains(Field::lastSaved($pages->pages[3]), 'subpage'),'compact save date');
$render = static fn($s, $may)=>Field::progress($s,'fluxo-1001',['file','CMS · Assigned page','Insel 02',Field::lastSaved($pages->pages[3]),$s['tone']==='done'?'done':'warning'],
    ['monitor-play','PLAYER · Insel 02','Playing v'.$s['active'],'Insel 02','done'],$may,1,
    $may && isset($argv[2]) ? Field::publishActions($server,$player,3) : '');
checkPublication(!str_contains($render($ready,false),'activatePublication'),'no activation for visitors');
checkPublication(!str_contains($render($expired,false),'retryPublication'),'no approval button for visitors');
checkPublication(str_contains($render($expired,true),'Retry saved v9') && str_contains($render($expired,true),'Reuses the saved build'), 'saved version retry');
$cancelled = array_replace($expired, ['status'=>'cancelled','label'=>'Publication cancelled','note'=>'v9 not published. v8 remains active.']);
checkPublication(!str_contains($render($cancelled,true),'data-awaiting-approval') && str_contains($render($cancelled,true),'Retry saved v9'), 'cancelled publication can be retried');
$pending = array_replace($expired, ['status'=>'pending','retry'=>false,'label'=>'v9 awaiting passkey']);
checkPublication(!str_contains($render($pending,true),'retryPublication') && str_contains($render($pending,true),'passkey'), 'one pending approval');
$queued = array_replace($busy, ['tone'=>'queued','label'=>'v9 queued','note'=>'Approved · Active · v8']);
$updating = Field::progress($done,'fluxo-1001',['file','CMS · Assigned page','Insel 02','All assigned pages','done'],
    ['monitor-play','PLAYER · Insel 02','Player is updating','fluxo-1002','busy'],true,1);
if (isset($argv[2])) {

    $server->name = 'fluxo-1001';
    $player->name = 'Insel 02';
    $node = 3;
    $pages->pages[3]['label'] = 'Insel 02';
    $pages->pages[2]['label'] = 'Nord & "Süd"';
    $pages->pages[2]['modified'] = '2026-12-10 13:15:12';
    $searchUrl = '/test/searchAssignmentPages';
    $e = static fn($v) => htmlspecialchars((string)$v, ENT_QUOTES);
    ob_start();
    include __DIR__.'/../../panels/admin/015_signage/010_devices/assignment.tpl.php';
    $assignment = ob_get_clean();
    checkPublication(!str_contains($assignment, 'confirm('), 'passkey is the only confirmation');
    foreach (['publish', 'sidebar/publishSignage'] as $action) {
        checkPublication(\Systopic\Signage\Gui\Publication::buttonAction($server, $action) === 'data-on_click="'.$action.'"', 'direct publish');
    }
    $states = ['assignment'=>$assignment, 'choice'=>Field::pageChoice($pages->pages[2], '/nord/'), 'updating'=>$updating, 'widget'=>Field::livePublication('player-1', $render($expired,true))];
    foreach (compact('ready','missing','wrong','expired','cancelled','offline','busy','done','queued','pending') as $key=>$state) $states[$key]=$render($state,true);
    $states['serverFlow'] = Field::progress($expired,'fluxo-1001',
        ['file','CMS','Unpublished changes','2 of 2 PLAYERS assigned','warning'],
        ['monitor-play','PLAYER playback','2 of 2 confirmed','On v8','done'], true,1,Field::publishActions($server,null,null));
    $states['server'] = '<header><h2>Publish</h2>'.Field::publicationRefresh().'</header><main>'
        .Field::livePublication('server-1', Field::changedPages($changed,8,true).$states['serverFlow'], refreshInHeader:true).'</main>';
    $states['many'] = Field::changedPages([
        ['label'=>'WIRTSCHAFTS- UND FINANZMARKTKRISE','reason'=>'Edited','saved'=>'2026-12-17 18:59:36','node'=>11],
        ['label'=>'Insel 02','reason'=>'New assignment','node'=>3],
        ['label'=>'Archive','reason'=>'Removed'],
    ],8,true);
    checkPublication(Field::changedPages([],8,true)==='', 'no empty list');
    checkPublication(!str_contains(Field::changedPages($changed,8,false),'<a '), 'no edit links in read-only view');
    $states['empty'] = Field::publishActions($server,$player,null);
    $activeBefore = $server->activeVersion;
    checkPublication(\Systopic\Signage\Tables\Players\Operator::assign($player,'node','2',[], $pages) === null, 'assign the selected page');
    $node = $player->relationId('node');
    checkPublication($node === 2 && $server->activeVersion === $activeBefore, 'assignment does not switch playback');
    $states['assigned'] = Field::progress($expired, 'fluxo-1001',
        ['file','CMS · Assigned page',$pages->pages[$node]['label'],Field::lastSaved($pages->pages[$node]),'warning'],
        ['monitor-play','PLAYER · Insel 02','Playing v8','Insel 02','done'],true,1,Field::publishActions($server,$player,$node));
    $states['address'] = Field::readonly('Reported address','/insel_02/');
    ob_start();
    include __DIR__.'/../../panels/admin/015_signage/010_devices/assignment.tpl.php';
    $states['savedAssignment'] = ob_get_clean();
    file_put_contents($argv[2], json_encode($states,JSON_THROW_ON_ERROR));
}
echo "PASS server publication scope, observation times, controls and escaping\n";
