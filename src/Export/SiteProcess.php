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
        private readonly int $timeout = 120,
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
        $payload = json_encode(
            ['path' => $uri, 'output' => 'html', 'server' => $server] + ($get !== [] ? ['get' => $get] : []),
            JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR,
        );

        // Files keep the parent free to enforce the deadline on Windows and Unix.
        $input = tmpfile();
        $output = tmpfile();
        $errors = tmpfile();
        if ($input === false || $output === false || $errors === false
            || fwrite($input, $payload) !== strlen($payload) || !rewind($input)) {
            throw new RuntimeException("Cannot prepare the render request for $url.");
        }
        $process = @proc_open(
            [$this->php(), '-d', 'auto_prepend_file=' . __DIR__ . '/site-process.prepend.php', $this->publicDir . '/index.php', '-'],
            [$input, $output, $errors],
            $pipes,
            $this->publicDir,
        );
        if (!is_resource($process)) {
            throw new RuntimeException("Cannot render $url: the PHP for the command line does not start ({$this->php()}).");
        }

        try {
            $deadline = hrtime(true) + $this->timeout * 1_000_000_000;
            while (($state = proc_get_status($process))['running']) {
                if (hrtime(true) >= $deadline) {
                    proc_terminate($process, 9);
                    throw new RuntimeException("Cannot render $url: the request timed out after {$this->timeout} seconds.");
                }
                usleep(20_000);
            }
        } finally {
            proc_close($process);
        }
        rewind($errors);
        $stderr = (string) stream_get_contents($errors);
        $hasStatus = preg_match('~\R' . self::STATUS_MARK . '([1-5][0-9]{2})\R\z~', $stderr, $status) === 1;
        if ($state['exitcode'] !== 0 || !$hasStatus) {
            $detail = $hasStatus ? substr($stderr, 0, -strlen($status[0])) : $stderr;
            $said = trim(preg_replace('~\s+~', ' ', $detail) ?? '');
            throw new RuntimeException("Cannot render $url: the request failed (exit {$state['exitcode']})"
                . ($hasStatus ? '' : ' without an HTTP status')
                . ($said !== '' ? ': ' . mb_substr($said, 0, 300) : '.'));
        }
        rewind($output);
        return [(int) $status[1], (string) stream_get_contents($output)];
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
