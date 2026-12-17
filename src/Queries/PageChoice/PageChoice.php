<?php

declare(strict_types=1);

namespace Systopic\Signage\Queries\PageChoice;

use Systopic\Cms\Queries\Params;
use Systopic\Cms\Tables\Pages\Languages;
use Systopic\Cms\Tables\Pages\Page;
use Systopic\Db\Scope;

/**
 * The pages to choose from — as the page of a player — in the order of the
 * page tree, the address of one of them, and which lie below which.
 */
final class PageChoice
{
    /** @var array<int, array{node: int, parent: int, label: string, depth: int, saved: ?string, modified: ?string, modifiedNode: int}> in tree order */
    public array $pages = [];

    public static function of(Scope $scope): self
    {
        return $scope->objectFor(self::class, 'all', static fn() => self::build($scope));
    }

    /** The export includes every descendant of the assigned page. Keep the
     * latest save in that branch without rewriting the parent page's history. */
    private static function build(Scope $scope): self
    {
        $byParent = [];
        $all = [];
        foreach ($scope->rows(__DIR__ . '/PageChoice.sql', ['lang' => Languages::default()])->looseValues() as $row) {
            $node = (int) $row['node'];
            if (isset($all[$node])) {
                continue;   // '*' and the language both matched
            }
            $all[$node] = $row;
            $byParent[(int) $row['parent']][] = $row;
        }
        $choice = new self();
        $walk = function (int $parent, int $depth) use (&$walk, &$byParent, $choice): void {
            $children = $byParent[$parent] ?? [];
            usort($children, static fn(array $a, array $b): int => (int) $a['ordering'] <=> (int) $b['ordering']);
            foreach ($children as $row) {
                $node = (int) $row['node'];
                $label = trim((string) $row['label']);
                $choice->pages[$node] = ['node' => $node, 'parent' => $parent, 'label' => $label !== '' ? $label : '#' . $node,
                    'depth' => $depth, 'saved' => $row['modified'], 'modified' => $row['modified'], 'modifiedNode' => $node];
                $walk($node, $depth + 1);
                $branch = $choice->pages[$node];
                if ($parent && $branch['modified'] > $choice->pages[$parent]['modified']) {
                    $choice->pages[$parent]['modified'] = $branch['modified'];
                    $choice->pages[$parent]['modifiedNode'] = $branch['modifiedNode'];
                }
            }
        };
        $walk(0, 0);
        return $choice;
    }

    public function label(?int $node): string
    {
        return $node === null ? '' : ($this->pages[$node]['label'] ?? '#' . $node);
    }

    /** Is `$node` the page `$root` or one below it? A NULL root is all pages. */
    public function isWithin(int $node, ?int $root): bool
    {
        if ($root === null) {
            return isset($this->pages[$node]);
        }
        for ($id = $node; isset($this->pages[$id]); $id = $this->pages[$id]['parent']) {
            if ($id === $root) {
                return true;
            }
        }
        return false;
    }

    /** The address of a page, relative to the application root; NULL when it is gone. */
    public static function link(Scope $scope, int $node): ?string
    {
        $params = new Params(lang: Languages::default(), preview: true, nodeType: 'page');
        $page = Page::byId($scope, $params, $node);
        return $page?->link;
    }
}
