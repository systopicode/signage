<?php

declare(strict_types=1);

namespace Systopic\Signage;

use Systopic\Signage\Preview\Server as PreviewServer;

/**
 * What systopic/signage serves besides its panels: the preview of a version
 * (`signage/preview/<package>/<number>/…`, Preview\Server). Answered before
 * the panel tree and the page route, like sitemap.xml of systopic/cms.
 */
final class Frontend implements \Systopic\System\Sys\Frontend
{
    public function name(): string
    {
        return 'signage';
    }

    public function early(): ?string
    {
        return PreviewServer::claims((string) \app::request()->rawpath) ? dirname(__DIR__) . '/preview.php' : null;
    }

    public function boot(): ?string
    {
        return null;
    }

    public function claims(): bool
    {
        return false;
    }

    public function dispatch(): string
    {
        throw new \LogicException('systopic/signage claims no request');
    }

    public function notFound(): ?string
    {
        return null;
    }
}
