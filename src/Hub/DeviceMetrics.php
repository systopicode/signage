<?php

declare(strict_types=1);

namespace Systopic\Signage\Hub;

/** Optional status fields shared by servers and verified players. All sizes are bytes. */
final class DeviceMetrics
{
    public static function validated(array $report): array
    {
        $fields = [];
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
