# The switches: what each does, needs and touches

*Round SWALL2, 27 December 2026.* Every `KRUSGRAPH_` switch whose default is `0` in [OPERATIONS.md](OPERATIONS.md), so off
until the operator turns it on. This page says what each needs, how it behaves beside the others, which tests turn it on,
and what has not been run in Fabric. OPERATIONS.md has the exact values, and each feature's own page has the detail. `KRUSGRAPH_PLAIN_STATES` left this page on
28 December 2026: it is on by default, and `0` turns it off (OPERATIONS.md, section 3).

**How to read it.** "Tests" names the files in `tests/` (`test_<name>.py`) that turn the switch on. Those tests run on
invented data against test doubles, SQLite and Chromium. They say nothing about a Fabric tenant: the last column says what is
left to try there. "Not run in Fabric" is a gap, and turning the switch on in a test installation first is how to close it.

## Before turning on more than one

- **One at a time, in a test installation, with a line in [LIVE-TEST.md](LIVE-TEST.md) before the next.**
- **Many switches are read once, when the server starts.** Changing one needs a new revision or a restart. Those of `/app`
  are read on every request.
- **Two stop the server at start, and say why**: `KRUSGRAPH_MARKETPLACE` without its own settings, and `KRUSGRAPH_SELF_HOSTED`
  without Entra sign-in or together with Krusgraph's own services.
- **`KRUSGRAPH_TRIAL` needs a table.** Without `KRUSGRAPH_ENTITLEMENTS_TABLE` the server starts. Reading, checks and dry
  runs work, and every create is refused with a sentence, because no trial or subscription can be read.
- **`KRUSGRAPH_AUDIT` changes what `/app` opens on.** The page opens on the audit, and the chat is behind "Step by step".
- **With `KRUSGRAPH_CONFIRM_WRITES` and `KRUSGRAPH_MCP_APPS` both on**, the calls that draw a Create button failed until SWALL2.
  Now the button on the card sends the dry run's token, because the second click on it is the person's yes.
- **Eight switches add tools.** With `KRUSGRAPH_ADVANCED_TOOLS` on they do not all fit in the listing, see below.

## The first switches

The quick test `tests/test_swall2_switches.py` turns these on together in one server and calls it as a client does:
`KRUSGRAPH_STUDIO_VIEW`, `KRUSGRAPH_STUDIO_SPLIT`, `KRUSGRAPH_TOOL_IS_ERROR`, `KRUSGRAPH_PROGRESS`,
`KRUSGRAPH_CONFIRM_WRITES` and `KRUSGRAPH_MCP_APPS`. It checks that the listing fits, that a failed call is marked, that a create
without the dry run's token sends nothing, that the card's Create sends the token, and that `/app` has the map beside the
chat. They add no tool, and none of them writes to Fabric by itself. Not run in Fabric.


## Tools and how they answer

