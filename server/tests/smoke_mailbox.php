<?php
declare(strict_types=1);

use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\Endpoint;
use Systopic\Signage\Tables\Servers\Operator;
use Systopic\Signage\Tables\Versions\Model as Version;
use Systopic\Signage\Hub\Intake;
use Systopic\System\Auth\ApprovalPolicy;
use Systopic\Signage\Hub\Maintenance;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

// Only use a fresh, disposable directory. No CMS login or project data.
class fs {
    public static function cwd(): string { return __DIR__; }
    public static string $projectRoot;
    public static function toNative(string $path): string { return $path; }
}
if (PHP_SAPI !== 'cli') exit(1);
// The only substitute is the signed-in test identity. Use the same authority
// and request validation as the CMS, with a temporary, local project key.
final class TestSession {
    public static function active(): bool { return true; }
    public static function isSuperuser(): bool { return false; }
    public static function id(): int { return 5; }
    public static function hasRole(string $role): bool { return $role==='cmsAdmin'; }
    public static function current(): object {
        return (object)['id'=>5,'isActive'=>true,'recovery'=>false,'writeGroupIds'=>[]];
    }
}
class_alias(TestSession::class, 'Systopic\\System\\Auth\\Session');
putenv('FLUXO_APPROVAL_GROUPS');
require $argv[1];
fs::$projectRoot = $argv[2];
if (!mkdir(fs::$projectRoot, 0700)) throw new RuntimeException('Expected a new fixture directory.');
$system=dirname((new ReflectionClass(\Systopic\System\Auth\LocalApprovals::class))->getFileName(),3);
require_once $system.'/approvals/Authority.php';
$dir=fs::$projectRoot.'/.authority.approvals';
mkdir($dir,0700);
$pair=sodium_crypto_sign_keypair();
$public=bin2hex(sodium_crypto_sign_publickey($pair));
file_put_contents($dir.'/sign.key',sodium_crypto_sign_secretkey($pair));
file_put_contents($dir.'/public.key',$public);
file_put_contents($dir.'/url','https://fixture.invalid/fluxo-approvals/');
file_put_contents($dir.'/rights.json',json_encode([5=>($argv[3] ?? '') === 'rollout'
    ? ['deliver','publish'] : array_merge(Maintenance::ACTIONS, ['signage.manage','signage.remove'])]));
