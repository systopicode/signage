<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use Systopic\Db\Scope;
use Systopic\Signage\Queries\Packages\Packages;

/** The builder from the command line (bin/build.php), inside a booted project. */
final class Cli
{
    /** @return int exit code */
    public static function build(int $packageId, string $siteUrl): int
    {
        $scope = Scope::default();
        $package = Packages::of($scope)->package($packageId);
        if ($package === null) {
            fwrite(STDERR, "no package $packageId\n");
            return 1;
        }
        $siteUrl = rtrim($siteUrl, '/') . '/';
        $builder = Builder::forProject($scope, $siteUrl);
        $started = microtime(true);
        try {
            $version = $builder->build($package, null);
        } catch (\Throwable $e) {
            fwrite(STDERR, 'failed: ' . $e->getMessage() . "\n");
            return 1;
        }
        foreach ($builder->notes as $note) {
            echo "  $note\n";
        }
        $seconds = round(microtime(true) - $started, 1);
        if ($version === null) {
            echo "{$package->name}: no new version ({$seconds} s)\n";
            return 0;
        }
        echo "{$package->name}: v{$version->number}, {$version->files} files, " . \str::formatbytes((int) $version->size?->value) . " ({$seconds} s)\n";
        echo '  ' . Builder::dirOf(Builder::workDir(), (int) $package->id, $version->number) . "\n";
        return 0;
    }
}
