<?php

declare(strict_types=1);

use Systopic\Signage\Publishing\LocalTarget;

if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit;
}

require dirname(__DIR__) . '/src/Publishing/LocalTarget.php';

$usage = 'Usage: php bin/publish-local.php <export-dir> <site> <version> <target-dir> <document-root>' . PHP_EOL;
if ($argc === 2 && $argv[1] === '--help') {
    fwrite(STDOUT, $usage);
    exit(0);
}
if ($argc !== 6) {
    fwrite(STDERR, $usage);
    exit(2);
}

try {
    [, $source, $site, $version, $targetRoot, $documentRoot] = $argv;
    $target = new LocalTarget($targetRoot, $documentRoot);
    fwrite(STDOUT, $target->publish($source, $site, $version) . PHP_EOL);
} catch (InvalidArgumentException | RuntimeException $error) {
    fwrite(STDERR, 'Publishing failed: ' . $error->getMessage() . PHP_EOL);
    exit(1);
}