| Switch | What it does | What it needs | Beside other switches | Tests | Not run in Fabric |
| --- | --- | --- | --- | --- | --- |
| `KRUSGRAPH_READ_ONLY` | No tool that creates or changes anything is registered | Nothing | Takes out `apply_change` and `sweep_apply` too, so `KRUSGRAPH_SWEEP_APPLY` does nothing and `KRUSGRAPH_CHANGES` leaves only `propose_change` | `n123_switches` | All of it |
| `KRUSGRAPH_NO_ROW_VALUES` | `sample_rows` is not registered and row values are taken out of the other answers | Nothing | Shortens what every other switch's answers show | `n123_switches` | All of it |
| `KRUSGRAPH_ADVANCED_TOOLS` | `tools/list` holds every registered tool, not only the guided path's | Nothing | The listing is over its ceiling with most tool switches, see below | `sm4_fewer_doors` | A client's own handling of the longer list |
| `KRUSGRAPH_SHORT_SCHEMAS` | `tools/list` without the argument titles that only repeat the argument's name (SWALL3) | Nothing | Makes the listing 6 700 to 7 700 characters shorter with `KRUSGRAPH_ADVANCED_TOOLS`; see below | `swall3_short_schemas` | How a live client's own form names the arguments |
| `KRUSGRAPH_MCP_APPS` | Cards beside the answers for clients that draw MCP Apps | A client that draws them | The text of a tool with a card is a summary; the full answer is the structured content. Makes the listing about 4 600 characters shorter (no output schemas) | `n119_mcp_apps`, `n137_card_reads_result` | The start card's steps 1 to 5 were run on 26 November 2026; the other switches' cards were not |
| `KRUSGRAPH_CONFIRM_WRITES` | A write asks the person first, or needs the dry run's `confirm_token` | `KRUSGRAPH_CONFIRM_KEY` when there is more than one replica | Every creating tool's dry run gains three fields. `KRUSGRAPH_PROGRESS` reports the steps after the yes | `confirm1_confirm_writes`, `follow1_confirm_progress` | The elicitation in a live client, and a confirmed write in Fabric |
| `KRUSGRAPH_TOOL_IS_ERROR` | A failed call is marked `isError` | Nothing | None found | `mcperr1_is_error_progress` | How a live client shows it |
| `KRUSGRAPH_PROGRESS` | Progress notifications for a call that asks for them | A client that sends a `progressToken` | None found | `mcperr1_is_error_progress` | How a live client shows it |
| `KRUSGRAPH_READ_NO_SYNC` | `/mcp/read` leaves out the endpoint sync | Nothing | Only `/mcp/read`; `/mcp` is as before | `sec4b_hardening` | All of it |
| `KRUSGRAPH_NAME_CHECK` | `create_data_agent` lists names that read like text | Nothing | None found | `sec4b_hardening` | All of it |
| `KRUSGRAPH_PAGE_HOST` | A paged list follows its next page only on the same host | Nothing | None found | `sec4c_hardening` | A workspace with more items than one page |
| `KRUSGRAPH_ALERT_GUARD` | The drift monitor's e-mail is escaped, and recipients outside the organisation are refused | Nothing | Refuses a create that was accepted before | `sec4c_hardening` | The e-mail as Fabric sends it |
| `KRUSGRAPH_CHANGES` | Registers `propose_change` and `apply_change` | Nothing; the diff card needs `KRUSGRAPH_MCP_APPS` | `apply_change` writes to Fabric after a dry run and a confirm value. +1 767 characters | `lfd5_propose`, `lfd6_apply` | No change has been applied in Fabric |
| `KRUSGRAPH_REPO_HINTS` | Registers `analyze_repo`; `repo_hints` on `plan_backend` and `validate_plan` | Dbt or TMDL files from the caller | +2 226 characters | `scan2_repo_hints` | A team's own repository |
| `KRUSGRAPH_TOPICS` | `topics` on `semantic_model_draft`: drafts of topics and AI instructions for a semantic model (TOPICS1). Lists that tool in the guided path's listing, and adds `krusgraph topics` to the command line | `validate=true` for counted drafts | +187 characters with `KRUSGRAPH_ADVANCED_TOOLS`, +2 921 without it | `topics1_topic_drafts` | Saving a draft with Microsoft's context-authoring skill |
| `KRUSGRAPH_AI_REACH` | Who can ask AI about a semantic model, in the draft, the dry run, the create and `verify_build` (COPREAD1) | Nothing; `verify_build` reads the setting only for people with write permission on the model | One more Power BI read per semantic model in `verify_build` | `copread1_ai_reach` | All of it |
| `KRUSGRAPH_STUCK_COACH` | When a signed-in person comes back to the same place, up to three ways on in the Coach block and as buttons, each with a prompt; the MCP prompt "I am stuck" (COACH1) | `KRUSGRAPH_MCP_APPS`, and Microsoft Entra sign-in: without a signed-in person nothing is counted | Adds nothing to the listing: no tool and no description changes. With `KRUSGRAPH_READ_ONLY`, or at `/mcp/read`, no creating step is offered | `coach1_stuck` | The offers, and two replicas |
| `KRUSGRAPH_JOIN_TREE` | `join_path` takes several tables | Nothing | +235 characters | `graph2a_join_tree` | All of it |
| `KRUSGRAPH_PATH_AGREEMENT` | `validate_plan` counts whether two paths lead to the same row | Nothing | Adds counting statements to the check. Only `1` or `true` turns it on | `path_agreement` | All of it |
| `KRUSGRAPH_CRITICAL_TABLES` | `analyze_schema` and `lineage` name the bearing tables | Nothing | None found | `graph2d_critical` | All of it |
| `KRUSGRAPH_TIME_LINKS` | `suggest_relationships` counts links through a machine and a time; with a confirmed entry `create_views` drafts one view per link and `analysis_plan` adds waiting, work and four deeper analyses | Tables with a time column and a machine column on both sides | None found | `iot1_factory` | All of it |
| `KRUSGRAPH_LATE_PAYERS` | `analysis_plan` adds a `late_payers` part (which tables it found, what is missing) and `analysis_notebook_draft` with `A2` writes the notebook "who pays late, and who do we call first" | SAP's customer ledger (`BSID` and `BSAD`), or an invoice table and a payments table | None found | `dso1_late_payers` | All of it |
| `KRUSGRAPH_SUPPLIER_LEAD_TIMES` | `analysis_plan` adds a `supplier_lead_times` part (which tables it found, what is missing) and `analysis_notebook_draft` with `LEAD_TIMES` writes the notebook "do our suppliers deliver when they say" | SAP's purchasing tables (`EKKO`, `EKPO`, `EKBE`; `EKET` for the promised date) | None found | `value2_lead_times` | All of it |
| `KRUSGRAPH_STILL_STOCK` | `analysis_plan` adds a `still_stock` part and `analysis_notebook_draft` with `STILL_STOCK` writes the notebook "what lies still in the warehouse" | `KRUSGRAPH_SAP_MODULES`, and SAP's inventory tables (`MATDOC`, or `MSEG` with `MKPF`; `MARD`; `MBEW` for the value) | None found | `value2_still_stock` | All of it |
| `KRUSGRAPH_INVOICE_PAIRS` | `analysis_plan` adds an `invoice_pairs` part and `analysis_notebook_draft` with `INVOICE_PAIRS` writes the notebook "did we pay an invoice twice": pairs to look at, never a verdict | SAP's supplier line items (`BSIK` and `BSAK`), or `RBKP` | None found | `value2_invoice_pairs` | All of it |
| `KRUSGRAPH_FK1` | `create_data_agent` drafts `NOT ENFORCED` keys as T-SQL | `validate=true` | None found | `fk1_key_constraints` | The drafted statements |
| `KRUSGRAPH_IGNITE` | The semantic model as a source of the data agent; surge protection in capacity answers | A semantic model for the agent | None found | `igf1_ignite` | All of it |
| `KRUSGRAPH_SEE2` | Four more reasons why a table is missing from an endpoint | Nothing | None found | `see2_endpoint_cases` | All of it |
| `KRUSGRAPH_ONTOLOGY_HONEST_CHECK` | What `verify_build` may say about an ontology's graph | Nothing | With `KRUSGRAPH_PLAIN_STATES`, on by default, both apply | `onto2_honest_check` | All of it |

## Keys, types and the semantic model

| Switch | What it does | What it needs | Beside other switches | Tests | Not run in Fabric |
| --- | --- | --- | --- | --- | --- |
| `KRUSGRAPH_GUID2` | A GUID column named after its table can be the key | Nothing | Changes keys in the plan of a source that has such columns; a product already built from the old plan shows drift | `guid2_keys` | All of it |
| `KRUSGRAPH_GUID1` | Silver and views keep a uniqueidentifier as text | Nothing | Changes the drafted silver notebook and views | `guid1_guid_columns`, `spark_notebooks` | Run on a local PySpark only |
| `KRUSGRAPH_LINK_CHECK` | A link read from names alone is counted before it is used, and two more kinds of names are read | Rows to count: at most 40 statements more per plan | Changes links in the plan; a product already built from the old plan shows drift | `e2e2_second_company` | All of it |
| `KRUSGRAPH_BIN2` | Gold adds a text column for a picture in a binary column | Nothing | Mark only your own columns with `KRUSGRAPH_BIN2_OWN` | `bin2_image_columns`, `spark_notebooks` | Run on a local PySpark only |
| `KRUSGRAPH_BIN2_OWN` | Only the picture columns gold added are marked as images | `KRUSGRAPH_BIN2` | Does nothing alone | `sec4c_hardening` | All of it |
| `KRUSGRAPH_DLK1` | Says whether a model runs in Direct Lake | Nothing | None found | `dlk1_direct_lake` | All of it |
| `KRUSGRAPH_BIND1` | Says whether a model and a report point at their own workspace | Nothing | None found | `bind1_model_binding` | All of it |
| `KRUSGRAPH_ROW_CHECKS` | `validate_plan` counts rows marked deleted and records with several current rows, for SAP also documents that do not balance (`BSEG`, and `ACDOCA` per ledger), and a drafted sum names several currencies | Nothing | None found; one statement more per table that has such a column | `e2e2_second_company`, `goldsum1_gold_totals`, `draftsum1_totals` | All of it |
| `KRUSGRAPH_TRUE_TOTALS` | Gold views, silver notebook and model sums keep a row whose link finds nothing, leave out deleted rows and sign SAP billing and order amounts. The Databricks, Snowflake, dbt, T-SQL view, semantic view, shared customer, drafted query, analysis notebook and agent drafts follow the same rules | Nothing | Create the silver notebook, the gold views, the pipeline and the other drafts again after changing it. `KRUSGRAPH_REPORT_AMOUNTS` then draws these sums | `goldsum1_gold_totals`, `draftsum1_totals`, `left1_answer_totals`, `spark_notebooks` | All of it |
| `KRUSGRAPH_REPORT_AMOUNTS` | A page "Amounts" on the report draft | Nothing | None found | `repamt1_report_amounts`, `dl1_document_links` | The two-page report in Power BI |