$store=new \Systopic\System\Approvals\Authority($dir);
$store->initializeTrust();
$device=$store->enroll(5,'test','test','test','test');
$store->decide(5,'office','approve',$device);
\Systopic\System\Auth\LocalApprovals::boot(fs::$projectRoot);
$shot = ['purpose'=>'signage.maintenance','action'=>'screenshot','parameters'=>[]];
$turn = ['purpose'=>'signage.maintenance','action'=>'display','parameters'=>['mode'=>'auto','rotation'=>'1']];
foreach (['FLUXO_APPROVAL_STRICT','FLUXO_APPROVAL_ORIGIN'] as $setting) {
    $old = getenv($setting);
    putenv($setting.'=1');
    if (ApprovalPolicy::browserOnly($shot,null) || ApprovalPolicy::browserOnly($turn,'auto')) {
        throw new RuntimeException('Strict or external approval skipped');
    }
    putenv($old===false ? $setting : $setting.'='.$old);
}
$change=$turn;
$change['parameters']['confirmation']='passkey';
if (ApprovalPolicy::browserOnly($change,'auto') || ApprovalPolicy::routineMaintenance($change)
    || ApprovalPolicy::routineMaintenance(['purpose'=>'signage.maintenance','action'=>'label','parameters'=>['name'=>'Test']])
    || ApprovalPolicy::browserOnly($turn,null) || ApprovalPolicy::browserOnly($turn,'1920x1080:60000')
    || ApprovalPolicy::browserOnly(['parameters'=>['url'=>'https://example.invalid/']]+$shot,null)
    || ApprovalPolicy::browserOnly(['purpose'=>'system.action']+$shot,null)) {
    throw new RuntimeException('Browser-only scope widened');
}
$server = Server::withId(7);
if (($argv[3] ?? '') === 'rollout') {
    $server->key = Operator::newKey();
    $server->name = 'Test SERVER';
    $state = new ServerState($server);
    $report = static function (array $held, int $active) use ($server): void {
        Intake::take($server, ['contentOnly'=>true, 'versions'=>$held, 'active'=>$active],
            static fn(int $v) => null, [], [], new DateTimeImmutable);
    };
    $report([8], 8);
    $version = Version::withId(9);
    $version->server = $server;
    $version->number = 9;
    $version->manifestHash = hash('sha256','test');
    $confirm = static function (?string $error, bool $play) use ($server,$store,$device,$state): void {
        if ($error !== null) throw new RuntimeException($error);
        $before = Endpoint::instructions($server);
        $pending = $store->listFor(5,$device)['requests'];
        if ($before['deliver'] || $before['activate'] || count($pending)!==1 || $state->progress()['status']!=='pending')
            throw new RuntimeException('Expected a pending request and no unsigned instructions.');
        $store->decide(5,$device,'sign',$pending[0]['id']);
        $after = Endpoint::instructions($server);
        if (!$after['publicationApproval'] || $after['deliver']['version'] !== 9 || $after['activate'] !== ($play ? 9 : null))
            throw new RuntimeException('Incorrect signed delivery or activation.');
    };
    Operator::assign($server, 'autoActivate', '0', []);
    $server->activateVersion = Version::withId(8);
    $confirm(Operator::deliver($server,$version), false);
    Operator::assign($server, 'autoActivate', '1', []);
    $confirm(Operator::deliver($server,$version,stageOnly:true), false);
    $report([8,9], 8);
    if (!$state->progress()['canActivate'] || Endpoint::instructions($server)['activate'] !== null)
        throw new RuntimeException('Expected verified version on hold.');
    $confirm(Operator::activate($server,$version), true);
    $report([9], 9);
    if ($state->progress()['pending']) throw new RuntimeException('Activation not reflected.');
    $report([8], 8);
    $confirm(Operator::deliver($server,$version), true);
    require __DIR__.'/standalone-release.php';
    echo "PASS signed manual delivery, retry after policy change, activation and automatic playback\n";
    exit;
}
$player = Player::withId(8);
$player->server = $server;
$player->key = 'island3';
$player->name = 'Insel 03';
$window = json_decode(Maintenance::setup($server), true) + ['id' => bin2hex(random_bytes(16)), 'until' => time()+120, 'player' => '1003'];
$report = ['contentOnly' => true, 'maintenanceGrant' => $window,
    'screenshotRoutes' => ['server' => '1001', 'players' => [hash('sha256', $player->key) => '1003']],
    'players' => ['island3' => ['online' => true, 'playback_controls' => true, 'pointer_visible' => false]]];
Intake::take($server, $report, static fn(int $v) => null, [$player], [], new DateTimeImmutable);
$endpoint = new ReflectionClass(\Systopic\Signage\Hub\Endpoint::class);
$keyMethod = $endpoint->getMethod('includeControlKey');
$response = ['server'=>['id'=>7]];
$keyMethod->invokeArgs(null,[&$response,$server]);
if (isset($response['server']['controlKey'])) throw new RuntimeException('Unexpected key material');
$_SERVER['HTTP_X_FLUXO_CONTROL']='1';
$keyMethod->invokeArgs(null,[&$response,$server]);
unset($_SERVER['HTTP_X_FLUXO_CONTROL']);
if (($response['server']['controlKey'] ?? null) !== $window['key']) throw new RuntimeException('Missing public key');
$fields = $endpoint->getMethod('reportFields')->invoke(null,['contentOnly'=>true,'remoteControl'=>$window]);
if (($fields['remoteControl'] ?? null) !== Maintenance::remote($window)) throw new RuntimeException('Missing remote controls');
$modes = [['key' => '1920x1080:1114636288', 'width' => 1920, 'height' => 1080, 'millihertz' => 60000]];
$key = Maintenance::matchMode($modes, '1920', '1080', '60,000');
if ($key !== $modes[0]['key'] || Maintenance::matchMode($modes, '1920', '1080', '59.94') !== ''
    || Maintenance::matchMode($modes, '0', '1080', '60') !== '') throw new RuntimeException('Unexpected mode.');
