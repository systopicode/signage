<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Field;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Players\Model as Player;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$player = $this->player;
$server = $player->server;
[, $status] = Signage::status($player->lastSeen);
$servers = array_map(static fn($s): string => (string) $s->name, $this->serversById());
$source = $this->sourceOf($server);
$pages = $this->pages;
$options = Field::pageOptions($pages->pages, static fn(int $node): bool => $pages->isWithin($node, $source), '— none —');
$node = $player->relationId('node');
$link = $node !== null ? PageChoice::link($this->scope, $node) : null;
$package = $server?->package;
$seen = $player->reported;
$commandButton = static fn(string $command, string $label, string $confirm = ''): string => sprintf(
    '<button type="button" data-cms-action class="button" data-kind="player" data-object_id="%d" %s data-command="%s">%s</button>',
    (int) $player->id,
    $confirm === '' ? 'data-on_click="command"' : 'data-on_click="userConfirm" data-action="command" data-confirm="' . htmlspecialchars($confirm, ENT_QUOTES) . '"',
    $command, htmlspecialchars($label, ENT_QUOTES)
);
?>
<header class="signageHead">
    <h1><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-desktop' ?>"></i><?= $e($player->name) ?></h1>
    <span class="signageState"><?= Signage::dot($player->lastSeen) ?><?= $e($status) ?></span>
    <button type="button" data-cms-action class="button icononly" data-kind="player" data-object_id="<?= (int) $player->id ?>"
        data-on_click="userConfirm" data-action="remove" data-confirm="Remove this player?" title="Remove player" aria-label="Remove player"><i class="cmsIcon cmsIcon-trash"></i></button>
</header>
<section class="widget">
    <header>
        <h2>Screen</h2>
        <?= $commandButton('identify', 'Identify') ?>
        <?= $commandButton('reload', 'Reload') ?>
        <?= ($seen['screen'] ?? '') === 'off'
            ? $commandButton('screenOn', 'Screen on')
            : $commandButton('screenOff', 'Screen off', 'Turn this screen black until Screen on?') ?>
    </header>
    <main class="fieldGrid">
        <?= Field::readonly('Shows', $seen['url'] ?? '—', '', 'The page the player last reported.') ?>
        <?= Field::readonly('Screen', match ($seen['screen'] ?? '') { 'off' => 'Off (black)', 'on' => 'On', default => '—' }) ?>
        <?= Field::readonly('Last status', \Systopic\Signage\Gui\Activity::reported($seen['time'] ?? null), '', 'Through its server, every minute and on each page.') ?>
        <?php if (!empty($seen['error'])) { ?><?= Field::readonly('Script error', $seen['error'], 'is-wide') ?><?php } ?>
    </main>
</section>
<section class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>">
    <header><h2>Player</h2></header>
    <main class="fieldGrid">
        <?= Field::text('Name', 'name', $player->name) ?>
        <?= Field::select('Server', 'server', $player->relationId('server'), $servers) ?>
        <?= Field::select('Page', 'node', $node ?? '', $options, 'is-wide', $package === null
            ? 'The server plays no package yet: all pages are offered.'
            : 'Its address is the start URL. Pages of the package ' . $package->name . '.') ?>
        <?= Field::readonly('Start URL', $link ?? '—', 'is-wide', $node !== null && $link === null ? 'The page has no address in the default language.' : '') ?>
        <h3>Display</h3>
        <?= Field::text('Width', 'width', $player->width, '', 'Pixels', 'number') ?>
        <?= Field::text('Height', 'height', $player->height, '', 'Pixels', 'number') ?>
        <?= Field::select('Orientation', 'orientation', $player->orientation, Player::ORIENTATIONS) ?>
        <?= Field::select('Input', 'input', $player->input, Player::INPUTS) ?>
        <h3>Kiosk</h3>
        <?= Field::readonly('Key', $player->key) ?>
        <?= Field::readonly('Kiosk URL', 'http://<server>/player/?key=' . $player->key, 'is-wide', 'The fixed URL of the kiosk browser on the server of this player.') ?>
        <?php if ($server !== null && \Systopic\Signage\Gui\DevServer::applies($server)) { ?>
            <?= Field::readonly('DEV URL', \Systopic\Signage\Gui\DevServer::playerUrl($server, $player), 'is-wide', 'On this machine, while the DEV server runs (Devices → the server → Setup).') ?>
        <?php } ?>
        <?= Field::textarea('Notes', 'notes', $player->notes) ?>
    </main>
</section>
