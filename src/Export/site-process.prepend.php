<?php

declare(strict_types=1);

/**
 * Prepended to public/index.php by SiteProcess (`-d auto_prepend_file`).
 * Plain PHP: it runs before the autoloader.
 *
 * - DEBUG false before the config defines it: no debug panel in the page,
 *   no `sysdebug.json` around an ajax answer — what a visitor gets.
 * - The status code on STDERR once everything else has ended: the CLI sends
 *   no headers. Registered from a shutdown function, so it runs after the
 *   ones the request registers itself.
 */

defined('DEBUG') || define('DEBUG', false);

register_shutdown_function(static function (): void {
    register_shutdown_function(static function (): void {
        $status = http_response_code();
        fwrite(STDERR, "\nsignage-status:" . ($status === false ? 200 : $status) . "\n");
    });
});
