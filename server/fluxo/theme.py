"""Use the Player's local web assets for the standalone Server Config."""


def config_template(template):
    html = template.read_text(encoding="utf-8")
    if "/* shared-config-css */" not in html:
        return html
    assets = template.resolve().parents[1] / "player/app/src/main/assets"
    return html.replace("/* shared-config-css */", (assets / "player-ui.css").read_text(encoding="utf-8")).replace(
        "<!-- shared-config-logo -->", (assets / "fluxo-logo.svg").read_text(encoding="utf-8").strip()
    )
