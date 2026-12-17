<?php
declare(strict_types=1);
// Render the actual device templates against a disposable, signed mailbox.
use Systopic\Signage\Hub\Maintenance;
use Systopic\Signage\Queries\Devices\Devices;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\Db\Type\Text;

if (PHP_SAPI !== 'cli') exit(1);
class http { static function put($key) {return null;}  public static string $root = '/test/', $siteUrl = 'https://fixture.invalid/', $siteRoot = '/test/'; }
class AdminFixture {}
class ActivityFixture { static function commandsOf(...$args): array { return []; } }
class_alias(AdminFixture::class, 'Systopic\System\Panels\Root\Admin\Panel');
class_alias(ActivityFixture::class, 'Systopic\Signage\Queries\Activity\Activity');
ob_start();
require __DIR__.'/smoke_mailbox.php';
ob_end_clean();
require dirname(__DIR__,2).'/panels/admin/015_signage/panel.php';
require __DIR__.'/device-diff.php';
$panel = new class extends DeviceDiff {
    public ?string $standaloneLink = null;
    public $player, $server, $devices, $pages, $versions, $scope, $action, $screenshotOrder;
    public string $href = '/test/admin/signage/devices/', $advancedGroup = '';
    function render($name): string {
        // PanelNode::render binds the legacy template variable by reference.
        $state = &$GLOBALS['state'];
        $state = new stdClass();
        ob_start();
        include dirname(__DIR__,2).'/panels/admin/015_signage/010_devices/'.$name.'.tpl.php';
        return ob_get_clean();
    }
    function withView($name, $render=null) {
        $GLOBALS['state'] = new stdClass();
        if ($render && $this->layers) $this->slot($name, $render);
        elseif ($render) $render($this);
        elseif (!in_array($name, ['events','denials'], true)) echo $this->render($name);
    }
    function serversById() { return [7=>$this->server]; }
    function hubsById() { return []; }
    function changes(...$args) { return []; }
    function manifests(...$args) { return []; }
    function reportedPage(...$args) { return 'Insel 03'; }
    function publicationStatus(...$args) { return 'Playing v10'; }
    function link($kind,$id) { return $this->href."?$kind=$id"; }
};
$panel->server=$server;
$panel->player=$player;
$panel->devices=new Devices();
(new ReflectionProperty(Devices::class,'players'))->setValue($panel->devices, [7=>[$player]]);
$panel->pages=new PageChoice();
$panel->versions=new Versions();
$server->name='Museum';
$server->key='fixture-key';
$readings=['temperatureC'=>82,'integrity'=>'unchanged','overview'=>['memory'=>'380 / 4096 MiB','uptime'=>'0 d 4 h 27 min','usb'=>'Hub, Input'],
    'disk'=>['total'=>32<<30,'used'=>30<<30,'free'=>1<<30]];
$report += ['softwareVersion'=>'0.1.72','active'=>10,'vpnAddress'=>'10.26.5.12'] + $readings;
$readings += ['softwareVersion'=>'0.1.21','softwarePackage'=>'DEB'];
$player->report=new Text(json_encode(array_replace($player->reported,$readings,['url'=>'/insel_03/','label'=>'Insel 03','page_scrolling'=>true,'pointer_visible'=>false,
    'display_modes'=>array_merge($modes, [
        ['key'=>'2560x1440:59950','width'=>2560,'height'=>1440,'millihertz'=>59950],
        ['key'=>'2560x1440:60000','width'=>2560,'height'=>1440,'millihertz'=>60000],
    ]),'display'=>'2560x1440@59.95','preferred_display_mode'=>'2560x1440:59950',
    'playback_area'=>['width'=>1440,'height'=>2560],'display_rotation'=>1,'rotation'=>'right'])));
