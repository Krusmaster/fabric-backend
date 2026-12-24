"""Round IR1 (2 December 2026): the item is shown as "Krusgraph", as in the films; its type stays Model.

Only display strings changed. The workload name (Krusgraph.Modeler, Org.Krusgraph in development), the item type
`<workload>.Model` (Product.json's itemType "Model", ModelItem.json's name) and the editor path stay as they were, so the
items already created keep opening. These tests need only pytest."""
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "workload/Workload/Manifest"


def _json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8-sig"))


def test_the_display_name_is_krusgraph_and_the_type_is_unchanged(tmp_path):
    words = _json(MANIFEST / "assets/locales/en-US/translations.json")
    assert words["ModelItem_DisplayName"] == "Krusgraph"
    assert words["ModelItem_DisplayName_Plural"] == "Krusgraph items"
    assert not any("Krusgraph Model" in v for v in words.values())
    item = _json(MANIFEST / "items/ModelItem/ModelItem.json")
    assert item["name"] == "Model" and item["displayName"] == "ModelItem_DisplayName"
    assert item["displayNamePlural"] == "ModelItem_DisplayName_Plural" and item["editor"]["path"] == "/ModelItem-editor"
    product = _json(MANIFEST / "Product.json")
    assert product["createExperience"]["cards"][0]["itemType"] == "Model"
    assert product["createExperience"]["cards"][0]["title"] == "ModelItem_DisplayName"
    assert product["homePage"]["recommendedItemTypes"] == ["Model"]
    assert '<Item TypeName="{{WORKLOAD_NAME}}.Model"' in (MANIFEST / "items/ModelItem/ModelItem.xml").read_text(encoding="utf-8")

    # the package as uploaded: the type id is Krusgraph.Modeler.Model, the name shown is Krusgraph
    run = subprocess.run(["bash", str(ROOT / "workload/scripts/build-package"), "--frontend-app-id",
                          "99999999-8888-7777-6666-555555555555", "--version", "1.0.9", "--out", str(tmp_path)],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    with zipfile.ZipFile(tmp_path / "Krusgraph.Modeler.1.0.9.nupkg") as z:
        assert '<Item TypeName="Krusgraph.Modeler.Model"' in z.read("BE/ModelItem.xml").decode()
        assert 'WorkloadName="Krusgraph.Modeler"' in z.read("BE/WorkloadManifest.xml").decode()
        shown = json.loads(z.read("FE/assets/locales/en-US/translations.json").decode("utf-8-sig"))
        assert shown["ModelItem_DisplayName"] == "Krusgraph"


def test_the_docs_page_keeps_its_address():
    """The page's heading says "the Krusgraph item"; its address is the one Product.json links to."""
    from fabric_backend import pages
    link = next(m["link"] for m in _json(MANIFEST / "Product.json")["homePage"]["learningMaterials"] if "krusgraph-for-fabric/what" in m["link"])
    path = link.removeprefix("https://krusgraph.com")
    page = next(p for p in pages.docs_pages() if p["path"] == path)
    assert page["title"] == "What the Krusgraph item does"
    assert pages.docs_anchors()["what-the-krusgraph-model-item-does"] == path
