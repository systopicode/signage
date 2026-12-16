<?php
declare(strict_types=1);

namespace Systopic\Signage\Hub;

use Systopic\Signage\Export\Builder;
use Systopic\System\Maintenance\RetainedLogs;

/** Private daily files. Only one batch per appliance can await acknowledgement. */
final class SecurityLog
{
    private const PER_DAY = 4194304;
    private const TAIL = 8192; // covers a full batch of 48 IPv6 records

    private static function directory(): string
    {
        return Builder::workDir() . '/denials';
    }

    private static function cutoff(): string
    {
        return gmdate('Y-m-d', time() - RetainedLogs::DAYS * 86400);
    }

    public static function receive(int $server, mixed $packet): ?string
    {
        $id = $packet['id'] ?? null;
        $rows = $packet['rows'] ?? null;
        if ($server <= 0 || !is_string($id) || !preg_match('/^[a-f0-9]{64}$/D', $id)
            || !is_array($rows) || !array_is_list($rows) || !$rows || count($rows) > 48) return null;
        $days = [];
        foreach ($rows as $row) {
            if (!is_array($row) || !array_is_list($row) || count($row) !== 3
                || !is_int($row[0]) || $row[0] <= 0 || $row[0] > (time()+300)*1000000
                || !in_array($row[1], ['ssh', 'wan', 'config'], true)
                || !is_string($row[2]) || strlen($row[2]) > 45 || !filter_var($row[2], FILTER_VALIDATE_IP)) return null;
            $day = gmdate('Y-m-d', intdiv($row[0], 1000000));
            if ($day >= self::cutoff()) $days[$day][] = $row;
        }
        $dir = self::directory();
        if (!is_dir($dir) && !@mkdir($dir, 0700, true) && !is_dir($dir)) return null;
        foreach ($days as $day => $part) {
            $file = @fopen("$dir/$server-$day.jsonl", 'c+b');
            if (!$file) return null;
            try {
                if (!flock($file, LOCK_EX)) return null;
                $size = fstat($file)['size'];
                if (fseek($file, max(0, $size - self::TAIL)) !== 0) return null;
                $tail = stream_get_contents($file);
                if ($tail === false) return null;
                // Truncate only an incomplete write before retrying.
                if ($size && !str_ends_with($tail, "\n")) {
                    $size -= strlen($tail) - (strrpos($tail, "\n") === false ? 0 : strrpos($tail, "\n") + 1);
                    if (!ftruncate($file, $size)) return null;
                }
                $line = json_encode([$id, $part], JSON_THROW_ON_ERROR) . "\n";
                if (str_contains($tail, $line)) continue;
                if ($size + strlen($line) > self::PER_DAY || fseek($file, $size) !== 0
                    || fwrite($file, $line) !== strlen($line) || !fflush($file) || !fsync($file)) return null;
            } finally {
                fclose($file);
            }
        }
        return $id;
    }

    public static function latest(int $server): array
    {
        $rows = [];
        foreach (array_reverse(glob(self::directory() . "/$server-*.jsonl") ?: []) as $path) {
            if (substr($path, -16, 10) < self::cutoff()) break;
            $file = @fopen($path, 'rb');
            if (!$file) continue;
            try {
                if (!flock($file, LOCK_SH)) continue;
                fseek($file, max(0, fstat($file)['size'] - self::TAIL));
                $lines = explode("\n", (string) stream_get_contents($file));
                array_pop($lines);
                foreach (array_reverse($lines) as $line) {
                    $batch = json_decode($line, true);
                    if (!isset($batch[1]) || !is_array($batch[1])) continue;
                    foreach (array_reverse($batch[1]) as $row) {
                        $rows[] = $row;
                        if (count($rows) === 40) return $rows;
                    }
                }
            } finally {
                fclose($file);
            }
        }
        return $rows;
    }

    public static function cleanup(bool $preview, int $limit, float $deadline): array
    {
        $count = 0;
        foreach (glob(self::directory() . '/*.jsonl') ?: [] as $path) {
            if (!preg_match('/^[0-9]+-(\d{4}-\d{2}-\d{2})\.jsonl$/D', basename($path), $m) || $m[1] >= self::cutoff()) continue;
            if ($count >= $limit || microtime(true) >= $deadline) return ['count' => $count, 'more' => true];
            if (!$preview && !unlink($path)) throw new \RuntimeException('Access log cleanup failed.');
            ++$count;
        }
        return ['count' => $count, 'more' => false];
    }
}
