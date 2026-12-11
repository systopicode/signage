<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Players;

use Systopic\Db\Type\Text;
use Systopic\Signage\Queries\PageChoice\PageChoice;
use Systopic\Signage\Tables\Servers\Model as Server;
use Systopic\System\Tables\Nodes\Model as Node;

/** What a player can do. Stateless: returns what is to be saved, or a problem. */
final class Operator
{
    public static function create(Server $server): Model
    {
        $player = new Model();
        $player->name = 'New player';
        $player->server = $server;
        $player->key = self::newKey();
        return $player;
    }

    /** 16 hex characters: the key in the kiosk URL. */
    public static function newKey(): string
    {
        return bin2hex(random_bytes(8));
    }

    /**
     * Sets a field from the editor; a string is the problem, nothing was changed then.
     *
     * @param array<int, Server> $servers the servers it may move to
     */
    public static function assign(Model $player, string $field, string $value, array $servers, PageChoice $pages): ?string
    {
        $value = trim($value);
        switch ($field) {
            case 'name':
                if ($value === '') {
                    return 'A player needs a name.';
                }
                $player->name = mb_substr($value, 0, 120);
                return null;
            case 'server':
                if (!isset($servers[(int) $value])) {
                    return 'Choose a server.';
                }
                $player->server = $servers[(int) $value];
                return null;
            case 'node':
                if ($value === '') {
                    $player->node = null;
                    return null;
                }
                if (!isset($pages->pages[(int) $value])) {
                    return 'This page does not exist.';
                }
                $player->node = Node::withId((int) $value);
                return null;
            case 'width':
            case 'height':
                $pixels = (int) $value;
                if ($pixels < 100 || $pixels > 16384 || (string) $pixels !== $value) {
                    return 'Width and height are pixels between 100 and 16384.';
                }
                $player->$field = $pixels;
                return null;
            case 'orientation':
                if (!isset(Model::ORIENTATIONS[$value])) {
                    return 'Unknown orientation.';
                }
                // the display is turned: width and height follow
                $turn = ($value === Model::PORTRAIT) !== ($player->height > $player->width);
                if ($turn) {
                    [$player->width, $player->height] = [$player->height, $player->width];
                }
                $player->orientation = $value;
                return null;
            case 'reach':
                if (!isset(Model::REACHES[$value])) {
                    return 'Unknown choice.';
                }
                $player->reach = $value;
                return null;
            case 'input':
                if (!isset(Model::INPUTS[$value])) {
                    return 'Unknown input.';
                }
                $player->input = $value;
                return null;
            case 'notes':
                $player->notes = new Text($value);
                return null;
        }
        return 'Unknown field.';
    }
}
