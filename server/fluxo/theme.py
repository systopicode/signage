"""Use the Player's local web assets for the standalone Server Config."""
from pathlib import Path


def player_config_assets():
    try:
        from .config_assets import PLAYER_ASSETS
    except ModuleNotFoundError:
        assets = Path(__file__).resolve().parents[2] / "player/app/src/main/assets"
        if not assets.is_dir():
            return {}
        return {name: (assets / name).read_bytes() for name in ("player-ui.css", "player-ui.js", "inter.woff2", "Inter-OFL.txt")}
    return PLAYER_ASSETS


def config_template(template):
    html = template.read_text(encoding="utf-8")
    if "/* shared-config-css */" not in html:
        return html
    assets = template.resolve().parents[1] / "player/app/src/main/assets"
    return html.replace("/* shared-config-css */", (assets / "player-ui.css").read_text(encoding="utf-8")).replace(
        "<!-- shared-config-logo -->", (assets / "fluxo-logo.svg").read_text(encoding="utf-8").strip()
    )
