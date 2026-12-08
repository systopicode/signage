<?php

declare(strict_types=1);

namespace Systopic\Signage\Tables\Servers;

use Systopic\Db\Type\Text;
use Systopic\Signage\Tables\Hubs\Model as Hub;
use Systopic\Signage\Tables\Packages\Model as Package;

/** What a server can do. Stateless: returns what is to be saved, or a problem. */
final class Operator
{
    public static function create(Hub $hub): Model
    {
        $server = new Model();
        $server->name = 'New server';
        $server->hub = $hub;
        $server->key = self::newKey();
        return $server;
    }

    /** 16 hex characters: the identity at the hub. */
    public static function newKey(): string
    {
        return bin2hex(random_bytes(8));
    }

    /**
     * Sets a field from the editor; a string is the problem, nothing was changed then.
     *
     * @param array<int, Hub> $hubs     the hubs it may move to
     * @param array<int, Package> $packages the packages it may play
     */
    public static function assign(Model $server, string $field, string $value, array $hubs, array $packages): ?string
    {
        $value = trim($value);
        switch ($field) {
            case 'name':
                if ($value === '') {
                    return 'A server needs a name.';
                }
                $server->name = mb_substr($value, 0, 120);
                return null;
            case 'hub':
                if (!isset($hubs[(int) $value])) {
                    return 'Choose a hub.';
                }
                $server->hub = $hubs[(int) $value];
                return null;
            case 'package':
                if ($value === '') {
                    $server->package = null;
                    return null;
                }
                if (!isset($packages[(int) $value])) {
                    return 'This package does not exist.';
                }
                $server->package = $packages[(int) $value];
                return null;
            case 'vpnAddress':
                if ($value !== '' && filter_var($value, FILTER_VALIDATE_IP) === false) {
                    return 'The VPN address must be an IP address, e.g. 10.8.0.12.';
                }
                $server->vpnAddress = $value;
                return null;
            case 'notes':
                $server->notes = new Text($value);
                return null;
        }
        return 'Unknown field.';
    }
}
