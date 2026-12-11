<?php

declare(strict_types=1);

namespace Systopic\Signage\Preview;

/** Short-lived access to exactly one CMS preview on the dedicated host. */
final class Access
{
    private const LIFETIME = 1800;

    private function __construct(private string $origin, private string $authority, private string $key) {}

    public static function configuredOrigin(): ?string
    {
        $origin = (string) getenv('SIGNAGE_PREVIEW_ORIGIN');
        $url = parse_url($origin);
        if (!is_array($url) || ($url['scheme'] ?? null) !== 'https'
            || isset($url['user']) || isset($url['pass'])
            || isset($url['query']) || isset($url['fragment']) || !in_array($url['path'] ?? '', ['', '/'], true)) {
            return null;
        }
        $host = strtolower($url['host'] ?? '');
        if (!self::dnsName($host)) {
            return null;
        }
        $port = $url['port'] ?? 443;
        return 'https://' . $host . ($port === 443 ? '' : ':' . $port);
    }

    public static function load(): ?self
    {
        $origin = self::configuredOrigin();
        $key = (string) getenv('SIGNAGE_PREVIEW_SIGNING_KEY');
        if ($origin === null || preg_match('~^[0-9a-f]{64}$~iD', $key) !== 1) {
            return null;
        }
        return new self($origin, substr($origin, strlen('https://')), hex2bin($key));
    }

    public static function isPreviewHost(): bool
    {
        $origin = self::configuredOrigin();
        $authority = strtolower((string) ($_SERVER['HTTP_HOST'] ?? ''));
        return $origin !== null && preg_replace('~:443$~D', '', $authority) === substr($origin, strlen('https://'));
    }

    public function isSeparateFrom(string $cmsUrl): bool
    {
        $cmsHost = strtolower(rtrim((string) parse_url($cmsUrl, PHP_URL_HOST), '.'));
        $previewHost = (string) parse_url($this->origin, PHP_URL_HOST);
        if (!self::dnsName($cmsHost)) {
            return false;
        }
        // Without a public suffix database, use different DNS suffix pairs as a
        // conservative check that no registrable cookie domain can be shared.
        return array_slice(explode('.', $cmsHost), -2) !== array_slice(explode('.', $previewHost), -2);
    }

    public function link(string $path, int $now): string
    {
        $expires = $now + self::LIFETIME;
        return $this->origin . $path . $expires . '.' . $this->signature($path, $expires) . '/player/';
    }

    public function accepts(string $path, string $token, int $now): bool
    {
        if (preg_match('~^([1-9][0-9]{0,11})\.([0-9a-f]{64})$~D', $token, $parts) !== 1) {
            return false;
        }
        $expires = (int) $parts[1];
        return $expires > $now && $expires <= $now + self::LIFETIME
            && hash_equals($this->signature($path, $expires), $parts[2]);
    }

    private function signature(string $path, int $expires): string
    {
        return hash_hmac('sha256', "signage-preview-v1\n" . $this->authority . "\n" . $path . "\n" . $expires, $this->key);
    }

    private static function dnsName(string $host): bool
    {
        return strlen($host) <= 253
            && preg_match('~^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$~D', $host) === 1;
    }
}