## Sources and the match across systems

| Switch | What it does | What it needs | Beside other switches | Tests | Not run in Fabric |
| --- | --- | --- | --- | --- | --- |
| `KRUSGRAPH_INGEST_PLAN` | Registers `ingest_plan_draft` | Nothing; the card switches below add systems to it | Served at `/mcp/read` since SWALL3. +1 598 characters | `src2_ingest_plan` | It reads and creates nothing |
| `KRUSGRAPH_CARD_MASTERS` | The match reads the customer masters the source cards name | Two or more schemas | None found | `card2_source_cards`, `mlc_cross_match` | All of it |
| `KRUSGRAPH_SAP_LINKS` | Three more links in the SAP pack, and the storage location in the key of `MARD` | Nothing | Changes keys and links in an SAP plan; a product already built from the old plan shows drift | `goldsum1_gold_totals` | All of it |
| `KRUSGRAPH_SAP_MODULES` | More modules of the SAP pack: inventory, the warehouse in SAP EWM, production, plant maintenance, the classic warehouse, shipments and handling units, quality and batches, cost postings and credit, projects, purchase requisitions and foreign trade data; row checks RC7 to RC41 | Nothing for the keys and links; `KRUSGRAPH_ROW_CHECKS` for the row checks | Changes keys and links in a plan over these tables; a product already built from the old plan shows drift. Beside `KRUSGRAPH_SAP_LINKS`, `MARD` keeps the module's entry and no link is there twice | `sapmod1_modules` | All of it |
| `KRUSGRAPH_OWN_MASTERS` | The match takes in a database without a pack or card | Two or more schemas, and one customer, product or supplier table by name | None found | `e2e2_second_company` | All of it |
| `KRUSGRAPH_CONCEPT_MASTERS` | The match also counts products and suppliers | Two or more schemas | Adds suppliers from `KRUSGRAPH_FORTNOX_PAYMENTS` and `KRUSGRAPH_PEPPOL` | `xl1_concept_masters` | All of it |
| `KRUSGRAPH_PLAN_MATCHES` | `plan_backend` and `validate_plan` name the same record across systems | Several schemas in one call | Uses the masters of the two switches above | `e2e1_one_company` | All of it |
| `KRUSGRAPH_ID_CHECKS` | Check digits of organisation numbers, VAT ids, LEI, IBAN and GLN | Nothing | A number whose check fails no longer pairs. The multi-system demo's VAT ids are invented and fail, so the demo pairs fewer | `idchk1_id_checks` | All of it |
| `KRUSGRAPH_REGISTERS` | A loaded register file confirms an organisation number or an LEI | The register file, loaded by the customer | An LEI is read only with `KRUSGRAPH_ID_CHECKS` | `reg1_registers` | All of it |
| `KRUSGRAPH_SOURCE_CARDS2` | Seven more source cards | `KRUSGRAPH_INGEST_PLAN` for the tool | Their masters are read with `KRUSGRAPH_CARD_MASTERS` and `KRUSGRAPH_CONCEPT_MASTERS` | `card2_source_cards` | All of it |
| `KRUSGRAPH_SOURCE_CARDS3` | Source cards for Odoo, Stripe, Adyen, WooCommerce and Dolibarr, packs for four of them, and sums that know their signs, statuses and smallest units | `KRUSGRAPH_INGEST_PLAN` for the tool; the packs, the sums and the document links need nothing | Their masters are read with `KRUSGRAPH_CARD_MASTERS` and `KRUSGRAPH_CONCEPT_MASTERS`. A pack is read beside another pack in the same schema | `sys5_source_cards`, `sys5_totals`, `swall3_gated_manifests` | All of it |
| `KRUSGRAPH_CAS_GENESISWORLD` | The CAS genesisWorld source card | `KRUSGRAPH_INGEST_PLAN` for the tool | None found | `sysdoc1_systems` | All of it |
| `KRUSGRAPH_FORTNOX_PAYMENTS` | Fortnox suppliers, supplier invoices and payments, with their pack | `KRUSGRAPH_INGEST_PLAN` for the tool | Its pack took the place of SAP's pack in a schema that held both; corrected by SWALL2 | `fnx2_fortnox_payments` | All of it |
| `KRUSGRAPH_SIE4` | SIE type 4 files: card, pack and notebook draft | `KRUSGRAPH_INGEST_PLAN` for the tool | Its pack is read beside another pack in the same schema | `sie1_sie4` | The drafted notebook in Fabric |
| `KRUSGRAPH_BANK_FILES` | Bank files (camt.053, camt.054, pain.001, BgMax): cards, pack and notebook draft | `KRUSGRAPH_INGEST_PLAN` for the tool | Its pack is read beside another pack in the same schema | `bank1_bank_files` | The drafted notebook in Fabric |
| `KRUSGRAPH_PEPPOL` | Peppol BIS Billing 3.0 files: card, pack and notebook draft | `KRUSGRAPH_INGEST_PLAN` for the tool | Its pack is read beside another pack in the same schema | `peppol1_peppol` | The drafted notebook in Fabric |
| `KRUSGRAPH_SERVICE_DESKS` | Zendesk and ServiceNow cards, and the Zendesk pack | `KRUSGRAPH_INGEST_PLAN` for the tool | Tickets come into Customer 360 with `KRUSGRAPH_CROSS_PRODUCTS` | `svc1_service_desks` | All of it |
| `KRUSGRAPH_PAYMENT_REFS` | Bank payments matched to invoices by reference | `KRUSGRAPH_BANK_FILES`, and invoices from `KRUSGRAPH_FORTNOX_PAYMENTS` or `KRUSGRAPH_PEPPOL` | Its drafted view is named by its digest when the plan is long | `payref1_payment_refs` | All of it |
| `KRUSGRAPH_CODE_LISTS` | Currency, country, unit and date columns checked against public lists | Nothing | Adds counting statements to the check | `xl4_code_lists` | All of it |
| `KRUSGRAPH_LOST_ZEROS` | Links where leading zeros were lost on the way in, counted (rule Z1, COPREAD1) | Nothing | Adds counting statements to the check | `copread1_lost_zeros` | All of it |
| `KRUSGRAPH_CROSS_PRODUCTS` | Customer 360 and Quote to cash over several systems | An accepted customer link | Reads more systems with `KRUSGRAPH_SERVICE_DESKS` | `xdp1_cross_products` | All of it |
| `KRUSGRAPH_PRODUCT_SUGGESTIONS` | `data_products` also suggests what to build: what can be built, what is missing, the questions, the counts and the next call; `domain_draft` adds a contract per product | Nothing; counts come from `validate_plan` | Reads the tables of the packs behind `KRUSGRAPH_SIE4`, `KRUSGRAPH_BANK_FILES`, `KRUSGRAPH_PEPPOL`, `KRUSGRAPH_SERVICE_DESKS`, `KRUSGRAPH_FORTNOX_PAYMENTS` and `KRUSGRAPH_SOURCE_CARDS3` when they are on; orders with cases need `KRUSGRAPH_CARD_MASTERS`; adds no tool | `dprod1_product_suggestions` | All of it |
| `KRUSGRAPH_MATCH_RECORDS` | Registers `match_records` | Nothing with `sample=true` | +1 774 characters | `gr1_record_match`, `mr1_match_records_live` | The checklist in [LIVE-TEST-MATCH-RECORDS.md](LIVE-TEST-MATCH-RECORDS.md) |
| `KRUSGRAPH_LINK_EVIDENCE` | `suggest_relationships` reads which columns the views of the source join, counts those joins and proposes the ones the plan lacks; it and `validate_plan` give each link one trail: for, against, not examined, what would settle it ([LINK-EVIDENCE.md](LINK-EVIDENCE.md)) | Views in the connected source, and a sign-in that may read their definitions; without views only the trail is added | No tool and no character in the listing. More counting statements per call: up to four for each observed link, 25 links at most | `evid1_link_evidence` | All of it: reading view definitions from a warehouse, a lakehouse's SQL endpoint and a SQL database |

