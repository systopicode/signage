<?php
/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Devices\Panel $this */

use Systopic\Signage\Gui\Field;
use Systopic\Signage\Hub\ScreenshotRoutes;
use Systopic\Signage\Panels\Root\Admin\Signage\Panel as Signage;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Players\Model as Player;

$e = static fn($v): string => htmlspecialchars((string) $v, ENT_QUOTES);
$player = $this->player;
$server = $player->server;
[, $status] = Signage::playerStatus($player);
$servers = array_map(static fn($s): string => (string) $s->name, $this->serversById());
$pages = $this->pages;
$options = Field::pageOptions($pages->pages, null, '— none —');
$node = $player->relationId('node');
$link = $node !== null ? PageChoice::link($this->scope, $node) : null;
$seen = $player->reported;
$screenshot = ScreenshotRoutes::forPlayer($player);
$commandButton = static fn(string $command, string $label, string $confirm = ''): string => sprintf(
    '<button type="button" data-cms-action class="button" data-kind="player" data-object_id="%d" %s data-command="%s">%s</button>',
    (int) $player->id,
    $confirm === '' ? 'data-on_click="command"' : 'data-on_click="userConfirm" data-action="command" data-confirm="' . htmlspecialchars($confirm, ENT_QUOTES) . '"',
    $command, htmlspecialchars($label, ENT_QUOTES)
);
// The player in a window of this machine, while the DEV server runs: to open and, for another browser, to copy.
$dev = $server !== null && \Systopic\Signage\Gui\DevServer::applies($server) ? \Systopic\Signage\Gui\DevServer::playerUrl($server, $player) : null;
$open = static fn(string $url, string $icon, string $label): string => sprintf(
    '<a class="button icononly" href="%1$s" target="_blank" rel="noopener" title="%3$s" aria-label="%3$s"><i class="cmsIcon %2$s" aria-hidden="true"></i></a>'
    . '<button type="button" class="button transparent icononly signageCopy" data-copy="%1$s" title="Copy the link: %3$s" aria-label="Copy the link: %3$s"><i class="cmsIcon cmsIcon-copy" aria-hidden="true"></i></button>',
    htmlspecialchars($url, ENT_QUOTES), $icon, htmlspecialchars($label, ENT_QUOTES)
);
?>
<header class="signageHead">
    <h1><i class="cmsIcon <?= $player->isPortrait ? 'cmsIcon-tablet-screen' : 'cmsIcon-desktop' ?>"></i><?= $e($player->name) ?></h1>
    <span class="signageState"><?= Signage::playerDot($player) ?><?= $e($status) ?></span>
    <button type="button" data-cms-action class="button icononly" data-kind="player" data-object_id="<?= (int) $player->id ?>"
        data-on_click="userConfirm" data-action="remove" data-confirm="Remove this player?" title="Remove player" aria-label="Remove player"><i class="cmsIcon cmsIcon-trash"></i></button>
</header>
<section class="widget">
    <header>
        <h2>Screen</h2>
        <?php if ($screenshot !== null) { ?>
            <a class="button" href="<?= $e($screenshot) ?>" target="_blank" rel="noopener">Take screenshot on Player</a>
        <?php } ?>
        <?php if (!$server?->contentOnly) { ?>
            <?= $commandButton('identify', 'Identify') ?>
            <?= $commandButton('reload', 'Reload') ?>
            <?= ($seen['screen'] ?? '') === 'off'
                ? $commandButton('screenOn', 'Screen on')
                : $commandButton('screenOff', 'Screen off', 'Turn this screen black until Screen on?') ?>
        <?php } ?>
        <?php if ($dev !== null) { ?>
            <span class="signageOpenPlayer">
                <?= $open($dev, 'cmsIcon-eye', 'Open the player on the DEV server') ?>
                <?= $open($dev . '&debug=1', 'cmsIcon-bug', 'Open the player on the DEV server with the debug tool') ?>
            </span>
        <?php } ?>
    </header>
    <main class="fieldGrid">
        <?php if ($server?->contentOnly) { ?>
            <p class="tagsHint">View the Player status and settings through the site server.</p>
        <?php } ?>
        <?= Field::readonly('Shows', $seen['url'] ?? '—', '', 'The page the player last reported.') ?>
        <?= Field::readonly('Screen', match ($seen['screen'] ?? '') { 'off' => 'Off (black)', 'on' => 'On', default => '—' }) ?>
        <?= Field::readonly('Last status', \Systopic\Signage\Gui\Activity::reported($seen['time'] ?? null), '', 'When the player last said something new: another page, an error, the screen.') ?>
        <?php if (!empty($seen['error'])) { ?><?= Field::readonly('Script error', $seen['error'], 'is-wide') ?><?php } ?>
    </main>
</section>
<section class="widget" data-kind="player" data-object_id="<?= (int) $player->id ?>">
    <header><h2>Player</h2></header>
    <main class="fieldGrid">
        <?= Field::text('Name', 'name', $player->name) ?>
        <?= Field::select('Server', 'server', $player->relationId('server'), $servers) ?>
        <?= Field::select('Page', 'node', $node ?? '', $options, 'is-wide', 'Its address is the start URL. The page and the pages below it go into the versions of its server.') ?>
        <?= Field::select('Navigation', 'reach', $player->reach ?? Player::REACH_LINKS, Player::REACHES, 'is-wide', ($player->reach ?? Player::REACH_LINKS) === Player::REACH_PAGE
            ? 'Links to other pages are blocked on the screen.'
            : 'Pages its pages link to go into the versions as well.') ?>
        <?= Field::readonly('Assigned CMS page', $link ?? '—', 'is-wide', $node !== null && $link === null
            ? 'The page has no address in the default language.'
            : 'This is the page in the CMS. Use the kiosk URL below on the Player.') ?>
        <h3>Display</h3>
        <?= Field::text('Width', 'width', $player->width, '', 'Pixels', 'number') ?>
        <?= Field::text('Height', 'height', $player->height, '', 'Pixels', 'number') ?>
        <?= Field::select('Orientation', 'orientation', $player->orientation, Player::ORIENTATIONS) ?>
        <?= Field::select('Input', 'input', $player->input, Player::INPUTS) ?>
        <h3>Kiosk</h3>
        <?= Field::readonly('Key', $player->key) ?>
        <?= Field::readonly('Kiosk URL', 'https://<server>/player/?key=' . rawurlencode((string) $player->key), 'is-wide', 'Replace <server> with the site server name from its HTTPS certificate. Use this URL in the Player app or kiosk browser.') ?>
        <?php if ($server !== null && \Systopic\Signage\Gui\DevServer::applies($server)) { ?>
            <?= Field::readonly('DEV URL', \Systopic\Signage\Gui\DevServer::playerUrl($server, $player), 'is-wide', 'On this machine, while the DEV server runs (Devices → the server → Setup).') ?>
        <?php } ?>
        <?= Field::textarea('Notes', 'notes', $player->notes) ?>
    </main>
</section>
