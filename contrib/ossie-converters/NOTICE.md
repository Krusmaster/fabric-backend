Round OS2, 1 December 2026.

# Licence notice for `contrib/ossie-converters/`

The code in this folder is submitted as a pull request, approved in review and waiting to be merged, to the Apache Software Foundation (ASF), for the
Apache Ossie (incubating) project's repository [apache/ossie-converters](https://github.com/apache/ossie-converters). Its copyright
holder, Kruse Consulting AB, licenses it under the **Apache License 2.0**. The rest of this repository stays under the
MIT licence in [`LICENSE`](../../LICENSE).

- **Which files.** Everything under `contrib/ossie-converters/`. This includes the converter in `fabric-semantic-view/`,
  the CI workflow in `.github/workflows/` and `upstream-wiring.patch`. This notice, `README.md` and `SUBMIT.md` are the
  repository's own notes and are not part of the contribution.
- **The licence text.** It is at <https://www.apache.org/licenses/LICENSE-2.0>. The same text is also in this
  repository as `tests/fixtures/ossie/LICENSE-apache-ossie.txt`.
- **The source headers.** Each file carries the ASF source header that apache/ossie-converters requires ("Licensed to
  the Apache Software Foundation (ASF) under one or more contributor license agreements..."). The header points to the
  ASF project's `NOTICE` file. Until the contribution is accepted, this notice applies.
- **Where it comes from.** The converter is new code written for this contribution. It was not copied from
  `fabric_backend/`, and it does not import it. It does not depend on Krusgraph's engine, server or plan. Some text
  follows apache/ossie-converters at commit `00bee03ea0b686c74f7b227c7575dfe6a0e8814b` (Apache License 2.0; its
  `LICENSE` and `NOTICE` files were read at that commit):
  - the ASF header;
  - the CI workflow, adapted from `converter-wisdom-semantic-view-ci.yml`;
  - the `.gitignore` lines;
  - the layout of `pyproject.toml` and of the packaging test.

  `upstream-wiring.patch` changes files of that repository and contains lines from them. Since 27 December 2026
  it is made against commit `fd5dee5c480b10713124f924e9a26d921892f21c`, and the CI workflow follows that commit's
  workflows. All of this goes back to the
  ASF under the same licence.
- **Not part of Krusgraph.** Krusgraph's package (`fabric_backend*`), the container image and `pytest`'s test paths do
  not include this folder. Krusgraph's code does not import it.
- **No endorsement.** This is not an ASF release and has not been accepted by the Apache Ossie project. Microsoft did
  not write it and does not endorse it. Microsoft Fabric is a trademark of Microsoft.
