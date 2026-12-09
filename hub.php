<?php

/**
 * Entry of the hub protocol v1 (Systopic\Signage\Frontend::early(),
 * included by loader.php in the global scope).
 */

\Systopic\Signage\Hub\Endpoint::handle((string) \app::request()->rawpath);
