<?php

declare(strict_types=1);

namespace Systopic\Signage\Gui;

use Systopic\Signage\Hub\DeviceMetrics;
use Systopic\Signage\Tables\Players\Model as Player;
use Systopic\Signage\Tables\Servers\Model as Server;

/**
 * The fields of the signage editors: a label over an input that saves on
 * change. The panel's `saveField` action reads `data-field` here and
 * `data-kind`/`data-object_id` from the surrounding section.
 */
final class Field
{
    private static function e(mixed $value): string
    {
        return htmlspecialchars((string) $value, ENT_QUOTES);
    }

    /** @param list<array{string,string,string,string,4?:string}> $steps */
    public static function publication(array $steps, bool $transferring, string $serverAction = '', string $pageAction = ''): string
    {
        $html = '<ol aria-label="Publication status" class="signageFlow">';
        foreach ($steps as $i => $step) {
            [$icon, $label, $value, $detail] = $step;
            $tone = $step[4] ?? ($transferring && $i === 1 ? 'busy' : 'idle');
            $html .= '<li data-state="' . self::e($tone) . '">'
                . ($i ? '<i class="signageRoute" aria-hidden="true"></i>' : '')
                . '<span><i aria-hidden="true" class="cmsIcon cmsIcon-' . self::e($icon) . '"></i> '
                . self::e($label) . '</span><strong>' . self::e($value) . '</strong><small>' . self::e($detail) . '</small>'
                . ([$pageAction, $serverAction][$i] ?? '') . '</li>';
        }
        return $html . '</ol>';
    }

    public static function progress(array $state, string $server, array $page, array $screen, bool $mayOperate, int $serverId, string $pageAction = ''): string
    {
        $steps = [$page, [!empty($state['standalone']) ? 'crosshairs' : 'sitemap', !empty($state['standalone']) ? 'CMS hub' : 'SERVER · '.$server, $state['label'], $state['note'], $state['tone']], $screen];
        $action = '';
        if (!empty($state['canActivate']) && $mayOperate) {
            $number = (int) $state['next'];
            $action = '<div class="signageRetry"><button type="button" class="button submit" data-cms-action'
                .' data-on_click="activatePublication" data-number="'.$number.'" data-server_id="'.$serverId.'">'
                .'<i class="cmsIcon cmsIcon-play" aria-hidden="true"></i><span>Activate v'.$number.'</span></button>'
                .'<small>Starts playback on all assigned PLAYERS.</small></div>';
        } elseif ($state['retry'] && $mayOperate) {
            $number = (int) $state['next'];
            $action = '<div class="signageRetry"><button type="button" class="button submit" data-cms-action'
                .' data-on_click="retryPublication" data-number="'.$number.'" data-server_id="'.$serverId.'">'
                .'<i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Retry saved v'.$number.'</span></button>'
                .'<small>Reuses the saved build. Later edits are excluded.</small></div>';
        } elseif ($state['status'] === 'pending' && $mayOperate && ($state['online'] || !empty($state['standalone']))) {
            $url = \Systopic\System\Auth\Approval::reviewUrl();
            $action = '<div class="signageRetry" data-awaiting-approval>'
                .($url ? '<a class="button" href="'.self::e($url).'" target="_blank" rel="noopener noreferrer">'
                    .'<i class="cmsIcon cmsIcon-user-key" aria-hidden="true"></i><span>Open approvals</span></a>'
                    .'<small>Confirm this version with your passkey within two minutes.</small>'
                    : '<small>Review requests under Profile → Sign-in &amp; Security.</small>').'</div>';
        }
        return self::publication($steps, false, $action, $pageAction);
    }

    public static function lastSaved(array $page): string
    {
        return 'Last saved · ' . Activity::reported($page['modified'] ?? null);
    }

    private static function pageLinks(int $node): string
    {
        $preview = \http::$siteRoot . '?id=' . $node . '&lang=' . rawurlencode(\Systopic\Cms\Tables\Pages\Languages::default()) . '&preview';
        $edit = \http::$root . 'admin/pages/?id=' . $node;
        return '<a class="button icononly" target="_blank" rel="noopener" href="'.self::e($preview).'" title="Preview" aria-label="Preview"><i class="cmsIcon cmsIcon-eye" aria-hidden="true"></i></a>'
            .'<a class="button icononly ajax" href="'.self::e($edit).'" title="Edit page" aria-label="Edit page"><i class="cmsIcon cmsIcon-pen" aria-hidden="true"></i></a>';
    }

