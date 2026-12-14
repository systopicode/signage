<?php

declare(strict_types=1);

use Systopic\Signage\Export\SiteProcess;

require dirname(__DIR__, 2) . '/src/Export/SiteProcess.php';

$system = dirname(__DIR__, 3) . '/system/src';
$fixture = sys_get_temp_dir() . '/fluxo-render-' . bin2hex(random_bytes(6));
mkdir($fixture, 0700);
$entry = "$fixture/index.php";
$previousPhp = getenv(SiteProcess::ENV_PHP);
putenv(SiteProcess::ENV_PHP . '=' . PHP_BINARY);
try {
    file_put_contents($entry, '<?php $system = ' . var_export($system, true) . ';' . <<<'PHP'

    require "$system/Http.php";
    require "$system/Agent/AgentCli.php";
    Systopic\System\Agent\AgentCli::boot(__FILE__);
    switch (parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH)) {
        case '/project/render':
            echo json_encode([
                'host' => $_SERVER['HTTP_HOST'],
                'https' => $_SERVER['HTTPS'],
                'script' => $_SERVER['SCRIPT_NAME'],
                'record' => $_SERVER['HTTP_X_SIGNAGE_RECORD'],
                'label' => $_GET['label'],
                'user' => defined('AUTOLOGON_ID'),
                'session' => session_status(),
                'debug' => DEBUG,
            ], JSON_THROW_ON_ERROR);
            exit;
        case '/project/broken':
            echo '<h1>Partial output</h1>';
            exit(17);
        case '/project/slow':
            sleep(10);
            exit;
        default:
            http_response_code(404);
            echo 'Unpublished';
    }
    PHP);
    $site = new SiteProcess($fixture, 'https://cms.fixture.invalid:8443/project/', 1);
    [$status, $body] = $site->get('/render?label=Lobby+West', ['X-Signage-Record: fixture']);
    if ($status !== 200 || json_decode($body, true, flags: JSON_THROW_ON_ERROR) !== [
        'host' => 'cms.fixture.invalid:8443', 'https' => 'on', 'script' => '/project/index.php',
        'record' => 'fixture', 'label' => 'Lobby West', 'user' => false, 'session' => PHP_SESSION_NONE, 'debug' => false,
    ] || $site->get('/unpublished') !== [404, 'Unpublished']) {
        throw new RuntimeException('Unexpected CLI page, anonymous request context or HTTP status.');
    }
    foreach (['/broken' => 'exit 17', '/slow' => 'timed out'] as $url => $failure) {
        try {
            $site->get($url);
            throw new RuntimeException("Unexpected success for $url.");
        } catch (RuntimeException $error) {
            if (!str_contains($error->getMessage(), $failure)) {
                throw $error;
            }
        }
    }
    echo "PASS local CMS rendering: request context, unpublished page, aborted response and render deadline.\n";
} finally {
    unlink($entry);
    rmdir($fixture);
    putenv($previousPhp === false ? SiteProcess::ENV_PHP : SiteProcess::ENV_PHP . '=' . $previousPhp);
}
