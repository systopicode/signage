<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

/** Optional status fields shared by servers and verified players. All sizes are bytes. */
final class DeviceMetrics
{
    public static function validated(array $report): array
    {
        $fields = [];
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
