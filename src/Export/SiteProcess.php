<?php

declare(strict_types=1);

namespace Systopic\Signage\Export;

use RuntimeException;
use Systopic\System\Setup\Scripts;

/**
 * Runs one request of the site in a PHP process of its own, through the
 * CLI entry of the front controller (`php public/index.php -`, payload on
 * STDIN; systopic/system `.cursor/docs/cli-testing.md`). Without a user and
 * a session, so the answer is what an anonymous visitor gets, but without
 * the network: no certificate, no proxy, no redirect from Apache.
 *
 * The request looks as if it came to `$siteUrl` (host, scheme, port,
 * application root), so the site resolves it and writes its addresses as on
 * the web. `site-process.prepend.php` switches the debug panel off and
 * reports the status code, which the CLI sends nowhere.
 *
 * The PHP for the command line: `SIGNAGE_PHP_CLI` in the environment, else
 * the one beside the PHP of this request (Scripts::php()).
 */
final class SiteProcess
{
    public const ENV_PHP = 'SIGNAGE_PHP_CLI';

    /** Pages render the project scripts only for a browser. */
    private const USER_AGENT = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36 FluxoSignage/1';

    /** the same in site-process.prepend.php */
    private const STATUS_MARK = 'signage-status:';

    private ?string $php = null;

    /** @var array<string, string> the $_SERVER entries every request gets */
    private readonly array $server;

    private readonly string $root;

    public function __construct(
        /** `public/` of the project, native */
        private readonly string $publicDir,
        /** where the site is on the web, with the application root as its path */
        string $siteUrl,
    ) {
        $parts = parse_url($siteUrl);
        $scheme = strtolower((string) ($parts['scheme'] ?? ''));
        if (!in_array($scheme, ['http', 'https'], true) || !isset($parts['host'])) {
            throw new RuntimeException('The CMS address must use HTTP or HTTPS.');
        }
        $this->root = rtrim((string) ($parts['path'] ?? '/'), '/') . '/';
        $port = (int) ($parts['port'] ?? ($scheme === 'https' ? 443 : 80));
        $host = (string) $parts['host'] . (isset($parts['port']) ? ':' . $port : '');
        $public = rtrim(str_replace('\\', '/', (string) (realpath($publicDir) ?: $publicDir)), '/');
        $documentRoot = str_ends_with($public, rtrim($this->root, '/')) && $this->root !== '/'
            ? substr($public, 0, -strlen(rtrim($this->root, '/')))
            : $public;
        $this->server = [
            'HTTP_HOST' => $host,
            'SERVER_NAME' => (string) $parts['host'],
            'SERVER_PORT' => (string) $port,
            'SCRIPT_NAME' => $this->root . 'index.php',
            'DOCUMENT_ROOT' => $documentRoot,
            'HTTP_USER_AGENT' => self::USER_AGENT,
        ] + ($scheme === 'https' ? ['HTTPS' => 'on'] : []);
    }

    /**
     * GET `$url` (below the application root) as a visitor would.
     *
     * @param list<string> $headers request headers, `Name: value`
     * @return array{0: int, 1: string} status, body
     */
    public function get(string $url, array $headers = []): array
    {
        $uri = $this->root . ltrim($url, '/');
        $query = (string) (parse_url($uri, PHP_URL_QUERY) ?? '');
        $get = [];
        parse_str($query, $get);
        $server = $this->server + ['QUERY_STRING' => $query];
        foreach ($headers as $header) {
            [$name, $value] = array_map('trim', explode(':', $header, 2)) + [1 => ''];
            $server['HTTP_' . strtoupper(str_replace('-', '_', $name))] = $value;
        }
        $payload = (string) json_encode(
            ['path' => $uri, 'output' => 'html', 'server' => $server] + ($get !== [] ? ['get' => $get] : []),
            JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE,
        );

        $errors = (string) tempnam(sys_get_temp_dir(), 'sig');
        try {
            $process = @proc_open(
                [$this->php(), '-d', 'auto_prepend_file=' . __DIR__ . '/site-process.prepend.php', $this->publicDir . '/index.php', '-'],
                [0 => ['pipe', 'r'], 1 => ['pipe', 'w'], 2 => ['file', $errors, 'w']],
                $pipes,
                $this->publicDir,
            );
            if (!is_resource($process)) {
                throw new RuntimeException("Cannot render $url: the PHP for the command line does not start ({$this->php()}).");
            }
            fwrite($pipes[0], $payload);
            fclose($pipes[0]);
            $body = (string) stream_get_contents($pipes[1]);
            fclose($pipes[1]);
            $exit = proc_close($process);
            $stderr = (string) file_get_contents($errors);
        } finally {
            @unlink($errors);
        }
        $at = strrpos($stderr, self::STATUS_MARK);
        if ($at === false) {
            $said = trim(preg_replace('~\s+~', ' ', $stderr) ?? '');
            throw new RuntimeException("Cannot render $url: the request ended without a status (exit $exit)"
                . ($said !== '' ? ': ' . mb_substr($said, 0, 300) : '.'));
        }
        return [(int) substr($stderr, $at + strlen(self::STATUS_MARK)), $body];
    }

    private function php(): string
    {
        if ($this->php !== null) {
            return $this->php;
        }
        $php = getenv(self::ENV_PHP);
        $php = $php !== false && $php !== '' ? $php : Scripts::php();
        if ($php === null) {
            throw new RuntimeException('No PHP for the command line next to ' . PHP_BINARY . ': set ' . self::ENV_PHP . ' in the environment of the CMS.');
        }
        return $this->php = $php;
    }
}
