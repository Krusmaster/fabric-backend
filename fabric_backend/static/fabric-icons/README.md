# Microsoft Fabric item icons (not under this repository's MIT licence)

Round ARCH1 (2), 21 December 2026; round ICON1, 25 December 2026. The nine SVG files in this folder are Microsoft's
Fabric item icons. They are used in documentation only, each beside the name of the Fabric item it stands for:

- the architecture diagram "What the app reads and builds" on the docs page
  `/docs/hosting-and-permissions/architecture` (all nine, as `<img>`);
- the sketch "How Krusgraph runs" on the same page (`static/hosted-architecture.svg` and its portrait version) and the
  sketch "What MCP is" on `/docs/answers/what-is-an-mcp-server-for-microsoft-fabric` (`static/mcp-call.svg` and its
  portrait version): Lakehouse, Warehouse and SQL database. A picture file cannot load another file, so these four
  hold a copy of each icon's markup, unchanged and only moved and scaled evenly; `tests/test_icon1.py` compares every
  copy with the file here.

They are not used on the front page, in a page header, in a share image, in films, in social posts or in marketing
material.

**These files are not Krusgraph's and are not covered by the `LICENSE` file at the root of this repository.** Microsoft
owns them, and Microsoft's terms below decide what may be done with them.

## Source

- npm package `@fabric-msft/svg-icons`, version `13.0.0` (published 21 November 2026), folder `svg/`.
- Tarball: `https://registry.npmjs.org/@fabric-msft/svg-icons/-/svg-icons-13.0.0.tgz`, integrity
  `sha512-cZAZS9VoCZ6ribvOkVtBrQz8htYRuIO5kVxvwaxujKZxVROzmwDwW06FFP77Oh2YUdrkF8Hhn4GuzbaimK1qwA==`.
- The package's `package.json` says `"license": "MIT"`. The tarball holds no licence file, and its source repository is
  not public, so that word could not be checked against a licence text. This folder therefore relies on Microsoft's
  published terms for the icons, which are narrower, and not on the MIT word.
- Each file is copied byte for byte. `manifest.json` names every file with its SHA-256 in that version and the item name
  shown beside it; `tests/test_arch1_diagram.py` compares the files with it.

| File | Shown beside the name |
| --- | --- |
| `lakehouse_48_item.svg` | Lakehouse |
| `data_warehouse_48_item.svg` | Warehouse |
| `sql_database_48_item.svg` | SQL database |
| `notebook_48_item.svg` | Notebook |
| `pipeline_48_item.svg` | Pipeline |
| `semantic_model_48_item.svg` | Semantic model |
| `report_48_item.svg` | Report |
| `data_agent_48_item.svg` | Data agent |
| `ontology_48_item.svg` | Ontology |

The package has no item icon for the API for GraphQL, so the diagram names that item in words, without an icon.

## Microsoft's terms

From Microsoft Learn, *Microsoft Fabric product, experience, and item icons*
(https://learn.microsoft.com/en-us/fabric/fundamentals/icons), read on 21 December 2026 and again on 25 December
2026 (the page says it was updated on 16 December 2026; the terms read the same):

> Microsoft permits the use of these icons in architectural diagrams, training materials, or documentation. You can
> copy, distribute, and display the icons only for the permitted use unless granted explicit permission by Microsoft.
> Microsoft reserves all other rights.

The same page recommends a label with the product, experience or item name close to each icon, and asks that the
icons are used as they appear in the product, are not cropped, flipped or rotated, keep their shape, and are not used
to represent your own product or service.

## Rules for this folder

- Never edit a file here. To take a newer version, copy the files again from the package and write the new hashes and
  version in `manifest.json` and above.
- Show an icon only at an even scale, with its item name beside it, in an architecture diagram or documentation.
- A sketch that holds a copy of an icon's markup is covered by the same terms for that part, not by the `LICENSE`
  file; when a file here changes, the copies change with it (`tests/test_icon1.py` fails until they do).
- Never use one of these icons for Krusgraph: Krusgraph is drawn with its own mark.
- Krusgraph is independent and is not a Microsoft product. Microsoft, Microsoft Fabric and Power BI are trademarks of
  the Microsoft group of companies.
