<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

/** Optional status fields shared by servers and verified players. All sizes are bytes. */
final class DeviceMetrics
{
    /** An absent report is different from a SERVER with no tunnel configured. */
    public static function vpnAddress(array $report): string
    {
        $ip = $report['vpnAddress'] ?? null;
        if (($report['contentOnly'] ?? false) !== true || !is_string($ip)) return 'Not reported';
        if ($ip === '') return 'Not configured';
        return filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4) ?: 'Not reported';
    }

    /** Display only. Never infer a device number from its editable name or CMS row ID. */
    public static function deviceId(array $report, ?string $playerKey = null): ?string
    {
        if (($report['contentOnly'] ?? false) !== true) return null;
        $routes = $report['screenshotRoutes'] ?? [];
        if ($playerKey === null) {
            $id = $routes['server'] ?? null;
        } else {
            $digest = hash('sha256', $playerKey);
            $route = $routes['players'][$digest] ?? null;
            $managed = $report['managedPlayers'][$playerKey]['id'] ?? '';
            if ($route !== null && $managed !== '' && $route !== $managed) return null;
            $id = $route ?? ($managed !== '' ? $managed : ($report['lastPlayerIds'][$digest] ?? null));
        }
        return is_string($id) && preg_match('~^[0-9]{4}$~D', $id) ? $id : null;
    }

    /** CMS indicators, not hardware shutdown limits. Only use validated device reports. */
    public static function levels(array $data): array
    {
        $levels = [];
        if (isset($data['temperatureC'])) {
            $c = $data['temperatureC'];
            $levels['temperatureC'] = $c >= 80 ? 'error' : ($c >= 70 ? 'warning' : 'success');
        }
        if (isset($data['overview']['memory'])) {
            [$available, $total] = array_map('intval', explode(' / ', $data['overview']['memory']));
            $levels['memory'] = self::capacity($available, $total);
        }
        if (isset($data['disk'])) {
            $levels['disk'] = self::capacity($data['disk']['free'], $data['disk']['total']);
        }
        return $levels;
    }

    private static function capacity(int $free, int $total): string
    {
        return $free * 100 <= $total * 5 ? 'error' : ($free * 100 <= $total * 15 ? 'warning' : 'success');
    }

    public static function validated(array $report): array
    {
        $fields = [];
        $version = $report['softwareVersion'] ?? null;
        if (is_string($version) && preg_match('/^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}(?:-debug)?$/D', $version)) {
            $fields['softwareVersion'] = $version;
            if (in_array($report['softwarePackage'] ?? null, ['DEB', 'APK'], true)) {
                $fields['softwarePackage'] = $report['softwarePackage'];
            }
        }
        if (in_array($report['integrity'] ?? null, ['changed', 'unchanged', 'unverified'], true)) {
            $fields['integrity'] = $report['integrity'];
        }
        $overview = $report['overview'] ?? [];
        foreach ([
            'uptime' => '~^[0-9]{1,6} d [0-9]{1,2} h [0-9]{1,2} min$~D',
            'memory' => '~^[0-9]{1,9} / [0-9]{1,9} MiB$~D',
            'usb' => '~^(?:None detected|(?:Audio|Input|Printer|Storage|Hub|Video|Other)(?:[, +]+(?:Audio|Input|Printer|Storage|Hub|Video|Other))*(?:,? …)?)$~D',
        ] as $key => $pattern) {
            $value = $overview[$key] ?? null;
            if (is_string($value) && strlen($value) <= 256 && preg_match($pattern, $value)) {
                if ($key === 'memory') {
                    [$available, $total] = array_map('intval', explode(' / ', $value));
                    if (!$total || $available > $total) continue;
                }
                $fields['overview'][$key] = $value;
            }
        }
        $temperature = $report['temperatureC'] ?? null;
        if (is_int($temperature) && $temperature >= -40 && $temperature <= 150) {
            $fields['temperatureC'] = $temperature;
        }
        $disk = $report['disk'] ?? null;
        if (is_array($disk)) {
            $total = $disk['total'] ?? null;
            $free = $disk['free'] ?? null;
            if (is_int($total) && $total > 0 && $total <= 9007199254740991
                && is_int($free) && $free >= 0 && $free <= $total) {
                // Older agents only report available bytes, which exclude reserved space.
                $used = array_key_exists('used', $disk) ? $disk['used'] : $total - $free;
                if (is_int($used) && $used >= 0 && $used <= $total - $free) {
                    $fields['disk'] = compact('total', 'used', 'free');
                }
            }
        }
        return $fields;
    }
}
