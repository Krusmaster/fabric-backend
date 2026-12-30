"""MCP Apps, round ERCLEAN1: the colours of every card. No purple: panels, borders and quiet text are greys without a
tint; green, red and amber keep their meaning and their values. A host's own style variables still win where it sends
them. tests/test_erclean1_clean_map.py holds the hues and the contrast.
"""
PALETTE = """  --kg-bg: var(--color-background-primary, light-dark(#ffffff, #1b1b1f));
  --kg-card: var(--color-background-secondary, light-dark(#f7f7f6, #252527));
  --kg-ink: var(--color-text-primary, light-dark(#1b1b1f, #f3f3f2));
  --kg-muted: var(--color-text-secondary, light-dark(#57575c, #b8b8ba));
  --kg-line: var(--color-border-primary, light-dark(#dededc, #3d3d40));
  --kg-ok: var(--color-text-success, light-dark(#1d6b3a, #8fd6a6));
  --kg-warn: var(--color-text-warning, light-dark(#8a4b00, #f2c27a));
"""
