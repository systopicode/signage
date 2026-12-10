<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use Systopic\Db\Scope;
use Systopic\Signage\Queries\Devices\Devices;

/** The builder from the command line (bin/build.php), inside a booted project. */
final class Cli
{
    /**
     * @param string $server its id or its name
     * @return int exit code
     */
    public static function build(string $server, string $siteUrl): int
    {
        $scope = Scope::default();
        $found = null;
        foreach (Devices::of($scope)->servers() as $candidate) {
            if ((string) $candidate->id === $server || mb_strtolower((string) $candidate->name) === mb_strtolower($server)) {
                $found = $candidate;
            }
        }
        if ($found === null) {
            fwrite(STDERR, "no server $server\n");
            return 1;
        }
        $siteUrl = rtrim($siteUrl, '/') . '/';
        $builder = Builder::forProject($scope, $siteUrl);
        $started = microtime(true);
        try {
            $version = $builder->build($found, null);
        } catch (\Throwable $e) {
            fwrite(STDERR, 'failed: ' . $e->getMessage() . "\n");
            return 1;
        }
        foreach ($builder->notes as $note) {
            echo "  $note\n";
        }
        $seconds = round(microtime(true) - $started, 1);
        if ($version === null) {
            echo "{$found->name}: no new version ({$seconds} s)\n";
            return 0;
        }
        echo "{$found->name}: v{$version->number}, {$version->files} files, " . \str::formatbytes((int) $version->size?->value) . " ({$seconds} s)\n";
        echo '  ' . Builder::dirOf($found, (int) $version->number) . "\n";
        return 0;
    }
}
