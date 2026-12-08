<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Packages;

use Systopic\Db\Type\Text;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\System\Tables\Nodes\Model as Node;

/** What a package can do. Stateless: returns what is to be saved, or a problem. */
final class Operator
{
    public static function create(): Model
    {
        $package = new Model();
        $package->name = 'New package';
        return $package;
    }

    /** Sets a field from the editor; a string is the problem, nothing was changed then. */
    public static function assign(Model $package, string $field, string $value, PageChoice $pages): ?string
    {
        $value = trim($value);
        switch ($field) {
            case 'name':
                if ($value === '') {
                    return 'A package needs a name.';
                }
                $package->name = mb_substr($value, 0, 120);
                return null;
            case 'node':
                if ($value === '') {
                    $package->node = null;
                    return null;
                }
                if (!isset($pages->pages[(int) $value])) {
                    return 'This page does not exist.';
                }
                $package->node = Node::withId((int) $value);
                return null;
            case 'autoActivate':
                $package->autoActivate = $value === '1';
                return null;
            case 'notes':
                $package->notes = new Text($value);
                return null;
        }
        return 'Unknown field.';
    }
}
