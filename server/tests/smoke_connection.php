<?php
declare(strict_types=1);

namespace Systopic\System\Auth {
    final class Session {
        public static bool $admin = true;
        public static function current(): object {
            return (object)['id'=>5, 'user'=>(object)['email'=>'admin@example.test'],
                'isActive'=>true, 'recovery'=>false, 'writeGroupIds'=>[]];
        }
        public static function id(): int { return 5; }
        public static function hasRole(string $role): bool { return self::$admin && $role === 'cmsAdmin'; }
    }
}
namespace {
    use Systopic\System\Auth\{LocalApprovals, Session};
    if (PHP_SAPI !== 'cli') exit;
    require dirname(__DIR__,3).'/system/tests/bootstrap.php';
    const PANEL = __DIR__.'/../../panels/admin/015_signage/010_devices/';
    class http {
        public static function dataset($name, $default) {
            return ['kind'=>'server', 'object_id'=>1][$name] ?? $default;
        }
    }
    class message {
        public static string $last = '';
        public static function error($text) { self::$last = $text; }
    }
    function renderConnection(bool $mayOperate=true): string {
        $e = static fn($value)=>htmlspecialchars($value,ENT_QUOTES);
        ob_start();
        include PANEL.'connection.tpl.php';
        return ob_get_clean();
    }
    session_start();
    $root = sys_get_temp_dir().'/connection-'.bin2hex(random_bytes(6));
    mkdir($root.'/config',0700,true);
    $file = $root.'/config/approvals.setup.json';
    try {
        $settings = ['url'=>'https://example.test/project/fluxo-approvals/', 'actor'=>5,
            'email'=>'admin@example.test', 'expires'=>time()+600, 'digest'=>hash('sha256',random_bytes(32))];
        file_put_contents($file,json_encode($settings));
        LocalApprovals::boot($root);
        $html = renderConnection();
        check('first browser gets setup link without credentials', str_contains($html,'/project/admin/user/security/#approvals')
            && !str_contains($html,'/setup/') && !str_contains($html,'createPairingLink'));
        check('read only has no activation link', !str_contains(renderConnection(false),'href='));
        $panel = new class {
            public string $action='createPairingLink', $kind='server', $advancedGroup='', $updated='';
            public object $devices, $state;
            function updateView($name) { $this->updated=$name; }
            function run() {
                $this->devices = new class { function server($id) { return (object)['id'=>$id]; } };
                $this->state = (object)['id'=>1];
                include PANEL.'actions.php';
            }
        };
        $panel->run();
        check('stale button refreshes the view with the reason', $panel->updated==='main'
            && str_contains(message::$last,'Set up approvals') && !isset($_SESSION['fluxoApprovals']));
        check('no implicit trust',!file_exists($root.'/.authority.approvals'));
        Session::$admin = false;
        check('unrelated users have no setup or link action', !str_contains(renderConnection(),'href=') && !str_contains(renderConnection(),'createPairingLink'));
        Session::$admin = true;
        $settings['expires']=time()-1;
        file_put_contents($file,json_encode($settings));
        LocalApprovals::boot($root);
        check('expired setup stays blocked', !str_contains(renderConnection(),'href=') && !str_contains(renderConnection(),'createPairingLink'));
        if (isset($argv[1])) file_put_contents($argv[1],$html);
    } finally {
        unlink($file);
        rmdir($root.'/config');
        rmdir($root);
    }
}
