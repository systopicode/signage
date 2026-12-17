<?php
declare(strict_types=1);

namespace Systopic\Signage\Hub;

use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Files;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Versions\Model as Version;
use Systopic\System\Auth\Approval;
use Systopic\System\Auth\Session;

final class PublicationApproval
{
    private static function path(Server $server): string
    {
        return Builder::workDir().'/approvals/'.(int)$server->id;
    }

    public static function required(Server $server): bool
    {
        return $server->contentOnly || Approval::required();
    }

    public static function keyIssue(Server $server): ?string
    {
        $fingerprint = $server->reported['projectFingerprint'] ?? null;
        if ($fingerprint === null || !self::required($server)) return null; // Earlier agents still verify signatures.
        if ($fingerprint === 'missing') return 'The SERVER needs the public project key. Ask the installer to verify it in Sign-in & Security and install it on the SERVER.';
        if ($fingerprint !== Approval::projectFingerprint()) return 'The SERVER and CMS have different project keys. Ask the installer to verify the project before publishing.';
        return null;
    }

    public static function request(Server $server, Version $version, bool $activate): ?string
    {
        if (!self::required($server)) return null;
        if ($issue = self::keyIssue($server)) return $issue;
        $now = time();
        $body = json_encode([
            'purpose'=>'signage.publication', 'actor'=>Session::id(),
            'id'=>bin2hex(random_bytes(16)), 'server'=>(int)$server->id,
            ...(\Systopic\System\Auth\LocalApprovals::enabled() ? ['serverName'=>mb_substr((string)$server->name,0,64)] : []),
            'target'=>hash('sha256',(string)$server->key),
            'action'=>$activate ? 'publish' : 'deliver', 'version'=>(int)$version->number,
            'contentHash'=>(string)$version->manifestHash, 'issued'=>$now, 'expires'=>$now+120,
        ],JSON_THROW_ON_ERROR);
        try {
            Approval::submit($body);
            $dir = self::path($server);
            Files::exclusively($dir,static fn()=>Files::write($dir.'/request.json',$body));
        } catch (\RuntimeException|\JsonException $error) {
            return $error->getMessage();
        }
        return null;
    }

    private static function current(Server $server): ?string
    {
        $body = @file_get_contents(self::path($server).'/request.json');
        if (!$body) return null;
        $data = json_decode($body,true,8,JSON_THROW_ON_ERROR);
        if (($data['purpose']??null)!=='signage.publication' || ($data['server']??0)!==(int)$server->id
            || ($data['target']??null)!==hash('sha256',(string)$server->key)
            || ($data['expires']??0)<=time() || ($data['version']??0)!==(int)$server->deliverVersion?->number
            || ($data['contentHash']??'')!==(string)$server->deliverVersion?->manifestHash
            || !in_array($data['action']??null,['publish','deliver'],true)
            || ($data['action']==='publish' && (int)$server->activateVersion?->number!==$data['version'])) return null;
        return $body;
    }

    public static function status(Server $server): string
    {
        if (!self::required($server)) return 'unsigned';
        try {
            $body = self::current($server);
            if (!$body) return 'expired';
            if (json_decode($body,true,8,JSON_THROW_ON_ERROR)['action']==='deliver') return 'delivery';
            return Approval::decision($body);
        } catch (\RuntimeException|\JsonException) {
            return 'unavailable';
        }
    }

    public static function proof(Server $server): ?array
    {
        try {
            $body = self::current($server);
            if (!$body || self::keyIssue($server)) return null;
            $proof=Approval::proof($body);
            return $proof ? ['payload'=>base64_encode($body),'approval'=>$proof] : null;
        } catch (\RuntimeException|\JsonException) {
            return null;
        }
    }
}
