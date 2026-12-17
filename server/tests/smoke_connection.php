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
namespace Systopic\Signage\Panels\Root\Admin\Signage {
    final class Panel { public static function mayOperateDevices(): bool { return \Systopic\System\Auth\Session::$admin; } }
}
namespace Systopic\Signage\Tables\Hubs {
    final class Model { public const LOCAL='local'; public string $type=self::LOCAL; }
}
namespace Systopic\Signage\Tables\Servers {
    final class Model {
        public int $id=1;
        public bool $standalone=false;
        public string $name='fluxo-1001', $key='test-fixture-only';
        public ?int $lastSeen=null;
        public function __construct(public object $hub=new \Systopic\Signage\Tables\Hubs\Model) {}
    }
}
namespace {
    use Systopic\System\Auth\{LocalApprovals, Session};
    use Systopic\Signage\Tables\Servers\Model as Server;
    if (PHP_SAPI !== 'cli' && !(PHP_SAPI === 'cli-server' && defined('APPROVAL_TEST_ROOT'))) exit;
    require dirname(__DIR__,3).'/system/tests/bootstrap.php';
    const PANEL = __DIR__.'/../../panels/admin/015_signage/010_devices/';
    foreach (['Gui/Field','Hub/Pairing','Hub/Endpoint','Export/Files','Export/Builder'] as $file)
        require __DIR__.'/../../src/'.$file.'.php';
    class fs {
        public static string $projectRoot;
        public static function toNative($path) { return $path; }
    }
    class http {
        public static string $siteUrl='https://approval.test/project/';
        public static function method(): string { return $_SERVER['REQUEST_METHOD'] ?? 'PUT'; }
        public static function dataset($name, $default) {
            return ['kind'=>'server', 'object_id'=>1][$name] ?? $default;
        }
    }
    class message {
        public static string $last = '';
        public static function error($text) { self::$last = $text; }
    }
    final class TestPanel {
        public string $action='createPairingLink', $kind='server', $advancedGroup='', $updated='';
        public ?string $pairingLink=null, $pairingCode=null;
        public object $devices, $state;
        function updateView($name) { $this->updated=$name; }
        function redraw() { $this->updateView('main'); }
        function run() {
            $this->devices = new class { function server($id) { return new Server; } };
            $this->state = (object)['id'=>1];
            include PANEL.'actions.php';
        }
        function render(bool $mayOperate=true): string {
            $server = new Server;
            $e = static fn($value)=>htmlspecialchars($value,ENT_QUOTES);
            ob_start();
            include PANEL.'connection.tpl.php';
            return ob_get_clean();
        }
    }
    function renderConnection(bool $mayOperate=true): string { return (new TestPanel)->render($mayOperate); }
    if (PHP_SAPI==='cli-server') {
        fs::$projectRoot=APPROVAL_TEST_ROOT;
        session_save_path(APPROVAL_TEST_ROOT);
        session_start();
        LocalApprovals::boot(APPROVAL_TEST_ROOT);
        $panel=new TestPanel;
        if (http::method()==='PUT') $panel->run();
        header('Content-Type: application/json');
        echo json_encode([['command'=>'done','data'=>['html'=>$panel->render(),'error'=>message::$last]]],JSON_THROW_ON_ERROR);
        exit;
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
        $panel = new TestPanel;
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
