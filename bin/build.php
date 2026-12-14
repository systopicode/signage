<?php

declare(strict_types=1);

/**
 * Builds a version for a server (Systopic\Signage\Export\Builder) — the
 * same as "Build" at a server in admin/signage/devices, without the time
 * limit of a request. For the first build of a server with large media.
 *
 *   cd <project>
 *   php vendor/systopic/signage/bin/build.php <server id or name> <site url>
 *
 *   php vendor/systopic/signage/bin/build.php dekarium-01 https://192.168.10.157/projects.signage/dekarium.screens/public/
 *
 * The site URL is where the site is on the web; its path is the
 * application root. Nothing is fetched there: each page renders in a PHP
 * process of its own, as if asked at that address (SiteProcess). Boots the project like import-hotfolder.php: a second
 * `php public/index.php` with this file as auto_prepend_file.
 */

// ---- second process: prepended to public/index.php
if (getenv('SIGNAGE_BUILD') !== false && realpath((string) (get_included_files()[0] ?? '')) !== realpath(__FILE__)) {
    $job = json_decode((string) getenv('SIGNAGE_BUILD'), true);
    require dirname((string) get_included_files()[0], 2) . '/vendor/autoload.php';
    \Systopic\System\Sys\Hooks\Hooks::on('afterConnect', static function () use ($job): void {
        while (ob_get_level() > 0) {
            ob_end_flush();   // the front controller buffers from its first line
        }
        exit(\Systopic\Signage\Export\Cli::build((string) $job['server'], (string) $job['url']));
    });
    return;
}

// ---- first process: the command
$project = getcwd();
if (!is_file("$project/public/index.php") || !is_file("$project/vendor/autoload.php")) {
    fwrite(STDERR, "run from the project folder (public/index.php and vendor/ expected in $project)\n");
    exit(2);
}
$args = array_slice($argv, 1);
if (count($args) !== 2 || trim($args[0]) === '' || !preg_match('~^https?://~', $args[1])) {
    fwrite(STDERR, "usage: php vendor/systopic/signage/bin/build.php <server id or name> <site url>\n");
    exit(2);
}
$payload = tempnam(sys_get_temp_dir(), 'sig');
file_put_contents($payload, '{"output":"html"}');
$env = getenv() + ['SIGNAGE_BUILD' => json_encode(['server' => $args[0], 'url' => $args[1]])];
$process = proc_open(
    [PHP_BINARY, '-d', 'auto_prepend_file=' . __FILE__, "$project/public/index.php", "@$payload"],
    [STDIN, STDOUT, STDERR],
    $pipes,
    $project,
    $env,
);
$exit = is_resource($process) ? proc_close($process) : 1;
@unlink($payload);
exit($exit);
