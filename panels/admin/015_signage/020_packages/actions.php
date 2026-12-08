<?php

/** @var \Systopic\Signage\Panels\Root\Admin\Signage\Packages\Panel $this */

use Systopic\Signage\Tables\Packages\Operator as PackageOperator;

$package = $this->packages->package((int) \http::dataset('package_id', 0));

switch ($this->action) {
    case 'addPackage':
        $package = PackageOperator::create();
        $this->scope->save($package);
        $this->state->id = (int) $package->id;
        $this->redraw();
        break;

    case 'saveField':
        if ($package === null) {
            break;
        }
        $problem = PackageOperator::assign($package, (string) \http::dataset('field', ''), (string) \http::values('value', ''), $this->pages);
        if ($problem !== null) {
            \message::error($problem);
        } else {
            $this->scope->save($package);
        }
        $this->redraw();
        break;

    case 'remove':
        if ($package === null) {
            break;
        }
        if ($this->devices->serversWithPackage((int) $package->id) !== []) {
            \message::error('Servers play this package. Choose another package for them first.');
            $this->redraw();
            break;
        }
        $this->scope->remove(...$this->packages->versionsOf($package), ...[$package]);
        $this->state->id = 0;
        $this->redraw();
        break;
}
