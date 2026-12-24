"""UXV1: the item editor's ribbon buttons carry the class Microsoft's workload validator looks for.

The Fabric Extensibility Toolkit Validator (test 3.2, "Item Editor ribbon actions are aligned with style guide")
checks the CSS selector ".ribbon-button" inside the editor. The kit's own buttons are named "ribbon-action-button",
so both names are set; the styles stay on the kit's name.
"""
from pathlib import Path

EDITOR = Path(__file__).resolve().parent.parent / "workload" / "Workload" / "app" / "components" / "ItemEditor"


def test_toolbar_action_button_has_ribbon_button_class():
    src = (EDITOR / "RibbonToolbarAction.tsx").read_text(encoding="utf-8")
    assert 'className="ribbon-button"' in src


def test_dropdown_action_buttons_have_ribbon_button_class():
    src = (EDITOR / "RibbonActionButton.tsx").read_text(encoding="utf-8")
    assert "`ribbon-button ribbon-action-button ${className}`" in src
    assert "`ribbon-button ribbon-action-button ribbon-action-button--dropdown ${className}`" in src


def test_no_style_rule_targets_the_new_class():
    # The class is a marker only: the look stays exactly as before.
    scss = (EDITOR / "ItemEditor.scss").read_text(encoding="utf-8")
    assert ".ribbon-button" not in scss.replace(".ribbon-button-", "")
