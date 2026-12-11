<?php

declare(strict_types=1);

namespace Systopic\Db {
    class Scope {
        public static function default(): self { return new self(); }
    }
}

namespace Systopic\System\Auth {
    class Session {
        public static function known(): bool { return isset($_COOKIE['cms_session']); }
        public static function hasOneRole(string ...$roles): bool { return ($_COOKIE['cms_session'] ?? '') === 'editor'; }
    }
}

namespace Systopic\Signage\Queries\Devices {
    class Devices {
        public static function of(object $scope): self { return new self(); }
        public function server(int $id): ?object { return $id === 1 ? (object) ['folder' => 'fixture'] : null; }
    }
}

namespace Systopic\Signage\Export {
    class Builder {
        public static function serverDir(string $folder): string { return getenv('PREVIEW_FIXTURE_DATA') . "/$folder"; }
        public static function dirOf(object $server, int $number): string { return self::serverDir($server->folder) . "/v$number"; }
        public static function manifestOf(object $server, int $number): ?Manifest {
            return Manifest::load(self::dirOf($server, $number) . '/manifest.json');
        }
    }
}

namespace {
    use Systopic\Signage\Preview\Access;
    use Systopic\Signage\Preview\Server;

    class http {
        public static string $root = '/site/';
        public static string $siteUrl;
    }

    $source = dirname(__DIR__, 2);
    foreach (['Export/Manifest.php', 'Preview/Access.php', 'Preview/Readdress.php', 'Preview/Server.php', 'Http/Send.php'] as $name) {
        require "$source/src/$name";
    }
    http::$siteUrl = 'https://' . $_SERVER['HTTP_HOST'] . http::$root;
    $path = (string) parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
    $relative = str_starts_with($path, http::$root) ? substr($path, strlen(http::$root)) : '';
    if (Access::isPreviewHost() || Server::claims($relative)) {
        if (Access::isPreviewHost()) {
            // The edge must strip these headers even if the CMS backend emits them.
            header('Set-Cookie: fixture_backend=value; Path=/');
            header('Access-Control-Allow-Origin: *');
            $receivedCredentials = isset($_COOKIE['cms_session']) || isset($_SERVER['HTTP_AUTHORIZATION']);
            header('X-Fixture-Received-Credentials: ' . ($receivedCredentials ? 'yes' : 'no'));
        }
        Server::handle($relative);
    }
    if ($relative === 'login-fixture') {
        setcookie('cms_session', (($_GET['role'] ?? '') === 'viewer' ? 'viewer' : 'editor'),
            ['secure' => true, 'httponly' => true, 'samesite' => 'Lax', 'path' => '/']);
        if (isset($_GET['open'])) {
            header('Location: /site/signage/preview/1/2/player/?key=lobby', true, 302);
        }
        exit;
    }
    if ($relative === 'admin-fixture' && isset($_COOKIE['cms_session'])) {
        echo 'CMS session fixture';
        exit;
    }
    http_response_code(404);
}