    public static function publishActions(Server $server, ?Player $player, ?int $node): string
    {
        if ($player && !$node) {
            return '<button type="button" class="button" onclick="document.getElementById(&quot;assignment-'.(int)$player->id.'&quot;)?.focus()">'
                .'<i class="cmsIcon cmsIcon-file" aria-hidden="true"></i>Choose a page</button>';
        }
        return '<div class="signageRetry"><button class="button submit" type="button" data-cms-action '
            .Publication::buttonAction($server, 'publish').' data-server_id="'.(int)$server->id.'"'
            .($player ? ' data-node="'.$node.'"' : '').'><i class="cmsIcon cmsIcon-paper-plane" aria-hidden="true"></i>'
            .'<span>'.($server->standalone ? 'Publish to PLAYER' : 'Publish all on this SERVER').'</span></button>'
            .($node ? '<span>'.self::pageLinks($node).'</span>' : '').'</div>';
    }

    public static function changedPages(array $changes, int $active, bool $showLinks = false): string
    {
        $count = count($changes);
        if (!$count) return '';
        $summary = $active
            ? $count.($count === 1 ? ' change' : ' changes').' since v'.$active
            : $count.($count === 1 ? ' page' : ' pages').' to publish';
        $html = '<div class="signageChanges"><strong>'.$summary.'</strong><ul>';
        foreach ($changes as $page) {
            $date = $page['saved'] ?? null;
            $node = (int)($page['node'] ?? 0);
            $html .= '<li><i class="cmsIcon cmsIcon-file" aria-hidden="true"></i>'
                .'<div><span>'.self::e($page['label']).'</span><small>'.self::e($page['reason'])
                .($date ? ' · '.self::e(Activity::reported($date)) : '').'</small></div>'
                .($showLinks && $node ? '<div class="cmsBoxActions">'.self::pageLinks($node).'</div>' : '').'</li>';
        }
        return $html.'</ul></div>';
    }

    public static function pageChoice(array $page, ?string $path): string
    {
        $label = self::e($page['label']);
        return '<button type="button" class="cmsChoice" data-node="'.(int)$page['node'].'" data-page-label="'.$label.'"'
            . ' onclick="const f=this.form;f.elements.value.value=this.dataset.node;'
            . 'f.elements.search.value=this.dataset.pageLabel;this.parentElement.replaceChildren();f.requestSubmit()">'
            . '<i class="cmsIcon cmsIcon-file" aria-hidden="true"></i><span><b>'.$label.'</b><small>'.self::e($path).'</small></span></button>';
    }

    public static function publicationRefresh(): string
    {
        return '<button type="button" data-cms-action aria-label="Refresh status" data-on_click="publicationStatus" data-feedback="none" class="button transparent">'
            .'<i class="cmsIcon cmsIcon-arrows-rotate" aria-hidden="true"></i><span>Refresh status</span></button>';
    }

    public static function livePublication(string $id, string $progress, bool $refreshInHeader = false): string
    {
        return '<cms-live-status id="publication-'.self::e($id).'">'
            .($refreshInHeader ? '' : '<strong>Delivery status</strong>'.self::publicationRefresh())
            .'<div role="status">'.$progress.'</div></cms-live-status>';
    }

    private static function wrap(string $label, string $control, string $class = '', string $hint = ''): string
    {
        $class = trim('field ' . $class);
        $hint = $hint !== '' ? '<small>' . self::e($hint) . '</small>' : '';
        return "<label class='$class'><span>" . self::e($label) . "</span>$control$hint</label>";
    }

    public static function text(string $label, string $field, mixed $value, string $class = '', string $hint = '', string $type = 'text'): string
    {
        $control = "<input type='$type' name='value' data-field='" . self::e($field) . "' data-on_change='saveField' value='" . self::e($value) . "' autocomplete='off' data-1p-ignore data-lpignore='true' spellcheck='false'>";
        return self::wrap($label, $control, $class, $hint);
    }

    public static function textarea(string $label, string $field, mixed $value, string $class = 'is-wide', string $hint = ''): string
    {
        $control = "<textarea name='value' rows='3' data-field='" . self::e($field) . "' data-on_change='saveField'>" . self::e($value) . '</textarea>';
        return self::wrap($label, $control, $class, $hint);
    }

