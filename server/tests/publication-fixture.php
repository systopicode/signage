<?php
declare(strict_types=1);

use Systopic\Signage\Gui\ServerState;
use Systopic\Signage\Hub\Endpoint;
use Systopic\Signage\Hub\Intake;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Servers\Operator;
use Systopic\Signage\Tables\Versions\Model as Version;
use Systopic\System\Auth\Approval;
use Systopic\System\Auth\LocalApprovals;

if (PHP_SAPI !== 'cli' || !str_starts_with(basename(getcwd()),'fluxo-approval-')) exit(1);
require getenv('FLUXO_WEBAUTHN_AUTOLOAD');

class fs {
    public static string $projectRoot;
    public static function toNative($path) { return $path; }
}
class FixtureSession {
    public static function id(): int { return 5; }
    public static function current(): object {
        return (object)['id'=>5,'user'=>(object)['email'=>'admin@example.invalid'],'isActive'=>true,'recovery'=>false,'writeGroupIds'=>[]];
    }
    public static function hasRole(string $role): bool { return $role==='cmsAdmin'; }
}
class_alias(FixtureSession::class, 'Systopic\System\Auth\Session');
fs::$projectRoot = getcwd();
LocalApprovals::boot(getcwd());
$server = Server::withId(2);
$server->name = 'fluxo-1001';
$server->key = str_repeat('b',32);
$version = Version::withId(4);
$version->number = 4;
$version->manifestHash = str_repeat($argv[1]==='changed'?'d':'a',64);
$version->server = $server;
$server->activateVersion = $server->deliverVersion = $version;
$report = ['active'=>3,'contentOnly'=>true,'projectFingerprint'=>$argv[1]==='wrong-key'?str_repeat('c',64):Approval::projectFingerprint()];
Intake::take($server,$report,static fn($n)=>null,[],[],new DateTimeImmutable);
if ($argv[1]==='request' && ($problem=Operator::activate($server,$version))) throw new RuntimeException($problem);
$result = Endpoint::instructions($server);
$body = file_get_contents('var/signage/approvals/2/request.json');
$ref = hash('sha256',$body);
echo json_encode(['status'=>(new ServerState($server))->progress()['status'],'activate'=>$result['activate'],
    'deliver'=>$result['deliver']['version']??null,'proof'=>$result['publicationApproval']['approval']??null,
    'request'=>'5.'.$ref.'.'.LocalApprovals::directTag(5,$ref).'.queued'],JSON_THROW_ON_ERROR);
