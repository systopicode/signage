<?php
use Systopic\System\Dom\Contracts\{RenderNode,RenderTree};
use Systopic\System\Dom\Renderer\{DomRenderer,DomRendererSession};
use Systopic\System\Dom\Tree\DomLayerTree;
use Systopic\System\Dom\Dependencies;

// Exercise the real session round trip, including the loss of HTML from slices.
class DeviceDiff implements RenderNode, RenderTree {
    public bool $compareRenderedViews = true;
    public ?DomLayerTree $layers = null;
    private DomRenderer $renderer;
    private array $previous = [];
    public function getAddress(): string { return 'devices'; }
    public function getLayerIdentity(): string { return 'devices'; }
    public function getDebugIdentity(): string { return 'devices'; }
    public function getLayerPath(): array { return ['devices']; }
    public function getViewsToBeUpdated(): array { return ['deviceMessages']; }
    public function getViewBasePath(): string { return ''; }
    public function getRenderSource(): string { return 'panel'; }
    public function findByLayerPath(array $path): ?RenderNode { return $this; }

    public function slot(string $name, callable $render): void {
        $layer = $this->layers->create('openView', [$name], $this, 'diff');
        $layer->markOpened($this);
        $this->layers->registerReference($this, $name, $layer);
        $this->renderer->addReference($this->previous[$name] ?? null, $layer, $this);
        $this->layers->addSlice();
        Dependencies::add('device');
        $render($this);
        $this->layers->close();
    }

    public function capture(string $kind): object {
        $tree = $this->layers = new DomLayerTree();
        $this->renderer = new DomRenderer($tree, new DomRendererSession());
        Dependencies::attach($tree);
        Dependencies::wrote('device');
        $tree->create('getDiff', [], $this, 'diff');
        $tree->addSlice();
        $this->slot($kind, function () use ($kind) {
            include dirname(__DIR__,2).'/panels/admin/015_signage/010_devices/'.$kind.'.tpl.php';
        });
        $tree->closeLast();
        $this->previous = unserialize(serialize($tree->getReferencesByPanelAddress()['devices']));
        $this->layers = null;
        return $tree->root()->export()->childLayers[0];
    }
}
