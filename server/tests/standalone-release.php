<?php
// Included only from the disposable rollout fixture.
use Systopic\Signage\Hub\Standalone;
use Systopic\Signage\Hub\Pairing;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Servers\Operator;
use Systopic\Signage\Export\Builder;
use Systopic\Signage\Export\Manifest;
use Systopic\Signage\Export\Files;

if (PHP_SAPI !== 'cli' || !isset($confirm)) exit(1);
if (!class_exists('http', false)) {
    class http { public static string $siteUrl = 'https://cms.example.org/'; }
}
putenv('SIGNAGE_PREVIEW_ORIGIN=https://content.example.net');
putenv('SIGNAGE_PREVIEW_SIGNING_KEY='.bin2hex(random_bytes(32)));
$hub = Hub::withId(2);
$hub->type = Hub::LOCAL;
$server->hub = $hub;
$server->key = 'solo-'.bin2hex(random_bytes(13));
$server->lastSeen = null;
if (Pairing::available($server)) throw new RuntimeException('Unexpected SERVER pairing');
$report([8], 8);
$manifest = new Manifest();
$manifest->add('index.html', hash('sha256','example'), 7, 9);
$version->manifestHash = $manifest->contentHash();
Files::write(Builder::dirOf($server,9).'/manifest.json', $manifest->toJson());
$link = Standalone::link($server, false);
$secret = parse_url($link, PHP_URL_FRAGMENT);
$base = '/signage/preview/7/9/';
$ticket = 'live.'.hash_hmac('sha256', $base.$version->manifestHash, hash('sha256',$secret));
$allowed = static fn() => Standalone::frameOrigin($server,9,$base,$ticket);
$error = Operator::deliver($server,$version);
Standalone::release($server);
if ($allowed()) throw new RuntimeException('Unsigned build released');
$confirm($error, true);
Standalone::release($server);
if ($allowed() !== 'https://cms.example.org' || Standalone::frameOrigin($server,8,$base,$ticket))
    throw new RuntimeException('Release scope incorrect');
$changed = clone $manifest;
$changed->add('extra.js', hash('sha256','unexpected'), 10, 9);
Files::write(Builder::dirOf($server,9).'/manifest.json', $changed->toJson());
if ($allowed()) throw new RuntimeException('Changed manifest accepted');
Files::write(Builder::dirOf($server,9).'/manifest.json', $manifest->toJson());
Standalone::link($server, false);
if ($allowed()) throw new RuntimeException('Old link still valid');
Standalone::link($server, true);
if (Standalone::connected($server)) throw new RuntimeException('Revocation failed');
echo "PASS standalone signed release, version scope, replacement and revocation\n";