## Migration from another platform

| Switch | What it does | What it needs | Beside other switches | Tests | Not run in Fabric |
| --- | --- | --- | --- | --- | --- |
| `KRUSGRAPH_MIGRATION_TOOLS` | Registers `migration_plan` and `migration_compare` | A metadata export from the caller | +3 952 characters, the most of any switch | `mighost1_migration_tools` | An export from a real account |
| `KRUSGRAPH_MIGRATION_KEYS` | Each declared key and link with its counted status | `KRUSGRAPH_MIGRATION_TOOLS` for the hosted server | None found | `migkeys1_declared_status` | All of it |
| `KRUSGRAPH_MIGRATION_SEMANTIC` | A semantic-layer file in the export is read, and drafted as a semantic model once counted | `KRUSGRAPH_MIGRATION_TOOLS` for the hosted server | With `KRUSGRAPH_DB_EXPORT`, also beside a SQL Server or PostgreSQL export | `migsem1_semantic_layer`, `ossmig1_chain` | All of it |
| `KRUSGRAPH_MIGRATION_METRICS` | A semantic layer's ratios, filters and products as measures; `metrics` on `create_semantic_model`, `by` on `migration_compare` | `KRUSGRAPH_MIGRATION_SEMANTIC`; `KRUSGRAPH_MIGRATION_TOOLS` for the comparison | `KRUSGRAPH_NO_ROW_VALUES` refuses `by` | `ossmig2_metric_rules`, `ossmig2_create_and_compare` | All of it |
| `KRUSGRAPH_DB_EXPORT` | SQL Server and PostgreSQL exports | `KRUSGRAPH_MIGRATION_TOOLS` for the hosted server | None found | `dbexp1_db_export`, `dbpath1_count`, `dbpath1_land` | The scripts on a customer's database |
| `KRUSGRAPH_SAP_MOVE` | From SAP ERP to SAP S/4HANA: `sap_pack_draft` maps old tables and columns to new ones, `validate_plan` compares counts and totals of the two schemas, `lineage` names the items that read a changed table; tables from SAP BW are recognised by name | Two schemas named as `schema="<old>+<new>"`; nothing for the SAP BW names | With `KRUSGRAPH_SAP_MODULES`, `MATDOC`, `MKPF` and `MSEG` also get the module's keys and links; the comparison does not need it | `sapmig1_move`, `sapmig1_bw`, `sapmig1_page` | All of it |

## Clean up and caretaking

| Switch | What it does | What it needs | Beside other switches | Tests | Not run in Fabric |
| --- | --- | --- | --- | --- | --- |
| `KRUSGRAPH_SWEEP` | Registers `cost_sweep` and shows the Clean up view in `/app` | Nothing | Served at `/mcp/read` since SWALL3, with each sign-in name replaced by a number; `sweep_apply` never is. In `/app` the view comes after the audit and below the split view (corrected by SWALL2). +1 005 characters | `sw4_cost_sweep`, `swv1_cleanup_view`, `swall2_app_together` | It runs billable statements on the workspace's endpoints |
| `KRUSGRAPH_SWEEP_APPLY` | Registers `sweep_apply`, which switches a schedule off after a dry run and a yes | Findings from `KRUSGRAPH_SWEEP` | Writes to Fabric. Not registered with `KRUSGRAPH_READ_ONLY` | `sw5_sweep_apply` | No schedule has been switched off in Fabric |
| `KRUSGRAPH_PIPELINE_EXECUTE` | Tells the server its Entra app may run pipelines | The permission `DataPipeline.Execute.All`, granted first | Without the permission, sign-in asks for something the app does not have | `n220_run_from_chat`, `ops1_keep_fresh` | Scheduling a pipeline |
| `KRUSGRAPH_TABLE_COMPARE` | Tells the server its Entra app may list tables and OneLake paths | The permissions `Lakehouse.Read.All` and `OneLake.Read.All`, granted first | As above | `perm1_permissions` | All of it |

## The page `/app`

