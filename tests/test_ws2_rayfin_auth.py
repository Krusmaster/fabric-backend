"""Round WS2: the Rayfin connector's source identity (`connector add --auth`, `auth.type` in rayfin/rayfin.yml).

Microsoft Learn, "Connect Fabric Apps to Fabric data" (learn.microsoft.com/fabric/apps/connectors, updated
16 December 2026): SQL connector types "default to application authentication. They access the source as the app
identity, currently the app item owner. You can explicitly choose delegated authentication to use each signed-in
caller's source permissions instead." Before WS2 the generated `connector add` named no mode, so every viewer read as
the owner. With KRUSGRAPH_RAYFIN_AUTH_EXPLICIT off and no choice the output stays byte for byte as before; on, it names
`delegated`; a caller can name `application`, and then the README says plainly what that means.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from fabric_backend import Schema, plan, rayfin_app, server
from fabric_backend.rayfin import AUTH_SWITCH, connector_auth, rayfin_files

ROOT = Path(__file__).resolve().parent.parent
EX = ROOT / "examples"
README = "rayfin/connectors/shop/README.generated.md"
ADD = "npx rayfin connector add --type fabric-sqlanalytics --workspace-id <ws> --item-id <item> --name shop --operations read"

# sha256 of the outputs below, generated from origin/main before WS2 (965638180fdc) with the same inputs
BEFORE = {
    "rayfin_files": "fe5e67a6af85bddd4aabccaa013acdff7e42036fb044dc5b0741a0982d5aafa5",
    "package": "74d84f853c052e6acc8dfe2921c4c811b746c9dfe77093192d7ae3d1cab55768",
    "commands": "332b7737193bde7572b1e15779077fabec956f381c8941a0fcaefa19f4aabc08",
    "publish_script": "a2d02c9ca6deddd01c6a9ea0cd7e37ca92160d7d96d1589a54373622de122ed4",
    "readme": "dc74c1f4c2e83812663ea2fde09abd749b43c81d71500ceb19b2c8533ba278a9",
}


def _rows(name):
    with open(EX / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def shop():
    keys: dict[str, list[str]] = {}
    for r in _rows("keys.csv"):
        keys.setdefault(r["table_name"], []).append(r["column_name"])
    return plan(Schema.from_information_schema(_rows("columns.csv")), keys)


def _h(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _outputs(shop, auth=None) -> dict:
    pkg = rayfin_app.package(shop, rayfin_app.resolve(rayfin_app.options(shop), None), title="shop app", auth=auth)
    cmds = rayfin_app.commands("shop", "fabric-sqlanalytics", "demo ws", "WS", "ITEM", "shop_app", auth)
    api = rayfin_app.api_summary(shop, "shop", "SqlAnalyticsEndpoint")
    return {"rayfin_files": rayfin_files(shop, "shop", auth=auth), "package": pkg["files"], "commands": cmds,
            "publish_script": rayfin_app.publish_script("shop", "fabric-sqlanalytics", "demo ws", "WS", "ITEM", "shop_app", auth),
            "readme": rayfin_app.readme("shop_app", pkg["pages"], api, cmds, rayfin_app.NOT_PUBLISHED_WHY, pkg["design"], auth)}


@pytest.mark.parametrize("value", [None, "", "0", "false", "off"])
def test_switch_off_keeps_the_output_byte_for_byte(shop, monkeypatch, value):
    if value is None:
        monkeypatch.delenv(AUTH_SWITCH, raising=False)
    else:
        monkeypatch.setenv(AUTH_SWITCH, value)
    out = _outputs(shop)
    assert {k: _h(v) for k, v in out.items()} == BEFORE
    assert "--auth" not in json.dumps(out) and "auth.type" not in json.dumps(out)


def test_switch_on_makes_delegated_the_default_and_says_each_user_needs_read_permission(shop, monkeypatch):
    monkeypatch.setenv(AUTH_SWITCH, "1")
    assert connector_auth(None) == "delegated"
    files = rayfin_files(shop, "shop")
    readme = files[README]
    assert f"{ADD} --auth delegated`" in readme
    assert "## Who reads the data: each user, as themselves" in readme
    assert "Each user needs read permission on the\nsource item (`fabric-sqlanalytics`)" in readme
    assert "`auth.type: delegated`" in readme and "Warning" not in readme
    out = _outputs(shop)
    assert out["commands"][2]["command"].endswith("--operations read --auth delegated")
    script = out["publish_script"]
    assert "CONNECTOR_AUTH='delegated'\n" in script and '--operations read --auth "$CONNECTOR_AUTH"' in script
    assert "auth.type in rayfin/rayfin.yml is delegated" in script
    assert "each user, as themselves" in out["readme"]
    assert any(p.endswith("README.generated.md") and "each user, as themselves" in c for p, c in out["package"].items())
    # the entity files, the wiring and the page are the same with or without the switch
    monkeypatch.delenv(AUTH_SWITCH)
    before = rayfin_files(shop, "shop")
    assert {p: c for p, c in files.items() if p != README} == {p: c for p, c in before.items() if p != README}


def test_explicit_application_says_every_viewer_reads_as_the_owner(shop, monkeypatch):
    for switch in ("1", "0"):                       # an explicit choice wins over the switch either way
        monkeypatch.setenv(AUTH_SWITCH, switch)
        readme = rayfin_files(shop, "shop", auth="application")[README]
        assert f"{ADD} --auth application`" in readme
        assert "## Who reads the data: everyone, as the app item's owner" in readme
        assert "Warning: the connector uses application authentication" in readme
        assert "Every viewer of the app reads the data as the app item's owner" in readme
        assert "Each user needs read permission" not in readme
    out = _outputs(shop, "application")
    assert "Every viewer of the app reads the data as the app item's owner" in out["readme"]
    assert out["commands"][2]["command"].endswith("--auth application")
    assert rayfin_files(shop, "shop", auth=" Delegated ")[README].count("--operations read --auth delegated`") == 1


@pytest.mark.parametrize("bad", ["owner", "workspace-identity", "anonymous", "delegated,application"])
def test_an_invalid_value_is_refused(shop, bad):
    with pytest.raises(ValueError, match="auth must be one of"):
        connector_auth(bad)
    with pytest.raises(ValueError, match="auth must be one of"):
        rayfin_files(shop, "shop", auth=bad)
    with pytest.raises(ValueError):
        rayfin_app.package(shop, rayfin_app.resolve(rayfin_app.options(shop), None), auth=bad)


def test_the_mcp_tool_takes_auth_and_refuses_an_invalid_value_before_reading(shop, monkeypatch):
    monkeypatch.delenv(AUTH_SWITCH, raising=False)
    monkeypatch.setattr(server, "_headers", lambda ctx: {})
    monkeypatch.setattr(rayfin_app, "preflight", lambda h, s: {"status": "on"})
    read = []
    monkeypatch.setattr(server, "_plan", lambda *a, **k: read.append(a) or (shop, {"type": "Lakehouse"}, {}))
    bad = json.loads(server.rayfin_connector(workspace="demo", source="shop_lh", schema="shop", auth="owner"))
    assert "error" in bad and "auth must be one of" in bad["error"] and read == []
    files = json.loads(server.rayfin_connector(workspace="demo", source="shop_lh", schema="shop", connector="shop",
                                               auth="application"))
    assert "Every viewer of the app reads the data as the app item's owner" in files[README]
    plain = json.loads(server.rayfin_connector(workspace="demo", source="shop_lh", schema="shop", connector="shop"))
    assert plain == rayfin_files(shop, "shop")
