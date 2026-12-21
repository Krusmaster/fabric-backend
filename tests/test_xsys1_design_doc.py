"""Round XSYS1 (21 December 2026): the design text on Salesforce, Infor M3 and the links across systems. Docs only.

What this keeps: both pages exist and are linked from docs/PACKS.md and the changelog; every file, doc and test they
point at as existing is there; every M3 table the M3 page names is covered by its "unverified in this round" marking;
and neither page makes a claim the repository does not allow about a system no run has been recorded on."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
MAIN = (DOCS / "XSYS1-DESIGN.md").read_text(encoding="utf-8")
M3 = (DOCS / "M3-PACK-DESIGN.md").read_text(encoding="utf-8")

M3_TABLES = ("OCUSMA", "OCUSAD", "CIDMAS", "CIDVEN", "MITMAS", "MITFAC", "MITBAL", "MITLOC", "MITTRA", "MITWHL", "MITPOP",
             "OOHEAD", "OOLINE", "ODHEAD", "ODLINE", "MHDISH", "MHDISL", "OINVOH", "OINVOL", "OSBSTD", "MPHEAD", "MPLINE",
             "MPLIND", "FGRECL", "FSLEDG", "FPLEDG", "FGLEDG", "FCHACC", "CCURRA", "CMNCMP", "CMNDIV", "CFACIL", "CSYTAB")


def test_the_pages_are_linked_and_the_changelog_has_the_round():
    packs = (DOCS / "PACKS.md").read_text(encoding="utf-8")
    assert "(XSYS1-DESIGN.md)" in packs and "(M3-PACK-DESIGN.md)" in packs
    assert "(M3-PACK-DESIGN.md)" in MAIN and "(XSYS1-DESIGN.md)" in M3
    newest = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("\n## ")[1]
    assert "- Round XSYS1: **" in newest and "unverified in this round" in newest


def test_every_relative_link_and_existing_file_named_is_there():
    for text in (MAIN, M3):
        for target in re.findall(r"\]\(([^)#]+\.md)(?:#[^)]*)?\)", text):
            if not target.startswith("http"):
                assert (DOCS / target).is_file(), target
    for name in ("cross_match.py", "cross_links.py", "combine.py", "shared_gold.py", "shared_ontology.py", "record_match.py",
                 "multi_schema.py", "shortcut_plan.py", "multi_system_demo.py", "data_product_match.py", "dataverse_meta.py",
                 "csn.py", "ddic.py", "combined_keys.py", "prefixed_names.py", "source_plan.py", "sap_pack.py", "gold.py",
                 "level_measures.py", "semantic_model.py", "silver.py", "packs/salesforce/salesforce.json",
                 "packs/pack.schema.json", "data_products/mapping.yaml"):
        assert (ROOT / "fabric_backend" / name).is_file(), name
        assert name.split("/")[-1] in MAIN + M3, name
    for name in re.findall(r"`(tests/[\w/]+\.py)`", MAIN + M3):
        if name not in ("tests/test_m3_pack.py",):                      # proposed by the design, not written
            assert (ROOT / name).exists(), name


def test_the_m3_names_are_marked_as_unverified_and_nothing_claims_a_pack_exists():
    assert "from general knowledge, unverified in this round" in M3 and "Design only" in M3
    checked = M3.split("## Sources and what was checked")[1]
    unverified = checked.split("**From general knowledge, unverified in this round**")[1]
    for table in M3_TABLES:
        assert f"`{table}`" in M3, table
        assert f"`{table}`" in unverified, table
    assert not (ROOT / "fabric_backend" / "packs" / "m3").exists()         # the page is a design; a pack needs read sources
    assert "0 keys and 0 relationships" in M3
    assert "From general knowledge, unverified in this round" in MAIN and "Read on Microsoft Learn, 21 December 2026" in MAIN


def test_the_measured_sentence_still_holds():
    """The M3 page says the general rules find nothing on the demo's three M3 tables. If a later round changes that
    (a pack, a new rule), this fails and the page is corrected."""
    from fabric_backend import infer, multi_system_demo
    schema, _ = multi_system_demo.sqlite(data={k: v for k, v in multi_system_demo.tables().items() if k == "m3"})
    plan = infer.plan(schema)
    assert plan.keys == {} and plan.relationships == [] and sorted(plan.keyless) == ["m3.OCUSMA", "m3.OOHEAD", "m3.OOLINE"]


def test_the_wording():
    banned = re.compile(r"\b(integrated with|works with|supports?|supported|partners?|partnership|certified|official(ly)?|"
                        r"seamless(ly)?|one-click|the only|proven|GA|effortless|best-in-class|enterprise-grade)\b")
    for name, text in (("XSYS1-DESIGN.md", MAIN), ("M3-PACK-DESIGN.md", M3)):
        hits = [m.group(0) for m in banned.finditer(text)]
        assert hits == [], (name, hits)
        assert "independent and not affiliated" in text
    line = next(l for l in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines() if l.startswith("- Round XSYS1:"))
    assert banned.search(line) is None