$update = static function($grant) use($server,$report) {
    $server->report=new Text(json_encode(['maintenanceGrant'=>$grant]+$report, JSON_THROW_ON_ERROR));
};
$update(null);
$views=['locked'=>$panel->render('player'),'server'=>$panel->render('server')];
$player->node=\Systopic\System\Tables\Nodes\Model::withId(3);
$panel->pages->pages[3]=['node'=>3, 'label'=>'Insel 03', 'parent'=>0, 'depth'=>0];
$views['assignedServer']=$panel->render('server');
$player->node=null;
$player->server = null;
$views['standalone'] = $panel->render('player');
$player->server = $server;
$server->report = new Text(json_encode(['error'=>'Transfer interrupted'] + $report));
$views['deliveryError'] = $panel->render('server');
$server->report = new Text(json_encode(['screenshotRoutes'=>null] + $report));
$views['missingIdentity'] = $panel->render('player');
$update(null);
$debReport = $player->report;
$player->report = new Text(json_encode(['softwarePackage'=>'APK'] + $player->reported));
$views['previousServer'] = $panel->render('player');
$server->report = new Text(json_encode(['softwareVersion'=>'0.1.80'] + $report));
$views['androidPlayer'] = $panel->render('player');
$player->report = new Text(json_encode(['softwarePackage'=>'DEB', 'softwareVersion'=>'0.1.25'] + $player->reported));
$views['linuxConfig'] = $panel->render('player');
$player->report = $debReport;
$update(null);
$lastSeen = $player->lastSeen;
$player->lastSeen = new DateTimeImmutable('-5 minutes');
$views['offlinePlayer'] = $panel->render('player');
$views['offlineList'] = $panel->render('server');
$player->lastSeen = null;
$views['unseenPlayer'] = $panel->render('player');
$player->lastSeen = $lastSeen;
$serverLastSeen = $server->lastSeen;
$server->lastSeen = new DateTimeImmutable('-5 minutes');
$views['offlineServer'] = $panel->render('server');
$server->lastSeen = null;
$views['unseenServer'] = $panel->render('server');
$server->lastSeen = $serverLastSeen;
$lastReport = $player->report;
$player->report = new Text(json_encode(['temperatureC'=>40, 'overview'=>['memory'=>'3206 / 3911 MiB'],
    'disk'=>['total'=>30406438912, 'used'=>3331956736, 'free'=>26728275968]] + $player->reported));
$views['healthyPlayer'] = $panel->render('player');
$player->report = $lastReport;
$update($window);
$player->report = new Text(json_encode(['projectFingerprint'=>'missing'] + $player->reported));
if (Maintenance::target($player)) throw new RuntimeException('Missing PLAYER project key');
$views['missingProject']=$panel->render('player');
$player->report = new Text(json_encode(['projectFingerprint'=>str_repeat('f',64)] + $player->reported));
$server->report = new Text(json_encode(['projectFingerprint'=>str_repeat('a',64)] + $server->reported));
if (Maintenance::target($player)) throw new RuntimeException('Different PLAYER project key');
$player->report = $lastReport;
$update(array_replace($window,['player'=>'1004']));
$views['wrong']=$panel->render('player');
if (Maintenance::target($player)) throw new RuntimeException('Wrong PLAYER');
$update(array_replace($window,['key'=>str_repeat('a',64)]));
if (Maintenance::target($player)) throw new RuntimeException('Mismatched key');
$update(array_replace($window,['until'=>time()-1]));
if (Maintenance::target($player)) throw new RuntimeException('Expired grant');
$server->report=new Text(json_encode(['maintenanceGrant'=>null,'remoteControl'=>array_replace(Maintenance::remote($window),['id'=>bin2hex(random_bytes(16))])]+$report, JSON_THROW_ON_ERROR));
if (empty(Maintenance::target($player)['routine'])) throw new RuntimeException('Routine controls unavailable');
foreach (['label'=>[], 'display'=>['mode'=>'custom','rotation'=>'1'], 'scrollOn'=>['unexpected'=>1]] as $operation=>$parameters) {
    try {
        Maintenance::queue($player,5,$operation,$parameters);
        throw new LogicException('Routine access exceeded');
    } catch (RuntimeException $error) {
        if (!str_contains($error->getMessage(),'extended maintenance')) throw $error;
    }
}
$usb = ['port'=>'2-1.3','model'=>'abcd:1234','instance'=>str_repeat('e',64),'operation'=>'Allow USB input'];
$savedPlayer = $player->report;
$savedServer = $server->report;
$player->report = new Text(json_encode(['usbInputs'=>[['role'=>'PLAYER']+$usb]]+$player->reported));
$server->report = new Text(json_encode(['usbInputs'=>[['role'=>'SERVER']+$usb]]+$server->reported));
$views['usbPlayer']=$panel->render('player');
$views['usbServer']=$panel->render('server');
$player->report=$savedPlayer;
$server->report=$savedServer;
$views['routine']=$panel->render('player');
$second = \Systopic\Signage\Tables\Players\Model::withId(9);
$second->server=$server;
$second->name='Insel 04';
$second->key='island4';
$second->lastSeen=$player->lastSeen;
$second->report=$player->report;
$many=$server->reported;
$many['remoteControl']['canRevoke']=true;
$many['remoteControl']['settings']=['name'=>'Gallery SERVER','verified'=>[['player'=>'1003','fingerprint'=>str_repeat('a',64)],['player'=>'1004','fingerprint'=>str_repeat('b',64)]],
    'feeds'=>[['name'=>'weather','host'=>'weather.example.org','minutes'=>15,'failed'=>false]],
    'websites'=>[['player'=>'1003','host'=>'gallery.example.org','stale'=>false]],
    'internet'=>[['instance'=>str_repeat('c',64),'address'=>'192.168.10.5']]];
