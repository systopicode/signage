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

    public static function request(Server $server, Version $version, bool $activate): ?string
    {
        if (!self::required($server)) return null;
        $now = time();
        $body = json_encode([
            'purpose'=>'signage.publication', 'actor'=>Session::id(),
            'id'=>bin2hex(random_bytes(16)), 'server'=>(int)$server->id,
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

    public static function proof(Server $server): ?array
    {
        $body = @file_get_contents(self::path($server).'/request.json');
        if (!$body) return null;
        try {
            $data = json_decode($body,true,8,JSON_THROW_ON_ERROR);
            if (($data['expires']??0)<=time() || ($data['version']??0)!==(int)$server->deliverVersion?->number
                || ($data['contentHash']??'')!==(string)$server->deliverVersion?->manifestHash
                || ($data['action']==='publish' && (int)$server->activateVersion?->number!==$data['version'])) return null;
            $proof=Approval::proof($body);
            return $proof ? ['payload'=>base64_encode($body),'approval'=>$proof] : null;
        } catch (\RuntimeException|\JsonException) {
            return null;
        }
    }
}
