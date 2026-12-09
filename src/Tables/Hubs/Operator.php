<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Hubs;

use Systopic\Db\Type\Text;

/** What a hub can do. Stateless: returns what is to be saved, or a problem. */
final class Operator
{
    public static function create(): Model
    {
        $hub = new Model();
        $hub->name = 'New hub';
        $hub->type = Model::LOCAL;
        return $hub;
    }

    /** Sets a field from the editor; a string is the problem, nothing was changed then. */
    public static function assign(Model $hub, string $field, string $value): ?string
    {
        $value = trim($value);
        switch ($field) {
            case 'name':
                if ($value === '') {
                    return 'A hub needs a name.';
                }
                $hub->name = mb_substr($value, 0, 120);
                return null;
            case 'type':
                if (!isset(Model::TYPES[$value])) {
                    return 'Unknown hub type.';
                }
                $hub->type = $value;
                return null;
            case 'endpoint':
                if ($value !== '' && filter_var($value, FILTER_VALIDATE_URL) === false) {
                    return 'The endpoint must be a URL, e.g. https://hub.example.net/.';
                }
                $hub->endpoint = $value;
                return null;
            case 'notes':
                $hub->notes = new Text($value);
                return null;
        }
        return 'Unknown field.';
    }
}
