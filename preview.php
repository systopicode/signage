<?php

/**
 * Entry of the version preview (Systopic\Signage\Frontend::early(),
 * included by loader.php in the global scope).
 */

\Systopic\Signage\Preview\Server::handle((string) \app::request()->rawpath);
