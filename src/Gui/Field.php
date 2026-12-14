<?php

declare(strict_types=1);

namespace Systopic\Signage\Gui;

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