$server->report = new \Systopic\Db\Type\Text(json_encode(['maintenanceGrant'=>null,'remoteControl'=>Maintenance::remote($window)]+$server->reported));
$player->report = new \Systopic\Db\Type\Text(json_encode(['display_modes'=>$modes,'display_rotation'=>0]+$player->reported));
$orders = [];
foreach (['scrollOn', 'scrollOff', 'pointerOn', 'pointerOff', 'reload', 'play', 'label', 'display', 'startDemo', 'endDemo'] as $action) {
    $parameters = match ($action) {
        'display' => ['mode'=>$key,'rotation'=>'1'],
        'label' => ['name'=>'Gallery screen'],
        default => [],
    };
    $id = Maintenance::queue($player, 5, $action, $parameters);
    if ($player->name !== 'Insel 03') throw new RuntimeException('Device order changed CMS display name.');
    if (Maintenance::order($server)!==null) throw new RuntimeException('An unsigned order was delivered.');
    $pending=$store->listFor(5,$device)['requests'];
    if (count($pending)!==1) throw new RuntimeException('Expected exactly one pending approval.');
    $store->decide(5,$device,'sign',$pending[0]['id']);
    $orders[] = Maintenance::order($server);
    if (Maintenance::view($player, 6) !== null || !Maintenance::complete($server, $id, true, '')) {
        throw new RuntimeException('Mailbox result isolation or acknowledgement failed.');
    }
    if ($action === 'pointerOff') {
        $values=Maintenance::view($player,5)['values'];
        if (($values['page_scrolling'] ?? null)!==false) throw new RuntimeException('Lost acknowledged scroll setting during pointer change');
        $player->report=new \Systopic\Db\Type\Text(json_encode(['page_scrolling'=>false,'pointer_visible'=>false]+$player->reported));
        if (Maintenance::view($player,5)['values']) throw new RuntimeException('Confirmed settings not retired');
    }
    if (in_array($action, ['display','label'], true)) {
        $before=$player->report;
        if (Maintenance::view($player,5)['state'] !== 'applied' || Maintenance::order($server) !== null)
            throw new RuntimeException('Wrong acknowledgement state or requeued '.$action);
        if ($action==='label' && (Maintenance::view($player,5)['values']['label'] ?? null)!==$parameters['name'])
            throw new RuntimeException('Confirmed PLAYER name missing');
        if ($action === 'display') {
            $player->report=new \Systopic\Db\Type\Text(json_encode(['preferred_display_mode'=>$key]+$player->reported));
            if (Maintenance::view($player,5)['values'] !== ['display_rotation'=>1]) throw new RuntimeException('Keep only confirmed rotation until reported');
        }
        $change=$action==='display'?['display_rotation'=>1]:['label'=>$parameters['name']];
        $player->report=new \Systopic\Db\Type\Text(json_encode($change+$player->reported));
        if (Maintenance::view($player,5)['state'] !== 'applied') throw new RuntimeException('Missing confirmation for '.$action);
        $player->report=$before;
        if (Maintenance::view($player,5)['state'] !== 'applied' || Maintenance::view($player,5)['values']) throw new RuntimeException('Reopened old order '.$action.json_encode(Maintenance::view($player,5)['values']));
    }
}
if (in_array($argv[3] ?? '', ['usb','usb-hub'],true)) {
    $server->key = 'test-server';
    $server->report = new \Systopic\Db\Type\Text(json_encode(['maintenanceGrant'=>null,'remoteControl'=>Maintenance::remote($window)]+$server->reported));
    foreach (['PLAYER'=>$player,'SERVER'=>$server] as $role=>$unit) {
        $usb = ['role'=>$role,'port'=>'2-1.3','model'=>'abcd:1234','instance'=>str_repeat('e',64),'operation'=>'Allow USB input'];
        if ($argv[3] === 'usb-hub' && $role === 'PLAYER') {
            $usb = ['port'=>'6-1','model'=>'1a40:0201','operation'=>'Allow PLAYER USB hub'] + $usb;
        }
        $unit->report = new \Systopic\Db\Type\Text(json_encode(['usbInputs'=>[$usb]]+$unit->reported));
        try {
            Maintenance::usb($unit,5,str_repeat('b',64),$usb['operation']);
            throw new LogicException('Stale attachment accepted');
        } catch (RuntimeException $error) {
            if (!str_contains($error->getMessage(),'USB input changed')) throw $error;
        }
        $id = Maintenance::usb($unit,5,$usb['instance'],$usb['operation']);
        $pending = $store->listFor(5,$device)['requests'];
        if (count($pending)!==1 || Maintenance::order($server)!==null) throw new RuntimeException('USB needs approval');
        $store->decide(5,$device,'sign',$pending[0]['id']);
        $order = Maintenance::order($server);
        $command = json_decode(base64_decode($order['payload']),true);
        if (ApprovalPolicy::browserOnly($command,null) || $command['parameters']!=$usb
            || Maintenance::view($unit,6) || !Maintenance::complete($server,$id,true,'')
            || Maintenance::view($unit,5)['state']!=='applied') throw new RuntimeException('USB confirmation missing');
        $updated = array_replace($usb, ['operation'=>str_replace('Allow ', 'Block ', $usb['operation'])]);
        if (Maintenance::view($unit,5)['values']['usbInputs'] !== [$updated]) throw new RuntimeException('USB acknowledgement missing');
        $unit->report = new \Systopic\Db\Type\Text(json_encode(['usbInputs'=>[['instance'=>str_repeat('c',64)]+$usb]]+$unit->reported));
        if (isset(Maintenance::view($unit,5)['values']['usbInputs'])) throw new RuntimeException('Different attachment');
        $unit->report = new \Systopic\Db\Type\Text(json_encode(['usbInputs'=>[$updated]]+$unit->reported));
        if (Maintenance::view($unit,5)['state']!=='applied') throw new RuntimeException('USB result');
        $orders[] = $order;
    }
    $server->report = new \Systopic\Db\Type\Text(json_encode(['remoteControl'=>Maintenance::remote($window)+['canRevoke'=>true]]+$server->reported));
    try {
        Maintenance::revoke($server,5,'expired-binding');
        throw new RuntimeException('Stale binding accepted');
    } catch (RuntimeException $error) {
        if (!str_contains($error->getMessage(), 'current maintenance')) throw $error;
    }
    $settings=['name'=>'Gallery','verified'=>[['player'=>'1003','fingerprint'=>str_repeat('b',64)]],'feeds'=>[],'websites'=>[],
        'internet'=>[['instance'=>str_repeat('e',64),'address'=>'192.168.10.5']]];
    $grantId = str_repeat('a',32);
    $server->report=new \Systopic\Db\Type\Text(json_encode(['maintenanceGrant'=>['id'=>$grantId]+$window,
        'remoteControl'=>['settings'=>$settings]+$server->reported['remoteControl']]+$server->reported));
    foreach ([
        'Save SERVER name'=>['name'=>'Gallery SERVER'],
        'Save feed'=>['name'=>'news','url'=>'https://news.example.org/news.json','minutes'=>'15'],
        'Set PLAYER website'=>['player'=>'1003','url'=>'https://gallery.example.org/','hosts'=>'images.example.org','fingerprint'=>str_repeat('b',64)],
        'Remove PLAYER website'=>['player'=>'1003'],
        'Remove feed'=>['name'=>'news'],
        'Revoke internet access'=>$settings['internet'][0],
        'End extended maintenance'=>['player'=>'1003','window'=>$grantId],
    ] as $op=>$input) {
        $id=Maintenance::configure($server,5,$window['id'],$op,$input);
        $pending=$store->listFor(5,$device)['requests'];
        if(count($pending)!==1 || Maintenance::order($server)!==null) throw new RuntimeException('Missing passkey gate');
        $store->decide(5,$device,'sign',$pending[0]['id']);
        $order=Maintenance::order($server);
        if (!$order || ApprovalPolicy::browserOnly(json_decode(base64_decode($order['payload']),true),null)
            || !Maintenance::complete($server,$id,true,'')) throw new RuntimeException('Unexpected configuration result');
        if ($op==='Save SERVER name' && (Maintenance::view($server,5)['values']['serverName'] ?? null)!==$input['name'])
            throw new RuntimeException('Confirmed SERVER name missing');
        $orders[]=$order;
    }
    foreach ([$player,$server] as $unit) {
        $site = $unit === $server;
        $id = Maintenance::disconnect($unit,5);
        $pending = $store->listFor(5,$device)['requests'];
        $calls = 0;
        $remove = static function ($target) use (&$calls,$unit) {
            ++$calls;
            return $target === ['id'=>(int)$unit->id, 'digest'=>hash('sha256',(string)$unit->key)];
        };
        if (count($pending)!==1 || Maintenance::order($server) || Maintenance::complete($server,$id,true,'',$remove,$site)
            || $calls) throw new RuntimeException('Unexpected unsigned removal');
        $store->decide(5,$device,'sign',$pending[0]['id']);
        $orders[]=Maintenance::order($server);
        if (!Maintenance::order($server) || Maintenance::complete($server,$id,true,'',$remove,!$site)
            || !Maintenance::complete($server,$id,true,'',$remove,$site)
            || Maintenance::complete($server,$id,true,'',$remove,$site) || $calls!==1) throw new RuntimeException('Removal scope');
    }
    $id=Maintenance::revoke($server,5,$window['id']);
    $pending=$store->listFor(5,$device)['requests'];
    if (count($pending)!==1 || Maintenance::order($server)!==null) throw new RuntimeException('Expected revoke approval');
    $store->decide(5,$device,'sign',$pending[0]['id']);
    $orders[]=Maintenance::order($server);
}
echo json_encode([$window, $orders, $public], JSON_THROW_ON_ERROR);
