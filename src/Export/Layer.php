<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use Dom\HTMLDocument;

/**
 * One page of a version: the rendered document of a URL, cut into what the
 * player needs — title, language, body class and body — with every address
 * of the application root turned into an address of the version root `/`.
 *
 * The stylesheets and scripts of the project in the head become assets of
 * the whole version; the scripts of the system stay out (the player brings
 * its own loader).
 */
final class Layer
{
    /** @var list<string> stylesheets of the project, version addresses */
    public array $css = [];

    /** @var list<string> scripts of the project, version addresses */
    public array $js = [];

    /** @var list<string> <meta> tags the player keeps: viewport, theme colour */
    public array $meta = [];

    public string $title = '';
    public string $lang = '';
    public string $bodyClass = '';
    public string $bodyId = '';
    public string $body = '';

    public function __construct(public readonly int $node, public readonly string $url) {}

    /** The rendered document of `$url`, its addresses moved by `$rebase`. */
    public static function fromHtml(int $node, string $url, string $html, Rebase $rebase): self
    {
        $layer = new self($node, $url);
        $doc = HTMLDocument::createFromString($html, LIBXML_NOERROR);
        $layer->title = trim((string) $doc->title);
        $layer->lang = (string) $doc->documentElement?->getAttribute('lang');
        $body = $doc->body;
        $layer->bodyClass = (string) $body?->getAttribute('class');
        $layer->bodyId = (string) $body?->getAttribute('id');

        foreach ($doc->querySelectorAll('head link[rel~="stylesheet"][href]') as $link) {
            $href = (string) $link->getAttribute('href');
            if ($rebase->isOwn($href)) {
                $layer->css[] = $rebase->address($href);
            }
        }
        foreach ($doc->querySelectorAll('script[src]') as $script) {
            $src = (string) $script->getAttribute('src');
            if ($rebase->isOwn($src)) {
                $layer->js[] = $rebase->address($src);
            }
        }
        foreach ($doc->querySelectorAll('head meta[name="viewport"], head meta[name="theme-color"]') as $meta) {
            $layer->meta[] = $meta->outerHTML;
        }

        $inner = (string) $body?->innerHTML;
        // the markers of the CMS diff renderer and its placeholder mean nothing to the player
        $inner = preg_replace('~<!--cms-layer:[^>]*-->~', '', $inner) ?? $inner;
        $inner = preg_replace('~<template id="systemPagesBodyPlaceholder"></template>~', '', $inner) ?? $inner;
        // scripts with a src are assets (above); inline scripts stay and are run by the player
        $inner = preg_replace('~<script\b[^>]*\bsrc=[^>]*>\s*</script>~i', '', $inner) ?? $inner;
        $layer->body = $rebase->text(trim($inner));
        return $layer;
    }

    /** @return array<string, mixed> the layer file */
    public function toArray(): array
    {
        return [
            'node' => $this->node,
            'url' => $this->url,
            'title' => $this->title,
            'lang' => $this->lang,
            'bodyClass' => $this->bodyClass,
            'bodyId' => $this->bodyId,
            'body' => $this->body,
        ];
    }
}
