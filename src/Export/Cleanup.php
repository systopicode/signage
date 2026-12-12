<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use Systopic\Db\Scope;
use Systopic\Signage\Queries\Versions\Versions;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\Signage\Tables\Versions\Model as Version;

/**
 * Removes versions of a server from the hub (plan §12.3).
 *
 * A version folder holds what came new with it; later versions may address
 * files in it. A version is therefore removed together with every version
 * whose folder it uses (a chain back to a complete version), and only when
 * no remaining version uses one of those folders: nothing is left half.
 * A version another one uses shows a link instead of a trash can; removing
 * the newest of a chain takes the rest along.
 *
 * Kept are only the latest (its number must not come again), the one the
 * server plays and the ones it is to fetch or play. The version the server
 * holds to roll back to may go: the hub tells the agent which versions
 * still exist (`versions` in its answer), the agent drops the others.
 */
final class Cleanup
{
    /** What a version's folder holds besides its files: its own, gone with it. */
    private const OWN = ['manifest.json', 'source.json', 'changes.txt'];

    /**
     * The versions that stay, with the reason.
     *
     * @param list<Version> $versions of the server, newest first
     * @return array<int, string> number => why
     */
    public static function kept(Server $server, array $versions): array
    {
        $out = [];
        if ($versions !== []) {
            $out[(int) $versions[0]->number] = 'the latest';
        }
        $roles = [
            'plays on the server' => (int) ($server->reported['active'] ?? 0),
            'to fetch' => (int) ($server->deliverVersion?->number ?? 0),
            'to play' => (int) ($server->activateVersion?->number ?? 0),
        ];
        foreach ($roles as $why => $number) {
            if ($number > 0) {
                $out[$number] = $why;
            }
        }
        return $out;
    }

    /**
     * What a click on each version would do.
     *
     * - `kept`: stays (`why`);
     * - `used`: another version uses its files (`by`), remove that one;
     * - `remove`: goes, with the versions whose folders it uses (`with`).
     *
     * @param list<Version> $versions of the server, newest first
     * @return array<int, array{state: string, why?: string, by?: list<int>, with?: list<int>}> number => option
     */
    public static function options(Server $server, array $versions): array
    {
        $kept = self::kept($server, $versions);
        $uses = self::uses($server, $versions);
        $out = [];
        foreach (array_keys($uses) as $number) {
            if (isset($kept[$number])) {
                $out[$number] = ['state' => 'kept', 'why' => $kept[$number]];
                continue;
            }
            $by = self::usersOf($number, $uses, []);
            if ($by !== []) {
                $out[$number] = ['state' => 'used', 'by' => $by];
                continue;
            }
            $chain = self::chain($number, $uses, $kept);
            $out[$number] = ['state' => 'remove', 'with' => array_values(array_diff($chain, [$number]))];
        }
        return $out;
    }

    /**
     * Everything no kept version needs: what *Remove unused* takes.
     *
     * @param list<Version> $versions of the server, newest first
     * @return list<int>
     */
    public static function unused(Server $server, array $versions): array
    {
        $uses = self::uses($server, $versions);
        $needed = [];
        $todo = array_keys(self::kept($server, $versions));
        while ($todo !== []) {
            $number = array_pop($todo);
            if (isset($needed[$number]) || !isset($uses[$number])) {
                continue;
            }
            $needed[$number] = true;
            array_push($todo, ...$uses[$number]);
        }
        return array_values(array_diff(array_keys($uses), array_keys($needed)));
    }

    /**
     * Removes a version with its chain (options() says which), or the given
     * versions as they are (unused()); never a kept one.
     *
     * @param list<int> $numbers to remove
     * @return array{removed: list<int>, bytes: int}
     */
    public static function remove(Scope $scope, Server $server, array $numbers): array
    {
        return Files::exclusively(Builder::hubDir(), static function () use ($scope, $server, $numbers): array {
            $versions = Versions::fresh($scope)->forServer($server);
            return self::removeVersions($scope, $server, $versions, $numbers);
        });
    }

    private static function removeVersions(Scope $scope, Server $server, array $versions, array $numbers): array
    {
        $removable = array_fill_keys(self::unused($server, $versions), true);
        $gone = [];
        $remaining = [];
        foreach ($versions as $version) {
            $number = (int) $version->number;
            if (in_array($number, $numbers, true) && isset($removable[$number])) {
                $gone[] = $version;
            } else {
                $remaining[] = $number;
            }
        }
        if ($gone !== []) {
            // the server row names versions it reported (foreign keys): let go of the ones that go
            $numbers = array_map(static fn(Version $v): int => (int) $v->number, $gone);
            foreach (['stagedVersion', 'activeVersion', 'deliverVersion', 'activateVersion'] as $field) {
                if ($server->$field !== null && in_array((int) $server->$field->number, $numbers, true)) {
                    $server->$field = null;
                }
            }
            $scope->save($server);
            $scope->remove(...$gone);
        }
        foreach ($gone as $version) {
            foreach (self::OWN as $name) {
                @unlink(Builder::dirOf($server, (int) $version->number) . "/$name");
            }
        }
        return [
            'removed' => array_map(static fn(Version $v): int => (int) $v->number, $gone),
            'bytes' => self::collect($server, $remaining),
        ];
    }

