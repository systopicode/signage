<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use Systopic\System\Http\SourceContext;
use Systopic\System\Http\Sources;

/**
 * What a page used while it rendered for a build (plan §12.2): the files
 * below public/, the families of files the client completes itself, the
 * pages it links to - as the system made their addresses (Sources).
 *
 * The builder opens a recording (a folder with a token below
 * `var/signage/hub/.recordings/`) and fetches each page with the header
 *
 *     X-Signage-Record: <recording>.<token>.<node>
 *
 * The rendering request (Frontend::boot()) checks the token, pushes a
 * Recording on Sources and writes `<recording>/<node>.json` when it ends.
 * Addresses stay as they are; it only watches.
 */
final class Recording implements SourceContext
{
    public const HEADER = 'X-Signage-Record';

    /** @var array<string, true> */
    private array $files = [];
    /** @var array<string, true> */
    private array $prefixes = [];
    /** @var array<int, list<string>> node => addresses */
    private array $pages = [];

    private function __construct(private readonly string $target) {}

    // ------------------------------------------------------------ builder side

    public static function dir(): string
    {
        return Builder::hubDir() . '/.recordings';
    }

    /** @return array{0: string, 1: string} recording id, token */
    public static function open(): array
    {
        $id = bin2hex(random_bytes(4));
        $token = bin2hex(random_bytes(16));
        $dir = self::dir() . "/$id";
        Files::ensureDir($dir);
        file_put_contents("$dir/token", $token);
        return [$id, $token];
    }

    public static function header(string $id, string $token, int $node): string
    {
        return self::HEADER . ": $id.$token.$node";
    }

    /**
     * What page `$node` used - null when the request recorded nothing (an
     * old system without Sources, a cached answer).
     *
     * @return array{files: list<string>, prefixes: list<string>, pages: array<int, list<string>>}|null
     */
    public static function read(string $id, int $node): ?array
    {
        $file = self::dir() . "/$id/$node.json";
        // the answer may be complete before the request has written its file
        for ($i = 0; $i < 20 && !is_file($file); $i++) {
            usleep(50_000);
        }
        $data = is_file($file) ? json_decode((string) file_get_contents($file), true) : null;
        if (!is_array($data)) {
            return null;
        }
        $pages = [];
        foreach ((array) ($data['pages'] ?? []) as $page => $addresses) {
            $pages[(int) $page] = array_values(array_map('strval', (array) $addresses));
        }
        return [
            'files' => array_values(array_map('strval', (array) ($data['files'] ?? []))),
            'prefixes' => array_values(array_map('strval', (array) ($data['prefixes'] ?? []))),
            'pages' => $pages,
        ];
    }

    public static function close(string $id): void
    {
        Files::remove(self::dir() . "/$id");
    }

    // ------------------------------------------------------------ rendering side

    /** In every request (Frontend::boot()): record when the builder asks for it. */
    public static function startFromRequest(): void
    {
        $value = (string) ($_SERVER['HTTP_X_SIGNAGE_RECORD'] ?? '');
        if ($value === '' || !preg_match('~^([0-9a-f]{8})\.([0-9a-f]{32})\.(\d+)$~', $value, $match)) {
            return;
        }
        $dir = self::dir() . '/' . $match[1];
        $token = is_file("$dir/token") ? trim((string) file_get_contents("$dir/token")) : '';
        if ($token === '' || !hash_equals($token, $match[2])) {
            return;
        }
        $recording = new self("$dir/{$match[3]}.json");
        Sources::push($recording);
        register_shutdown_function([$recording, 'save']);
    }

    public function file(string $path, string $address): string
    {
        $this->files[$path] = true;
        return $address;
    }

    public function prefix(string $path, string $address): string
    {
        $this->prefixes[$path] = true;
        return $address;
    }

    public function page(int $node, string $address): string
    {
        if (!in_array($address, $this->pages[$node] ?? [], true)) {
            $this->pages[$node][] = $address;
        }
        return $address;
    }

    /** @internal shutdown function */
    public function save(): void
    {
        $json = (string) json_encode([
            'files' => array_keys($this->files),
            'prefixes' => array_keys($this->prefixes),
            'pages' => (object) $this->pages,
        ], JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT);
        $temp = $this->target . '.tmp';
        if (@file_put_contents($temp, $json) !== false) {
            @rename($temp, $this->target);
        }
    }
}
