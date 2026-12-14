A fake SAP pack plugin for the seam tests (round SAPX1, `tests/test_sapx1_plugin_seam.py`). Everything in it is
invented: the tables `ALPHA_HEAD` and `ALPHA_ITEM`, their columns and their one link are no SAP knowledge, and the
source is `example.invalid`. It keeps the seam's contract (`fabric_backend/plugins.py`, API 1) so the tests can check
that an installed plugin's pack and parts are used, without the real SAP pack.
