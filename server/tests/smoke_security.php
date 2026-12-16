<?php
declare(strict_types=1);

use Systopic\Signage\Hub\SecurityLog;
use Systopic\Signage\Hub\Endpoint;
use Systopic\System\Maintenance\Runner;

require $argv[1];
class fs {
    public static string $projectRoot;
    public static function toNative($path) { return $path; }
}
fs::$projectRoot = sys_get_temp_dir() . '/signage-security-' . bin2hex(random_bytes(10));
$dir = fs::$projectRoot . '/var/signage/denials';
function check($ok) { if (!$ok) throw new RuntimeException('Unexpected log result'); }
try {
    $id = str_repeat('a', 64);
    $now = time()*1000000;
    $rows = [[$now-86400000000,'ssh','::1'], [$now,'wan','192.0.2.1']];
    $packet = compact('id', 'rows');
    $fields = (new ReflectionMethod(Endpoint::class, 'reportFields'))->invoke(null, ['contentOnly'=>true, 'denials'=>$packet]);
    check(!isset($fields['denials']));
    foreach (['bad', 12, [], 'invalid IP', '<img>'] as $bad) {
        check(SecurityLog::receive(1, ['id'=>$id, 'rows'=>[[$now,'wan',$bad]]]) === null);
    }
    check(SecurityLog::receive(1, $packet) === $id);
    check(SecurityLog::receive(1, $packet) === $id);
    check(SecurityLog::latest(1) === array_reverse($rows) && SecurityLog::latest(2) === []);
    $expired = "$dir/1-2001-01-01.jsonl";
    touch($expired);
    $cleanup = Runner::jobs()['signage-access']['run'];
    check($cleanup(true, 5, microtime(true)+1)['count'] === 1 && file_exists($expired));
    check($cleanup(false, 5, microtime(true)+1)['count'] === 1 && !file_exists($expired));
    check(count(SecurityLog::latest(1)) === 2);
    echo "PASS private denied access · validation, retry, server isolation, retention\n";
} finally {
    foreach (glob("$dir/*") as $path) unlink($path);
    foreach ([$dir, dirname($dir), dirname($dir,2), fs::$projectRoot] as $path) if (is_dir($path)) rmdir($path);
}
