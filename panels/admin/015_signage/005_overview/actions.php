<?php

/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Overview\Panel $this */

use Systopic\Signage\Queries\Activity\Activity;
use Systopic\Signage\Tables\Events\Model as Event;
use Systopic\System\Auth\Session;

if (\http::method() !== 'PUT') {
    return;
}

switch ($this->action) {
    case 'filterEvents':
        $value = (string) \http::values('value', '');
        switch (\http::dataset('filter')) {
            case 'type':
                $this->state->eventType = isset(Event::TYPES[$value]) ? $value : '';
                break;
            case 'device':
                $this->state->eventDevice = match ($value[0] ?? '') {
                    's' => $this->devices->server((int) substr($value, 1)) !== null ? $value : '',
                    'p' => $this->devices->player((int) substr($value, 1)) !== null ? $value : '',
                    default => '',
                };
                break;
        }
        $this->updateView('main');
        break;

    case 'clearLog':
        if (!Session::isSuperuser()) {
            \message::error('Only a superuser can clear logs.');
            return;
        }
        Activity::clearEvents($this->scope);
        $this->updateView('main');
        break;
}
