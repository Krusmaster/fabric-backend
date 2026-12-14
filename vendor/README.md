# vendor/

Empty in the repository. Since round SAPX1 (14 December 2026) the SAP pack is part of the hosted Krusgraph service and
is not in this open-source repository (`fabric_backend/private_ext.py`). The hosted service's deploy builds the SAP pack's
wheel (`krusgraph_sap_pack-*.whl`) from its private repository and puts it here before the image is built; the
`Dockerfile` installs it and, with `KRUSGRAPH_SAP_PACK=required` (the default), stops when it is missing.

An open-source build needs nothing here: `docker build --build-arg KRUSGRAPH_SAP_PACK=optional .` builds the server
without the SAP pack, and the generic rules alone apply. Wheels are never committed (`.gitignore`).
