<?php

declare(strict_types=1);

namespace Systopic\Signage\Http;

/**
 * Answers that end the request: a file (in parts when asked), JSON, an
 * error. For the routes of the package that answer before the panel tree
 * (preview, hub) — nothing of the debug tool or a buffer goes in front.
 */
final class Send
{
    public const TYPES = [
        'html' => 'text/html', 'json' => 'application/json', 'css' => 'text/css', 'js' => 'text/javascript',
        'svg' => 'image/svg+xml', 'txt' => 'text/plain',
        'webp' => 'image/webp', 'jpg' => 'image/jpeg', 'jpeg' => 'image/jpeg', 'png' => 'image/png', 'gif' => 'image/gif', 'avif' => 'image/avif', 'ico' => 'image/x-icon',
        'mp4' => 'video/mp4', 'webm' => 'video/webm', 'mov' => 'video/quicktime', 'mp3' => 'audio/mpeg', 'm4a' => 'audio/mp4', 'wav' => 'audio/wav',
        'woff2' => 'font/woff2', 'woff' => 'font/woff', 'ttf' => 'font/ttf', 'otf' => 'font/otf', 'pdf' => 'application/pdf',
    ];

    public static function typeOf(string $file): string
    {
        return self::TYPES[strtolower(pathinfo($file, PATHINFO_EXTENSION))] ?? 'application/octet-stream';
    }

    /** A file as it is; a `Range` request gets its part (videos seek, downloads resume). */
    public static function file(string $file, string $type, string $cacheControl): never
    {
        self::clearOutput();
        set_time_limit(0);
        $handle = @fopen($file, 'rb');
        if ($handle === false) {
            self::fail(404, 'File unavailable');
        }
        $size = (int) fstat($handle)['size'];
        header("Cache-Control: $cacheControl");
        $from = 0;
        $to = $size - 1;
        if (preg_match('~^bytes=(\d*)-(\d*)$~', (string) ($_SERVER['HTTP_RANGE'] ?? ''), $range) && ($range[1] !== '' || $range[2] !== '')) {
            $from = $range[1] === '' ? max(0, $size - (int) $range[2]) : (int) $range[1];
            $to = $range[1] !== '' && $range[2] !== '' ? min((int) $range[2], $size - 1) : $size - 1;
            if ($from > $to) {
                http_response_code(416);
                header("Content-Range: bytes */$size");
                exit;
            }
            http_response_code(206);
            header("Content-Range: bytes $from-$to/$size");
        }
        header("Content-Type: $type");
        header('Content-Length: ' . ($to - $from + 1));
        header('Accept-Ranges: bytes');
        header('X-Content-Type-Options: nosniff');
        if (($_SERVER['REQUEST_METHOD'] ?? '') === 'HEAD') {
            exit;
        }
        fseek($handle, $from);
        for ($left = $to - $from + 1; $left > 0 && !connection_aborted(); $left -= strlen($part)) {
            $part = (string) fread($handle, min(8 * 1024 * 1024, $left));
            if ($part === '') {
                break;
            }
            echo $part;
            flush();
        }
        fclose($handle);
        exit;
    }

    public static function text(string $content, string $type): never
    {
        self::clearOutput();
        header("Content-Type: $type; charset=utf-8");
        header('X-Content-Type-Options: nosniff');
        header('Content-Length: ' . strlen($content));
        header('Cache-Control: no-store');
        echo $content;
        exit;
    }

    public static function json(mixed $data, int $status = 200): never
    {
        http_response_code($status);
        self::text((string) json_encode($data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE), 'application/json');
    }

    public static function fail(int $status, string $text): never
    {
        http_response_code($status);
        self::text($text, 'text/plain');
    }

    /** Nothing of the debug tool or a buffer in front of the answer. */
    public static function clearOutput(): void
    {
        foreach (['systopic\debug\sysdebug', 'sysdebug'] as $class) {
            if (class_exists($class, false) && $class::$debug !== null) {
                $class::$debug->erase(true);
            }
        }
        while (ob_get_level() > 0) {
            ob_end_clean();
        }
    }
}