    /** @param array<string|int, string> $options value => label */
    public static function select(string $label, string $field, mixed $value, array $options, string $class = '', string $hint = '', bool $autosave = true, bool $required = false): string
    {
        $html = '';
        foreach ($options as $key => $text) {
            $selected = (string) $key === (string) $value ? ' selected' : '';
            $html .= "<option value='" . self::e($key) . "'$selected>" . self::e($text) . '</option>';
        }
        $change = $autosave ? " data-on_change='saveField'" : '';
        $required = $required ? ' required' : '';
        $control = "<select name='value' data-field='" . self::e($field) . "'$change$required>$html</select>";
        return self::wrap($label, $control, $class, $hint);
    }

    public static function softwareVersion(array $report): string
    {
        $data = DeviceMetrics::validated($report);
        if (!isset($data['softwareVersion'])) return 'Not reported';
        return self::e($data['softwareVersion'] . (isset($data['softwarePackage']) ? ' · ' . $data['softwarePackage'] : ''));
    }

    public static function maintenanceTunnel(array $report, bool $online): string
    {
        [$text, $level, $icon] = match ($online ? ($report['wireguard'] ?? '') : null) {
            'connected' => ['Recent hub contact', 'success', 'circle-check'],
            'disconnected' => ['No confirmed hub contact', 'error', 'circle-exclamation'],
            'inactive' => ['Not configured', 'warning', 'clock'],
            null => ['Status unavailable', 'warning', 'clock'],
            default => ['Not reported', 'warning', 'clock'],
        };
        return '<div class="field"><span>Maintenance VPN</span><div>'
            . self::indicator($text, $level, $icon) . '</div>'
            . '<small>SERVER to WireGuard hub only. SSH and web access are untested.</small></div>';
    }

    public static function connection(string $statusClass, string $status): string
    {
        [$level, $icon] = match ($statusClass) {
            'is-online' => ['success', 'circle-check'],
            'is-offline' => ['error', 'circle-exclamation'],
            default => ['warning', 'clock'],
        };
        return '<div class="field"><span>Connection</span><div>'
            . self::indicator(self::e($status), $level, $icon) . '</div></div>';
    }

    private static function reading(string $text, ?string $level, bool $online, bool $compact = false): string
    {
        if (!$level) return $text;
        [$icon, $label] = match ($level) {
            'error' => ['circle-exclamation', 'Critical'],
            'warning' => ['triangle-exclamation', 'Warning'],
            default => ['circle-check', ''],
        };
        if (!$online) $icon = 'clock';
        if ($label && !$compact) $text .= ' · '.$label;
        return self::indicator($text, $level, $icon, $compact ? $label : '');
    }

    private static function indicator(string $text, string $level, string $icon, string $label = ''): string
    {
        $hint = $label ? ' title="'.$label.'" aria-label="'.$label.'"' : ' aria-hidden="true"';
        return '<span class="signageReading is-'.$level.'"><i class="cmsIcon cmsIcon-'.$icon.'"'.$hint.'></i>'
            . '<span>'.$text.'</span></span>';
    }

    public static function playerHealth(array $report, bool $online): string
    {
        $data = DeviceMetrics::validated($report);
        $levels = DeviceMetrics::levels($data);
        if (!$levels) return 'Unavailable';
        $values = [];
        if (isset($levels['temperatureC'])) {
            $values[] = self::reading('CPU '.$data['temperatureC'].' °C', $levels['temperatureC'], $online, true);
        }
        if (isset($levels['memory'])) {
            [$free, $total] = array_map('intval', explode(' / ', $data['overview']['memory']));
            $values[] = self::reading('RAM '.round(100 * $free / $total).'% free', $levels['memory'], $online, true);
        }
        if (isset($levels['disk'])) {
            $disk = $data['disk'];
            $values[] = self::reading('Storage '.round(100 * $disk['free'] / $disk['total']).'% free', $levels['disk'], $online, true);
        }
        return ($online ? '' : '<small>Last reported</small>')
            . '<div class="signageHealth">'.implode('', $values).'</div>';
    }

    public static function aspectRatio(int $width, int $height): string
    {
        if ($width < 1 || $height < 1) return '';
        $ratio = $width / $height;
        foreach ([[16,9],[16,10],[4,3],[5,4],[3,2],[5,3],[21,9],[32,9],[1,1]] as [$w,$h]) {
            if ($width < $height) [$w,$h] = [$h,$w];
            if (abs($ratio * $h / $w - 1) < 0.005) return $w.':'.$h;
        }
        return number_format($ratio, 2, '.', '').':1';
    }