| Switch | What it does | What it needs | Beside other switches | Tests | Not run in Fabric |
| --- | --- | --- | --- | --- | --- |
| `KRUSGRAPH_STUDIO_VIEW` | The read-only map beside the chat | Nothing | Create in `/app` offers two more items (the API for GraphQL and the ontology) | `vl4c_studio_view` | All of it |
| `KRUSGRAPH_STUDIO_SPLIT` | Chat and map side by side from 1 100 pixels | `KRUSGRAPH_STUDIO_VIEW` | With `KRUSGRAPH_AUDIT` or `KRUSGRAPH_SWEEP` the chat was cut to about 200 pixels; corrected by SWALL2 | `vl6_split_agent`, `swall2_app_together` | All of it |
| `KRUSGRAPH_OUTSIDE_FABRIC` | "My data is not in Fabric yet" in the start tool and `/app` | Nothing; the export way also needs `KRUSGRAPH_DB_EXPORT` and `KRUSGRAPH_MIGRATION_TOOLS` | Adds 37 characters to the listing | `dbstart1_outside`, `dbstart1_app` | All of it |
| `KRUSGRAPH_AGENT_PANE` | Ask a Fabric data agent from `/app` | A data agent in the workspace | None found | `vl6_split_agent`, `appol3_pane_browser` | The call to a data agent |
| `KRUSGRAPH_APP_CLEAN` | A slim bar in place of the site's menu on `/app`, and the conversation over the whole height | Nothing; made for `KRUSGRAPH_STUDIO_VIEW`, `KRUSGRAPH_STUDIO_SPLIT` and `KRUSGRAPH_AGENT_PANE` on | With `KRUSGRAPH_AUDIT`, `KRUSGRAPH_SWEEP` or `KRUSGRAPH_OUTSIDE_FABRIC` the page scrolls as an ordinary page | `clean1_app_shell` | All of it |
| `KRUSGRAPH_APP_HANDOFF` | A card with a prompt for the person's own assistant | Nothing | None found | `apllm2_handoff` | All of it |
| `KRUSGRAPH_APP_DOWNLOADS` | The data dictionary, the gold views' SQL and dbt's sources file as downloads after the dry run | A dry run in the same session | With `KRUSGRAPH_APP_CLEAN` the card stands above the next choices, which stay in view, also where the page scrolls (see `KRUSGRAPH_APP_CLEAN`) | `appdl1_app_downloads`, `left1_next_choice_browser` | All of it |
| `KRUSGRAPH_APP_OSSIE` | An Ossie file or a semantic view counted against the rows, and the plan as an Ossie file | A Check in the same session | While it is on, the session keeps its Check, as with `KRUSGRAPH_STUDIO_VIEW` | `ossie2_app` | All of it |
| `KRUSGRAPH_AUDIT` | The data audit in `/app` | Nothing | `/app` then opens on the audit; the chat and the map are behind "Step by step" | `aud1_audit`, `aud1_audit_browser` | All of it |
| `KRUSGRAPH_BUILD_ALL` | Build several items from one screen | A check in the same session | Creates items after a dry run and a confirm | `bld1_build_all` | No item has been created from this screen |
| `KRUSGRAPH_BUILD_PATH` | The question "How do you build today?" | Nothing | None found | `dbtc1_build_path` | All of it |
| `KRUSGRAPH_CHECK_POSTGRES` | A panel on `/check` for Supabase or PostgreSQL: two queries the person runs, a map, the counts and SQL to review | Nothing; `KRUSGRAPH_DB_EXPORT` is not needed | None found | `supa1_check_postgres` | Nothing in it reads Fabric |
| `KRUSGRAPH_CHECK_SNOWFLAKE` | The choice Snowflake under "Where is your data?" on `/check`: two queries the person runs, a map, the counts and SQL to review | Nothing | With `KRUSGRAPH_CHECK_POSTGRES` on, that panel becomes one of the choices | `chksrc1_check_sources` | Nothing in it reads Fabric |
| `KRUSGRAPH_CHECK_DATABRICKS` | The choice Databricks under "Where is your data?" on `/check`: two queries the person runs, a map, the counts and SQL to review | Nothing | With `KRUSGRAPH_CHECK_POSTGRES` on, that panel becomes one of the choices | `chksrc1_check_sources` | Nothing in it reads Fabric |
| `KRUSGRAPH_CHECK_MYSQL` | The choice MySQL or MariaDB under "Where is your data?" on `/check`: two queries the person runs, a map, the counts and SQL to review | Nothing | With `KRUSGRAPH_CHECK_POSTGRES` on, that panel becomes one of the choices | `chksrc1_check_sources` | Nothing in it reads Fabric |
| `KRUSGRAPH_COLUMN_LINEAGE` | The page `/trace`: SQL files and notebooks in, every column traced back to its source, an Excel file out; and a link to it on `/check` | Nothing | None found. With `KRUSGRAPH_CHECK_POSTGRES` or `KRUSGRAPH_CHECK_CHIPS` on, `/check` shows each of them | `collin1_column_trace` | Nothing in it reads Fabric |
| `KRUSGRAPH_CHECK_CHIPS` | Next steps after `/check`'s demo | `/app` open (`KRUSGRAPH_APP_OPEN`, on by default) | Adds nothing while `/app` is closed | `chk1_check_chips` | Nothing in it reads Fabric |

## The Fabric item's engine and editor

| Switch | What it does | What it needs | Beside other switches | Tests | Not run in Fabric |
| --- | --- | --- | --- | --- | --- |
| `KRUSGRAPH_PERF1` | Compressed answers and reads kept a short while | Nothing | A Create may reuse a review's reads unless `KRUSGRAPH_CREATE_FRESH` is on | `perf1` | All of it |
| `KRUSGRAPH_CREATE_FRESH` | A Create reads the plan's counts afresh | `KRUSGRAPH_PERF1` | Does nothing alone | `sec4c_hardening` | All of it |
| `KRUSGRAPH_DUP1` | A second Create of an item is refused while the first runs | Nothing | One process only: a second replica does not know of the first | `dup1_create_guard` | All of it |
| `KRUSGRAPH_DPO1` | "About this data product" in the editor and the agent's instructions | Nothing | Changes the data agent's instructions | `dpo1_product_about` | All of it |
| `KRUSGRAPH_ARCHIVE` | Archive and Restore on the data product's page | Nothing | Writes to Fabric | `arch1_archive` | All of it |
| `KRUSGRAPH_PRESCAN` | Suggested data products when an item opens | Nothing | Reads names when the item opens | `prescan1_names_pass` | All of it |
| `KRUSGRAPH_ONELAKE_SAVE` | "Save to lakehouse Files" in the editor | The set-up in [ONELAKE-SAVE-SETUP.md](ONELAKE-SAVE-SETUP.md) | Writes a file to OneLake | `wb14_onelake_save` | See that page |
| `KRUSGRAPH_RAYFIN_AUTH_EXPLICIT` | The App package names `delegated` sign-in | Nothing | None found | `ws2_rayfin_auth` | No package has been deployed |
| `KRUSGRAPH_RAYFIN_STUDIO_PAGES` | The App package also shows the data product | Nothing | None found | `rayf2_rayfin_studio` | No package has been deployed |

## Sign-in, discovery and the website

| Switch | What it does | What it needs | Beside other switches | Tests | Not run in Fabric |
| --- | --- | --- | --- | --- | --- |
| `KRUSGRAPH_CLIENT_REGISTRATION` | Sign-in at `/mcp/connect` for clients that register themselves | `KRUSGRAPH_REGISTRATION_KEY` and `KRUSGRAPH_REGISTRATION_STORE` | Several pages say other things about how to connect. In self-hosted mode it also needs `KRUSGRAPH_REGISTRATION_CLIENT_DOMAINS` | `client_registration`, `site` | Nothing in it is a Fabric call |
| `KRUSGRAPH_CLIENT_REGISTRATION_DCR` | Clients may also register at `/oauth/register` | `KRUSGRAPH_CLIENT_REGISTRATION` | Does nothing alone | `client_registration` | Nothing in it is a Fabric call |
| `KRUSGRAPH_CARD_CONNECT_URL` | The server card lists `/mcp/connect` | `KRUSGRAPH_CLIENT_REGISTRATION` | Does nothing alone | `reg1_card_remote` | Nothing in it is a Fabric call |
| `KRUSGRAPH_TOKEN_SWEEP_TIMER` | Expired registration records are deleted on a timer | `KRUSGRAPH_CLIENT_REGISTRATION` with a table as store | None found | `sweep1_timer` | The deletions in a live table |
| `KRUSGRAPH_PREVIEW` | The preview `/example/sales-planning` | Nothing | Only `1` turns it on. The page is marked noindex | `planning`, `src1_sources_page` | Nothing in it reads Fabric |

