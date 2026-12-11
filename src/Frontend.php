<?php

declare(strict_types=1);

namespace Systopic\Signage;

use Systopic\Signage\Hub\Endpoint as HubEndpoint;
use Systopic\Signage\Preview\Access as PreviewAccess;
use Systopic\Signage\Preview\Server as PreviewServer;

/**
 * What systopic/signage serves besides its panels: the preview of a version
 * (`signage/preview/<server id>/<number>/…`, Preview\Server) and the hub
 * protocol for servers of a `local` hub (`signage/hub/v1/…`, Hub\Endpoint).
 * Answered before the panel tree and the page route, like sitemap.xml of
 * systopic/cms.
 */
final class Frontend implements \Systopic\System\Sys\Frontend
{
    public function name(): string
    {
        return 'signage';
    }

    public function early(): ?string
    {
        $path = (string) \app::request()->rawpath;
        return match (true) {
            PreviewAccess::isPreviewHost(), PreviewServer::claims($path) => dirname(__DIR__) . '/preview.php',
            HubEndpoint::claims($path) => dirname(__DIR__) . '/hub.php',
            default => null,
        };
    }

    /** A page rendered for a build records what it uses (Export\Recording). */
    public function boot(): ?string
    {
        \Systopic\Signage\Export\Recording::startFromRequest();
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