    public static function screenInfo(array $report): string
    {
        $hw = $report['hardware'] ?? [];
        $vendor = ($hw['vendor'] ?? '') === 'SAM' ? 'Samsung' : ($hw['vendor'] ?? '');
        $monitor = trim($vendor.' '.($hw['monitor'] ?? $hw['product'] ?? ''));
        $items = [
            'Monitor' => $monitor,
            'Connector' => $hw['output'] ?? null,
            'Display size' => $hw['dimensions'] ?? null,
            'Preferred resolution' => $hw['preferred'] ?? null,
            'Product ID' => $hw['product'] ?? null,
            'Display year' => $hw['year'] ?? null,
        ];
        $html = '';
        foreach (array_filter($items) as $label => $value) {
            $html .= '<div class="field"><span>'.$label.'</span><div>'.self::e($value).'</div></div>';
        }
        return $html;
    }

    public static function deviceMetrics(array $report, bool $online, ?string $deviceId = null): string
    {
        $data = DeviceMetrics::validated($report);
        $levels = DeviceMetrics::levels($data);
        $integrity = match ($data['integrity'] ?? null) {
            'changed' => '<strong>Change detected</strong>',
            'unchanged' => 'Matches installation',
            default => 'Unverified',
        };
        $versionLabel = !$online && isset($data['softwareVersion']) ? 'Last reported software version' : 'Software version';
        $integrityLabel = $online ? 'Software integrity' : 'Last reported software integrity';
        $temp = isset($data['temperatureC']) ? $data['temperatureC'] . ' °C' : 'Unavailable';
        $disk = $data['disk'] ?? null;
        $gib = static fn(int $bytes): string => number_format($bytes / 1073741824, 1) . '&nbsp;GiB';
        $storage = $disk ? sprintf('%s of %s used (%d%%) · %s&nbsp;free', $gib($disk['used']), $gib($disk['total']),
            round(100 * $disk['used'] / $disk['total']), $gib($disk['free'])) : 'Unavailable';
        $temp = self::reading($temp, $levels['temperatureC'] ?? null, $online);
        $storage = self::reading($storage, $levels['disk'] ?? null, $online);
        if ($online && isset($data['integrity'])) {
            $integrity = self::reading($integrity, match ($data['integrity']) {
                'changed' => 'error', 'unchanged' => 'success', default => null,
            }, true);
        }
        $tempLabel = !$online && isset($data['temperatureC']) ? 'Last reported CPU temperature' : 'CPU temperature';
        $diskLabel = !$online && $disk ? 'Last reported storage' : 'Storage';
        $extra = '';
        foreach (['uptime' => 'Uptime', 'memory' => 'RAM available / total', 'usb' => 'USB devices'] as $key => $label) {
            $value = $data['overview'][$key] ?? null;
            $extra .= '<div class="field is-wide"><span>' . ($online || $value === null ? $label : 'Last reported ' . ($key === 'uptime' ? 'uptime' : $label))
                . '</span><div>' . self::reading(self::e($value ?? 'Unavailable'), $levels[$key] ?? null, $online) . '</div></div>';
        }
        return '<div class="fieldGrid signageMetrics">'
            . '<div class="field is-wide"><span>Device ID</span><div>' . ($deviceId === null ? 'Not reported' : 'fluxo-' . self::e($deviceId)) . '</div></div>'
            . '<div class="field is-wide"><span>' . $versionLabel . '</span><div>' . self::softwareVersion($data) . '</div></div>' . $extra
            . '<div class="field is-wide"><span>' . $tempLabel . '</span><div>' . $temp . '</div></div>'
            . '<div class="field is-wide"><span>' . $diskLabel . '</span><div>' . $storage . '</div></div>'
            . '<div class="field is-wide"><span>' . $integrityLabel . '</span><div>' . $integrity . '</div></div></div>';
    }

    public static function readonly(string $label, mixed $value, string $class = '', string $hint = ''): string
    {
        $control = "<input type='text' readonly value='" . self::e($value) . "' onclick='this.select()'>";
        return self::wrap($label, $control, $class, $hint);
    }

    /**
     * The pages as options, indented by depth. `$within` limits them to a
     * branch (NULL: all); `$empty` is the label of the empty choice.
     *
     * @param array<int, array{node: int, parent: int, label: string, depth: int}> $pages
     * @return array<string|int, string>
     */
    public static function pageOptions(array $pages, ?callable $within, string $empty): array
    {
        $options = ['' => $empty];
        foreach ($pages as $node => $page) {
            if ($within !== null && !$within($node)) {
                continue;
            }
            $options[$node] = str_repeat("\u{2003}", $page['depth']) . $page['label'];
        }
        return $options;
    }
}