## Krusgraph's own service: trials, billing and records

| Switch | What it does | What it needs | Beside other switches | Tests | Not run in Fabric |
| --- | --- | --- | --- | --- | --- |
| `KRUSGRAPH_ENTITLEMENTS` | The paid-plan check | Entitlements in the environment or a table | `KRUSGRAPH_TRIAL` takes its place when both are on. Stops the start in self-hosted mode | `marketplace`, `inv1_invoiced_entitlements` | Nothing in it is a Fabric call |
| `KRUSGRAPH_TRIAL` | The 30-day trial per organisation | `KRUSGRAPH_ENTITLEMENTS_TABLE`; without it every create is refused, and reading still works | Stops the start in self-hosted mode | `n213_trial` | Nothing in it is a Fabric call |
| `KRUSGRAPH_INVOICES` | Invoiced organisations open Create | `KRUSGRAPH_ENTITLEMENTS_TABLE`; without it, or while it cannot be read, a create answers that Krusgraph is turned off for the organisation | Stops the start in self-hosted mode | `inv1_invoiced_entitlements` | Nothing in it is a Fabric call |
| `KRUSGRAPH_APP_TRIAL_NO_MARKETPLACE` | A trial started from `/app` without Marketplace | `KRUSGRAPH_ENTITLEMENTS_TABLE` | Stops the start in self-hosted mode | `apbuy1_app_trial` | Nothing in it is a Fabric call |
| `KRUSGRAPH_TENANT_AUTO_TRIAL` | A first opening of the item starts a trial | `KRUSGRAPH_TENANT_ACCESS=table` | Does nothing alone | `onb1_onboarding`, `testgap2_tenant_access` | Nothing in it is a Fabric call |
| `KRUSGRAPH_SIGNUP` | The website's form for a free trial | `KRUSGRAPH_ENTITLEMENTS_TABLE` | Stops the start in self-hosted mode | `su1_signup` | Nothing in it is a Fabric call |
| `KRUSGRAPH_MAIL` | Onboarding and trial e-mails are sent | An e-mail service, see [ONBOARDING-MAIL.md](ONBOARDING-MAIL.md) | Sends mail to people. Stops the start in self-hosted mode | `su2_onboarding_mail` | A real send |
| `KRUSGRAPH_SIGNUP_AUTO_ALLOW` | Organisations with a signup may use the item | `KRUSGRAPH_SIGNUP` | Lets organisations in without a person's yes. Stops the start in self-hosted mode | `su2_onboarding_mail` | Nothing in it is a Fabric call |
| `KRUSGRAPH_ACTIVITY_DATES` | Four activity days per customer organisation | `KRUSGRAPH_ENTITLEMENTS_TABLE` | Keeps more about an organisation; read the privacy text first | `rt1_activity_dates` | Nothing in it is a Fabric call |
| `KRUSGRAPH_ORG_LOG` | A row per organisation that signs in, at `/admin/organisations` | `KRUSGRAPH_ENTITLEMENTS_TABLE` and `KRUSGRAPH_METRICS_TOKEN`; a salt to count people | Keeps tenant ids: the privacy text live first, then the switch. Delete the rows before turning it off. The page is added when the server starts | `orglog1_organisations` | Nothing in it is a Fabric call |
| `KRUSGRAPH_ONBOARDING_FUNNEL` | The day of an organisation's first steps | `KRUSGRAPH_ENTITLEMENTS_TABLE` | As above | `onb1_onboarding` | Nothing in it is a Fabric call |
| `KRUSGRAPH_MARKETPLACE` | The Marketplace landing page, webhook and store | Its own identifiers and secret; the start stops without them | Stops the start in self-hosted mode | `marketplace` | A real purchase |
| `KRUSGRAPH_RENEWAL_WATCH` | One reminder to the founder per term when a Marketplace subscription's renewal is off, and a draft mail at `/admin/customers` | `KRUSGRAPH_MARKETPLACE`; without it nothing is read | Starts the 6-hour sweep also when `KRUSGRAPH_TRIAL` and `KRUSGRAPH_SIGNUP` are off. Keeps more about a subscription; read the privacy text first. `KRUSGRAPH_ACTIVITY_DATES` fills in the last use. Stops the start in self-hosted mode | `renew1_renewal_watch` | A real subscription, see [LIVE-TEST.md](LIVE-TEST.md) |
| `KRUSGRAPH_SELF_HOSTED` | Only the MCP addresses and the item's engine are served | Entra sign-in (`MCP_PUBLIC_URL`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET`); the start stops without them | Stops the start together with `KRUSGRAPH_MARKETPLACE`, `KRUSGRAPH_TRIAL`, `KRUSGRAPH_SIGNUP`, `KRUSGRAPH_MAIL`, `KRUSGRAPH_ENTITLEMENTS`, `KRUSGRAPH_INVOICES`, `KRUSGRAPH_APP_TRIAL_NO_MARKETPLACE`, `KRUSGRAPH_SIGNUP_AUTO_ALLOW` or `KRUSGRAPH_RENEWAL_WATCH`. `/app` and the website are not served | `selfhost1_self_hosting` | A customer's own installation |

## Which tools fit in the listing together

`tools/list` for the read-only tools has a ceiling of 86 250 characters in the tests
(`tests/test_tool_descriptions.py`), measured with `KRUSGRAPH_ADVANCED_TOOLS=1`. Without that switch the listing is the guided
path's: 21 460 characters with the others off and 24 799 with everything on, far under the ceiling. The figures below are
for `KRUSGRAPH_ADVANCED_TOOLS=1`, measured on 29 December 2026 (OSSIE2, on Python 3.12). The last two columns are with `KRUSGRAPH_SHORT_SCHEMAS` on
as well.