    /**
     * The version folders each version uses besides its own, only those of
     * versions that still exist (a folder without its version goes with the
     * last version that uses it).
     *
     * @param list<Version> $versions
     * @return array<int, list<int>> number => numbers
     */
    private static function uses(Server $server, array $versions): array
    {
        $numbers = array_map(static fn(Version $v): int => (int) $v->number, $versions);
        $out = [];
        foreach ($numbers as $number) {
            $out[$number] = array_values(array_intersect(Builder::manifestOf($server, $number)?->basedOn() ?? [], $numbers));
        }
        return $out;
    }

    /**
     * The versions outside `$besides` that use the folder of `$number`.
     *
     * @param array<int, list<int>> $uses
     * @param list<int> $besides
     * @return list<int>
     */
    private static function usersOf(int $number, array $uses, array $besides): array
    {
        $out = [];
        foreach ($uses as $user => $folders) {
            if ($user !== $number && !in_array($user, $besides, true) && in_array($number, $folders, true)) {
                $out[] = $user;
            }
        }
        return $out;
    }

    /**
     * `$number` and every version whose folder it uses, back to a complete
     * one — without those another version (or a kept one) still needs.
     *
     * @param array<int, list<int>> $uses
     * @param array<int, string> $kept
     * @return list<int>
     */
    private static function chain(int $number, array $uses, array $kept): array
    {
        $chain = [$number];
        for ($i = 0; $i < count($chain); $i++) {
            foreach ($uses[$chain[$i]] ?? [] as $folder) {
                if (!in_array($folder, $chain, true)) {
                    $chain[] = $folder;
                }
            }
        }
        // a member a version outside the chain uses stays, and so does what it uses
        do {
            $before = count($chain);
            foreach ($chain as $member) {
                if ($member !== $number && (isset($kept[$member]) || self::usersOf($member, $uses, $chain) !== [])) {
                    $chain = array_values(array_diff($chain, [$member], $uses[$member] ?? []));
                }
            }
        } while (count($chain) !== $before);
        if (!in_array($number, $chain, true)) {
            $chain[] = $number;
        }
        sort($chain);
        return array_reverse($chain);
    }

    /**
     * Deletes every file in the version folders of the server that no
     * remaining version needs; a folder left empty goes too. A version of
     * the old layout (format 1) needs its whole folder.
     *
     * @param list<int> $remaining
     * @return int bytes freed
     */
    public static function collect(Server $server, array $remaining): int
    {
        $freed = self::dropStore();
        $dir = Builder::serverDir($server->folder);
        $needed = [];
        $whole = [];
        foreach ($remaining as $number) {
            $manifest = Builder::manifestOf($server, $number);
            if ($manifest === null) {
                continue;
            }
            if (!$manifest->isVersioned()) {
                $whole[$number] = true;
                continue;
            }
            foreach (array_keys($manifest->files) as $path) {
                $needed['v' . $manifest->folderOf($path) . "/$path"] = true;
            }
            foreach (self::OWN as $name) {
                $needed["v$number/$name"] = true;
            }
        }
        foreach (is_dir($dir) ? (scandir($dir) ?: []) : [] as $name) {
            if (!preg_match('~^v(\d+)$~', $name, $m) || isset($whole[(int) $m[1]])) {
                continue;
            }
            $folder = "$dir/$name";
            $items = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($folder, \FilesystemIterator::SKIP_DOTS), \RecursiveIteratorIterator::CHILD_FIRST);
            foreach ($items as $item) {
                $path = str_replace('\\', '/', substr($item->getPathname(), strlen($dir) + 1));
                if ($item->isDir()) {
                    @rmdir($item->getPathname());   // only when empty
                } elseif (!isset($needed[$path])) {
                    $freed += self::delete($item->getPathname());
                }
            }
            @rmdir($folder);
        }
        return $freed;
    }

    /**
     * Deletes a file; its bytes count as freed only when it was the last
     * link to its content (the old layout linked versions into the store).
     */
    private static function delete(string $file): int
    {
        clearstatcache(true, $file);
        $stat = @stat($file);
        if ($stat === false || !@unlink($file)) {
            return 0;
        }
        return (int) $stat['nlink'] <= 1 ? (int) $stat['size'] : 0;
    }

    /**
     * The store of the old layout (before 2026-12-10): its hash cache moves
     * to the hub, the rest goes.
     *
     * @return int bytes freed
     */
    private static function dropStore(): int
    {
        $store = Builder::hubDir() . '/store';
        if (!is_dir($store)) {
            return 0;
        }
        $cache = Builder::hubDir() . '/hashes.json';
        if (!is_file($cache) && is_file("$store/hashes.json")) {
            @rename("$store/hashes.json", $cache);
        }
        $freed = 0;
        foreach (scandir($store) ?: [] as $name) {
            if (is_file("$store/$name")) {
                $freed += self::delete("$store/$name");
            }
        }
        Files::remove($store);
        return $freed;
    }
}