$many['maintenanceGrant']=$window;
$many['screenshotRoutes']['players'][hash('sha256','island4')]='1004';
$server->report=new Text(json_encode($many));
$property=new ReflectionProperty(Devices::class,'players');
$property->setValue($panel->devices,[7=>[$player,$second]]);
$views['several']=$panel->render('server');
$property->setValue($panel->devices,[7=>[$player]]);
$server->report=$savedServer;
$update($window);
$views['active']=$panel->render('player');
foreach (['player','server'] as $kind) {
    $unit = $panel->$kind;
    $last = $unit->lastSeen;
    $views[$kind.'Initial'] = $panel->capture($kind);
    $unit->lastSeen = new DateTimeImmutable('+3 seconds');
    $views[$kind.'Heartbeat'] = $panel->capture($kind);
    $views[$kind.'Unchanged'] = $panel->capture($kind);
    $unit->lastSeen = $last;
}
$savedPlayerReport=$player->reported;
foreach (['normal','right','inverted','left'] as $turn=>$label) {
    $player->report=new Text(json_encode(['rotation'=>$label,'display_rotation'=>$turn]+$savedPlayerReport));
    $views['turn'.$turn]=$panel->render('player');
}
$player->report=new Text(json_encode(['rotation'=>'Portrait · 270°','display_rotation'=>3,'preferred_display_mode'=>null]+$savedPlayerReport));
$views['auto']=$panel->render('player');
$player->report=$savedPlayer;
$views['activeServer']=$panel->render('server');
$id=Maintenance::queue($player,5,'screenshot',[]);
$panel->screenshotOrder=$id;
$views['pending']=$panel->render('player');
$panel->screenshotOrder=null;
if (Maintenance::order($server)!==null) throw new RuntimeException('Unsigned screenshot');
$request=$store->listFor(5,$device)['requests'][0];
$store->decide(5,$device,'sign',$request['id']);
if (!Maintenance::order($server)) throw new RuntimeException('Missing order');
ob_start();
$shot=imagecreatetruecolor(1280,720);
imagefill($shot,0,0,0x1e3944);
imagefilledrectangle($shot,560,355,720,365,0xfcb60c);
imagejpeg($shot);
$image=ob_get_clean();
if (!Maintenance::complete($server,$id,true,$image) || Maintenance::view($player,6)) throw new RuntimeException('Image scope');
$views['result']=$panel->render('player');
$failed=Maintenance::queue($player,5,'screenshot',[]);
$panel->screenshotOrder=$failed;
$views['failing']=$panel->render('player');
$panel->screenshotOrder=null;
if (!Maintenance::complete($server,$failed,false,'')) throw new RuntimeException('Capture failure');
$views['failed']=$panel->render('player');
$update(array_replace($window,['id'=>bin2hex(random_bytes(16))]));
if (Maintenance::view($player,5)) throw new RuntimeException('Previous maintenance image reused');
$server->report=new Text(json_encode($many));
$stop=Maintenance::revoke($server,5,$many['remoteControl']['id']);
$views['revokePending']=$panel->render('server');
if (!Maintenance::complete($server,$stop,true,'')) throw new RuntimeException('Revocation response');
$views['revokeApplied']=$panel->render('server');
$server->key = 'solo-'.bin2hex(random_bytes(13));
$server->report = null;
$player->report = null;
putenv('SIGNAGE_PREVIEW_ORIGIN=https://content.example.net');
putenv('SIGNAGE_PREVIEW_SIGNING_KEY='.bin2hex(random_bytes(32)));
$views['directPlayback'] = $panel->render('player');
if (!str_contains($views['directPlayback'], 'Standalone PLAYER') || str_contains($views['directPlayback'], 'Manual kiosk setup')) {
    throw new RuntimeException('Unexpected standalone controls');
}
echo json_encode($views,JSON_THROW_ON_ERROR);