| Turned on | Read-only tools | `/mcp/read` | Read-only tools, short | `/mcp/read`, short |
| --- | --- | --- | --- | --- |
| nothing more | 85 861 | 80 870 | 79 109 | 74 613 |
| `KRUSGRAPH_OUTSIDE_FABRIC` | 85 898 | 80 907 | 79 146 | 74 650 |
| `KRUSGRAPH_TOPICS` | 86 048 | 81 057 | 79 279 | 74 783 |
| `KRUSGRAPH_JOIN_TREE` | 86 096 | 81 105 | 79 327 | 74 831 |
| `KRUSGRAPH_SWEEP` | 86 874, over | 81 883 | 80 040 | 75 544 |
| `KRUSGRAPH_INGEST_PLAN` | 87 467, over | 82 476 | 80 614 | 76 118 |
| `KRUSGRAPH_CHANGES` | 87 609, over | 82 618 | 80 714 | 76 218 |
| `KRUSGRAPH_MATCH_RECORDS` | 87 646, over | 82 469 | 80 762 | 76 109 |
| `KRUSGRAPH_REPO_HINTS` | 88 087, over | 83 096 | 81 191 | 76 695 |
| `KRUSGRAPH_MIGRATION_TOOLS` | 89 835, over | 84 844 | 82 743 | 78 247 |
| `KRUSGRAPH_MCP_APPS` | 81 250 | 76 545 | 74 498 | 70 288 |
| everything but `KRUSGRAPH_MCP_APPS` | 98 485, over | 93 308, over | 90 774, over | 86 121 |
| everything | 92 976, over | 88 085, over | 85 265 | 80 898 |

So **with `KRUSGRAPH_MCP_APPS` and `KRUSGRAPH_SHORT_SCHEMAS` on, every tool switch fits at once**. Until SWALL3 `/mcp/read` left out
`ingest_plan_draft` and `cost_sweep`; now that it serves them, everything on is over there too without the short schemas.

**With `KRUSGRAPH_SHORT_SCHEMAS` and without `KRUSGRAPH_MCP_APPS`**, any one of the switches fits, but not all. Leaving one of these
pairs or threes out makes the rest fit: `KRUSGRAPH_MIGRATION_TOOLS` with `KRUSGRAPH_SWEEP` (86 209) or with `KRUSGRAPH_INGEST_PLAN` (85 635), or
`KRUSGRAPH_REPO_HINTS` with `KRUSGRAPH_SWEEP` and `KRUSGRAPH_CHANGES` (86 156) or `KRUSGRAPH_MATCH_RECORDS` (86 108).

**Without `KRUSGRAPH_SHORT_SCHEMAS`** and without `KRUSGRAPH_MCP_APPS`, only `KRUSGRAPH_JOIN_TREE`, `KRUSGRAPH_OUTSIDE_FABRIC`
and `KRUSGRAPH_TOPICS` fit. `KRUSGRAPH_OUTSIDE_FABRIC` fits with either of the other two; those two together are 33 characters over (86 283).
`KRUSGRAPH_MCP_APPS` leaves out the output schemas and makes room. With it on, these are the largest sets that fit; a smaller set
of the same switches fits too:

| With `KRUSGRAPH_MCP_APPS` and `KRUSGRAPH_JOIN_TREE` | Read-only tools |
| --- | --- |
| `KRUSGRAPH_MIGRATION_TOOLS`, `KRUSGRAPH_SWEEP` | 86 038 |
| `KRUSGRAPH_CHANGES`, `KRUSGRAPH_MATCH_RECORDS`, `KRUSGRAPH_SWEEP` | 85 717 |
| `KRUSGRAPH_CHANGES`, `KRUSGRAPH_INGEST_PLAN`, `KRUSGRAPH_SWEEP` | 85 534 |
| `KRUSGRAPH_CHANGES`, `KRUSGRAPH_REPO_HINTS`, `KRUSGRAPH_SWEEP` | 86 159 |
| `KRUSGRAPH_MATCH_RECORDS`, `KRUSGRAPH_INGEST_PLAN`, `KRUSGRAPH_SWEEP` | 85 456 |
| `KRUSGRAPH_MATCH_RECORDS`, `KRUSGRAPH_REPO_HINTS`, `KRUSGRAPH_SWEEP` | 86 081 |
| `KRUSGRAPH_INGEST_PLAN`, `KRUSGRAPH_REPO_HINTS`, `KRUSGRAPH_SWEEP` | 85 898 |

`KRUSGRAPH_OUTSIDE_FABRIC` adds 37 characters to any of these, and each still fits with it. `KRUSGRAPH_INGEST_PLAN` with
`KRUSGRAPH_MIGRATION_TOOLS` is over also without `KRUSGRAPH_JOIN_TREE` (86 389), and `KRUSGRAPH_CHANGES` with `KRUSGRAPH_MATCH_RECORDS` and
`KRUSGRAPH_INGEST_PLAN` is 53 characters over; both fit with `KRUSGRAPH_SHORT_SCHEMAS`. `KRUSGRAPH_CONFIRM_WRITES`, `KRUSGRAPH_SWEEP_APPLY` and
`KRUSGRAPH_IGNITE` lengthen only the creating tools, which this ceiling does not count. No other switch changes the
listing's length.

`KRUSGRAPH_TOPICS` adds 187 characters, 170 with the short schemas. The figures for "everything" and the sets above are without
it. Of the sets with the cards, the two with `KRUSGRAPH_REPO_HINTS` and either `KRUSGRAPH_CHANGES` or `KRUSGRAPH_MATCH_RECORDS` are then over (86 346
and 86 268); the others fit, and so does everything with `KRUSGRAPH_MCP_APPS` and `KRUSGRAPH_SHORT_SCHEMAS` (85 435). In the guided path's listing it adds the tool
itself: 24 381 characters with nothing else on.

**What `KRUSGRAPH_SHORT_SCHEMAS` takes out.** The input schemas carry a `title` per argument that repeats the argument's name
(`"title": "Workspace"` for `workspace`), and one for the schema (`sample_rowsArguments`). Only those go. The tools' own titles
and annotations, the descriptions, types and defaults, and a title that says something else, stay
(`fabric_backend/short_schemas.py`, `tests/test_swall3_short_schemas.py`). The MCP specification (revision 2025-11-25) asks
for no title on an argument, JSON Schema calls it a decoration for a user interface, and the MCP Python SDK's main branch
leaves the same titles out. A client that draws a form from the schema may then show `workspace` where it showed
"Workspace"; no client's form has been tried.

## Running the tests with switches on

```bash
env KRUSGRAPH_SIE4=1 python -m pytest -q tests/test_sie1_sie4.py
```

A test about what holds with every switch off is named in `tests/default_switches.json`, grouped by what it takes for granted
and with the switches that change it; the marker `@pytest.mark.default_switches("KRUSGRAPH_...")` says the same beside a
test (`tests/default_switches.py`). With no switch on, neither does anything. With one on, those tests of a file run in
one child process without the switches, because many are read when the server is imported. Nothing is skipped: a test
that fails there fails the run. So a run with switches on shows what a switch breaks, not what it was built to change.

**What the run with everything on showed.** On 28 December 2026 the suite was run once with 87 switches on: 673 tests failed,
706 stopped with an error and 13 869 passed, in 853 test functions with a failure. Each was traced to a switch by running it
with fewer on. A test can be in several groups, and the list also holds tests about two switches that came after the run
(`KRUSGRAPH_TRUE_TOTALS` and `KRUSGRAPH_SAP_LINKS`). What was wrong in the code is corrected in the round's changelog line.

SWALL3 ran it again with 90 switches on, among them those two and `KRUSGRAPH_SHORT_SCHEMAS`, in six parts: 15 314 passed,
67 failed and 29 were skipped for the reasons they always are. 37 of the 67 state the default and are in the table now, 14 came
from what one test file left in memory for the next, 11 were tests or a tool that read the SAP pack's files with a switch's additions, and 3 showed
faults in the code, corrected in SWALL3's changelog line. The last two still fail; see below the table. After that, main's newer
tests, those of the drafts and the files that had failed were run again with 92 switches on (`KRUSGRAPH_APP_CLEAN` and
`KRUSGRAPH_APP_DOWNLOADS` too), not the whole suite.

| What the tests take for granted | Tests | Switches that change it |
| --- | --- | --- |
| The text of an answer is the tool's JSON alone. With the cards on it begins with the coach, and the JSON is the structured content. | 15 | `KRUSGRAPH_MCP_APPS` |
| A dry run has no confirm_token, a create runs on dry_run=false alone, and the creating tools' schemas have no such parameter. | 44 | `KRUSGRAPH_CONFIRM_WRITES` |
| A failed call is an ordinary result, not marked isError. | 3 | `KRUSGRAPH_TOOL_IS_ERROR` |
| The tools, their number, the length of the listing, the tool pages and the examples are those of the default listing. | 64 | `KRUSGRAPH_CHANGES`, `KRUSGRAPH_IGNITE`, `KRUSGRAPH_INGEST_PLAN`, `KRUSGRAPH_JOIN_TREE`, `KRUSGRAPH_MATCH_RECORDS`, `KRUSGRAPH_MIGRATION_TOOLS`, `KRUSGRAPH_REPO_HINTS`, `KRUSGRAPH_SWEEP`, `KRUSGRAPH_SWEEP_APPLY`, `KRUSGRAPH_TOPICS` |
| verify_build says of an ontology's graph what it says by default. | 5 | `KRUSGRAPH_ONTOLOGY_HONEST_CHECK` |
| The counting statements, the fields of the check's answer, the keys and the drafted items are those of the default (golden answers, statement counts, digests). | 143 | `KRUSGRAPH_AI_REACH`, `KRUSGRAPH_ALERT_GUARD`, `KRUSGRAPH_BIN2`, `KRUSGRAPH_BIN2_OWN`, `KRUSGRAPH_BIND1`, `KRUSGRAPH_CODE_LISTS`, `KRUSGRAPH_CRITICAL_TABLES`, `KRUSGRAPH_DB_EXPORT`, `KRUSGRAPH_DLK1`, `KRUSGRAPH_FK1`, `KRUSGRAPH_GUID1`, `KRUSGRAPH_GUID2`, `KRUSGRAPH_LINK_CHECK`, `KRUSGRAPH_LINK_EVIDENCE`, `KRUSGRAPH_LOST_ZEROS`, `KRUSGRAPH_MIGRATION_KEYS`, `KRUSGRAPH_PAGE_HOST`, `KRUSGRAPH_PATH_AGREEMENT`, `KRUSGRAPH_PRODUCT_SUGGESTIONS`, `KRUSGRAPH_RAYFIN_AUTH_EXPLICIT`, `KRUSGRAPH_RAYFIN_STUDIO_PAGES`, `KRUSGRAPH_REPORT_AMOUNTS`, `KRUSGRAPH_SAP_LINKS`, `KRUSGRAPH_TRUE_TOTALS` |
| The source cards, the packs, the masters and the candidates across systems are those of the default. | 56 | `KRUSGRAPH_BANK_FILES`, `KRUSGRAPH_CARD_MASTERS`, `KRUSGRAPH_CAS_GENESISWORLD`, `KRUSGRAPH_CROSS_PRODUCTS`, `KRUSGRAPH_FORTNOX_PAYMENTS`, `KRUSGRAPH_ID_CHECKS`, `KRUSGRAPH_OWN_MASTERS`, `KRUSGRAPH_PEPPOL`, `KRUSGRAPH_PLAN_MATCHES`, `KRUSGRAPH_REGISTERS`, `KRUSGRAPH_SAP_LINKS`, `KRUSGRAPH_SERVICE_DESKS`, `KRUSGRAPH_SIE4`, `KRUSGRAPH_SOURCE_CARDS2`, `KRUSGRAPH_SOURCE_CARDS3` |
| /app opens on the chat and has only the default's parts, and /check has only its own. | 296 | `KRUSGRAPH_AGENT_PANE`, `KRUSGRAPH_APP_CLEAN`, `KRUSGRAPH_AUDIT`, `KRUSGRAPH_CHECK_CHIPS`, `KRUSGRAPH_OUTSIDE_FABRIC`, `KRUSGRAPH_STUDIO_SPLIT`, `KRUSGRAPH_STUDIO_VIEW`, `KRUSGRAPH_SWEEP` |
| The item's engine reads and writes on each request as in the default, and its page has only the default's parts. | 11 | `KRUSGRAPH_CREATE_FRESH`, `KRUSGRAPH_PERF1`, `KRUSGRAPH_PRESCAN` |
| The permissions the server asks for are the default's. | 7 | `KRUSGRAPH_PIPELINE_EXECUTE`, `KRUSGRAPH_TABLE_COMPARE` |
| Creating is not decided by a trial, a plan or an invoice, and nothing is kept about an organisation. | 414 | `KRUSGRAPH_ENTITLEMENTS`, `KRUSGRAPH_INVOICES`, `KRUSGRAPH_ONBOARDING_FUNNEL`, `KRUSGRAPH_SIGNUP`, `KRUSGRAPH_TRIAL` |
| The sign-in addresses and the site's pages are those of the default. | 14 | `KRUSGRAPH_CLIENT_REGISTRATION` |

Most of the errors have one cause: with `KRUSGRAPH_AUDIT` on, `/app` opens on the audit, so a browser test that waits for the
chat never sees it. One test is not in the list and still fails, with `KRUSGRAPH_CHANGES` or `KRUSGRAPH_SWEEP_APPLY` on, because
it shows a gap: it is not decided which plan `apply_change` and `sweep_apply` belong to
(`tests/test_ent1_gate_covers_creators.py`). Three more showed that `ingest_plan_draft`, `cost_sweep` and `sweep_apply` had no
status in `fabric_backend/tool_status.py`; SWALL3 gave them one.
