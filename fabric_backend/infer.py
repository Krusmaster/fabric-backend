"""Keys and relationships for tables that have none declared.

A lakehouse SQL endpoint has no primary keys and no foreign keys. A warehouse may have them
(NOT ENFORCED) — if so, they win. Otherwise we go by names, in this order, and every result says
which rule produced it so you can overrule it.

Names are compared without case, separators or a table-wide column prefix (TPC-H style `N_NATIONKEY` in
NATION is read as `nationkey`), after transliteration of å ä ö ü ß, and a table named `<X>Header` also answers to
`<X>`; a leading kind word (`dim_`, `dimension_`, `fact_`, `tbl_`, `stg_`, `vw_`, `ref_`, `lkp_`) is not part of a table's name,
nor (round NAMES1) a leading word that every table name of the schema shares, or all but one from four tables up
(`bronze_`, `src_`, `saleslt_`: shared_prefix; not a kind word, and not when it is itself a table's name, `order` next to
`orders`), reported on plan.name_prefix and on the note of each relationship that rests on it. When a
literal name finds nothing, the same comparison is made through the synonym table SYNONYMS (abbreviations, Swedish and
German business words); every such match is reported under plan.synonyms and on the relationship's `note`.

Keys (per table):
  K0  declared primary key
  K1  `keys` override from the caller
  K2  a column named `id`, `no`, `nr`, `<table>_id`, `<table>id`, `<singular>_id`, `<singular>id`, `<table>_key`, `<table>_code`, `<table>_nr`, `<table>_no`, `<table>_sk`, `<table>_bk`, or an abbreviation of the table name
      (four letters or more) with one of those suffixes: `cust_key` in customer. An abbreviation that is another
      table's name (`ps_partkey` in PARTSUPP names PART) is a reference, not a key. When nothing matches literally, the
      same through the synonym table (`KundNr` in `kunder`, `cust_id` in `dim_customer`), reported under `synonyms`.
      A date table (`date`, `dates`, `calendar` after the prefixes) with no such column is keyed by its column `Date`
      when that column has a date type (`dimension_date.Date`, round NAMES1). Round LINK1: when no other name fits,
      `<table>_number` (`CustomerNumber` in customers), then a column named after the last word of a table name of two
      or more words with a key suffix (`SalesTerritory.TerritoryID`), only when no other table is named after that
      word or after the words before it (`order_items.item_id` is not taken: `orders` is a table) and exactly one
      column fits.
  K3  nothing — the table gets no key; it can be queried but not by pk, and nothing can point at it
  K4  junction: no column names a key and the table starts with two or more reference columns; together they are the key
      (film_actor: actor_id + film_id). Not applied to history tables (a column named start_*, valid_from,
      effective_* or *_from), whose key also needs the date.
  K5  line: no column names a key; the reference to the header table plus a line-number column
      (line_no, position, seq…). The header is the table the line table is named after (order_items → orders),
      else the first reference column.
  K6  counted in the rows (propose.py; only with `execute` and profile=True), where no name gives a key: the column
      that is unique and never NULL in two or more rows and is named like an identifier (the first such column), or
      the table's first column when it is unique; else the shortest unique combination of the table's first two to
      four columns, never all of its columns. A client column that leads the table is part of the key, and so is a
      company column (CONO, DATAAREAID) that leads the table and repeats in the rows (round CK1).
      With the profile on, every key by name or from a pack is also counted in the same call (plan.profile).

Relationships (per column of a table A that is not A's own key):
  R0  declared foreign key
  R1  column named `<B>_id` / `<B>id` / `<singular B>_id` / `<singular B>id` (also _key, _code, _nr, _no, _sk, _bk) where B has a single key
  R2  column has exactly the same name as B's single key column, and that name is not just `id`
      (`customer_id` in orders -> customers.customer_id; `id` never matches)
  R3  all of B's composite key columns appear in A (header/items: order_id+line in order_items
      vs order_id in orders is R1; sales_org+plant in both is R3)
  R4  weaker name match when R1 and R2 find nothing: the R1/R2 shapes through the synonym table (`Kunde_ID` → `Kunden`,
      `cust_id` → `customers`, noted on the relationship), a role before B's name (`manager_staff_id` → staff,
      `ShipToAddressID` → Address), or an abbreviation of B of four letters or more (`o_custkey` → customer); never
      across suffixes (`wwi_order_id` does not point at a table keyed by `order_key`). When two tables answer to the
      same name, the one whose key carries the column's suffix wins; otherwise the column is ambiguous.
      Round LINKR1: a role or an abbreviation that fits the column's own table as well points at no other table by name.
      `transaction.tranid` is the document's own number, not a `transactionline`; `prod_id` in products next to
      producers is ambiguous. A table named after the target keeps its link (`customer_orders.cust_id` → customers).
      Round LINK1, table name: a column named B alone or B plus `number` (`invoices.Customer`, `CustomerNumber`;
      singular or plural, any case) where B's single key is named after B (`CustomerNo`, `CustomerID`,
      `CustomerCode`, `CustomerNumber`), only when the two types are of the same kind (whole numbers, text, guid; a
      date or an alias type never; a columns list without types is not compared). `Customers.Region` (text, the
      region's name) does not point at Region keyed by RegionID (int). Two tables: ambiguous. Noted on the relationship.
  R5  checked against the rows: a code column `<stem>_code` / `<stem>_no` / `<stem>_key` where a table with the same stem
      (singular/plural, snake/camel; a trailing Salesforce `__c` aside, words before the stem allowed:
      `ERP_Customer_No__c`) is keyed by `code`/`no`/`key` or `<stem>_code`/`_no`/`_key`, or has no key and a column
      `code`/`no`/`key` that is unique and never NULL in the rows (that column then becomes its key, rule R5); or a role
      name (`ship_to_id`, `created_by`, `approved_by`) whose role word says what the table holds (an address, a
      person). Runs only when plan() is given `execute`, for columns R0–R4 left unlinked. Planned only when the rows
      support it: same type family, every non-NULL value of the column is in the table's key, at least two distinct
      values, and exactly one table qualifies. Otherwise it goes to plan.proposed with the reason, never applied.
      Same-named columns (`code`, `name`) in two unrelated tables are never compared with each other.
  R6  counted in the rows (propose.py; only with `execute` and profile=True): a column the names left ambiguous or
      unlinked (and a table's own key column that another key has the same name as) whose every value is in one
      single-column key of the same type. Names rank the keys the values fit (the key's own name, then a column that
      carries the table's name); between keys of one name the one with the fewest rows is the nearest. Applied only with support from the name; otherwise proposed with the counts
      (plan.proposed). Whole numbers without name support are never linked. A link whose values match only after
      trimming, case folding or stripping leading zeros is proposed with those counts, never applied.
A column that could point at two tables is reported as ambiguous and not applied.

SAP pack (before K2–K5 and R1–R4): when two or more tables are tables a knowledge pack describes (sap_pack.py,
fabric_backend/packs/sap/, and since round n78 packs/younium_salesforce/), with or without a prefix (`VBAK`, `vbak`,
`sap_vbak`, `younium_invoices`, `sf_account`), their keys and the relationships between them come from the pack that
recognises most of them (sap_pack.match_any), with the rule "SAP pack" for every pack and the pack's name and public
source on the relationship's note. A pack whose table names are ordinary words (accounts, invoices, Contact) is taken
only when one of the tables it recognises has a name of the system's own (subscription_versions,
OpportunityLineItem), or, for the dynamics365 pack since round DV1, when the landing shows the tables came from Dataverse
through Link to Microsoft Fabric (rule "Link to Fabric landing", sap_pack.landing_evidence: its system columns on the
tables; plan.pack.lit_by says so, and such a pack never wins over one that counts by its own names). Name rules add
nothing between two such tables (`LIPS.VBELN` is a delivery, not an order).
Declared keys (K0), the caller's keys (K1) and confirmed relationships still win. A schema without such tables gets
exactly the plan it got before. The pack is a suggestion with a source; validate_plan checks it against the rows.
A pack join that is not an equality on the target's key goes to plan.extended (ExtendedRelationship), never to
plan.relationships: kind "unique" (a unique column set of the target that is not its key, CVI_CUST_LINK.PARTNER_GUID ->
BUT000) and kind "valid_on" (the key without its valid-to column, plus a date inside the target row's period,
ACDOCA.RCNTR on BUDAT -> CSKS DATAB..DATBI); and any join that holds only where a column has given values (where:
VBFA.VBELN -> LIKP for rows whose VBTYP_N is a delivery). Everything built from plan.relationships stays a key join.

Krusgraph's own silver tables (round FIX1, combined_keys.read): the silver step writes one text column per composite key
and per composite link (MANDT + KUNNR -> MANDT_KUNNR_key). On a schema that holds them, a composite key (by a pack or a
name rule) with its combined column becomes that column, and a link whose source has the combined column of its source
columns becomes a one-column link to the target's combined key, with the same rule and a note naming the parts
(plan.combined_read lists them). Nothing changes for a schema without such columns.
"""
from __future__ import annotations

import re
from collections import Counter
from contextvars import ContextVar
from dataclasses import dataclass, field

from .name_index import NameIndex
from .refused_names import one_line, refused, shown
from .schema import Schema, Table


@dataclass
class Relationship:
    source: str                      # the table holding the reference (the "many" side)
    source_cols: list[str]
    target: str                      # the table being pointed at (the "one" side)
    target_cols: list[str]
    rule: str                        # R0..R6, "SAP pack", "confirmed", "CSN metadata" or "decided"
    field_name: str = ""             # GraphQL field on the source, e.g. "customer"
    reverse_name: str = ""           # GraphQL field on the target, e.g. "orders"
    note: str = ""                   # how the name was read when it was not literal: "through the synonym table: kund -> customer"

    @property
    def key(self) -> tuple:
        return (self.source, tuple(c.lower() for c in self.source_cols), self.target)


@dataclass
class ExtendedRelationship(Relationship):
    """A relationship that is not an equality join on the target's key, so it lives in plan.extended and not in
    plan.relationships (which the API, the semantic model, the views and the notebooks read as key joins):
      kind "unique":   equality on a unique column set of the target that is not its key (KONV.KNUMV -> VBAK.KNUMV,
                       CVI_CUST_LINK.PARTNER_GUID -> BUT000.PARTNER_GUID);
      kind "valid_on": equality on the target's key without its validity column, plus a date of the source row that
                       falls in the target row's validity period (ACDOCA.RCNTR on BUDAT -> CSKS.KOSTL, DATAB..DATBI).
    valid_on = {"source_date": ..., "target_from": ..., "target_to": ...} for kind "valid_on".
    valid_on may say {"on": "today", ...} instead of a source_date: the target row valid on the date of the call
    (KNA1.ADRNR -> ADRC, DATE_FROM..DATE_TO).
    where: filters that say for which rows the join holds, on either side, as [{"side": "source"|"target", "column": ...,
    "in": [values]}], or {"blank": true} for SAP's blank (NULL, '' or ' ': ADRC.NATION, the standard version): VBFA.VBELN -> LIKP where VBFA.VBTYP_N is a delivery, EKBE -> RBKP where EKBE.VGABE is '2'. Any kind
    can carry them, a key join too; a filtered relationship always lives in plan.extended."""
    kind: str = "unique"
    valid_on: dict | None = None
    cardinality: str = "many-to-one"
    where: list = field(default_factory=list)

    def filter_sql(self, side: str, alias: str, quote=lambda c: f"[{c}]") -> list[str]:
        """The where entries of one side as SQL conditions: s.[VBTYP_N] IN ('J', 'T')."""
        out = []
        for w in self.where:
            if w["side"] != side:
                continue
            col = f"{alias}.{quote(w['column'])}"
            if w.get("blank"):                                          # NULL, '' or ' ': however the tool wrote SAP's blank
                out.append(f"COALESCE(LTRIM(RTRIM({col})), '') = ''")
            else:
                values = ", ".join(str(v) if isinstance(v, int) else "'" + str(v).replace("'", "''") + "'" for v in w["in"])
                out.append(f"{col} IN ({values})")
        return out

    def period_sql(self, source_alias: str = "s", target_alias: str = "t", quote=lambda c: f"[{c}]", today: str | None = None) -> str:
        """For kind valid_on: the date inside the target row's period. The date is the source row's (source_date), or
        with on="today" the date of the call as text in SAP's YYYYMMDD form, the form SAP stores dates in."""
        v = self.valid_on or {}
        if v.get("on") == "today":
            from datetime import date
            when = "'" + (today or date.today().strftime("%Y%m%d")) + "'"
        else:
            when = f"{source_alias}.{quote(v['source_date'])}"
        return f"{when} BETWEEN {target_alias}.{quote(v['target_from'])} AND {target_alias}.{quote(v['target_to'])}"

    def join_sql(self, source_alias: str = "s", target_alias: str = "t", quote=lambda c: f"[{c}]") -> str:
        """The ON clause of the join, in the target's terms."""
        on = [f"{source_alias}.{quote(a)} = {target_alias}.{quote(b)}" for a, b in zip(self.source_cols, self.target_cols)]
        if self.kind == "valid_on" and self.valid_on:
            on.append(self.period_sql(source_alias, target_alias, quote))
        on += self.filter_sql("source", source_alias, quote) + self.filter_sql("target", target_alias, quote)
        return " AND ".join(on)


@dataclass
class Plan:
    schema: Schema
    keys: dict[str, tuple[list[str], str]] = field(default_factory=dict)  # table -> (cols, rule)
    relationships: list[Relationship] = field(default_factory=list)
    ambiguous: list[dict] = field(default_factory=list)
    keyless: list[str] = field(default_factory=list)
    synonyms: list[dict] = field(default_factory=list)    # keys and relationships that rest on the synonym table (SYNONYMS)
    pack: dict | None = None                               # what a knowledge pack recognised (sap_pack.py); None when none did
    extended: list = field(default_factory=list)          # ExtendedRelationship: joins on a unique non-key column or valid on a date
    proposed: list[dict] = field(default_factory=list)    # R5 candidates the rows did not support, each with its reason; never applied
    counted: dict | None = None                            # what R5 counted in the rows: candidates, queries, sample (None: no rows read)
    # n221: keys the Krusgraph item's review stands behind for this build: {table: {columns, how, checked_at}}, how is
    # "rows" (passed Check against the rows, not stale) or "accepted" (accepted in the review). silver.spec de-duplicates on
    # them as on K0/K1/R5; the rule itself is unchanged, so the plan's identity and every other output stay the same.
    checked_keys: dict = field(default_factory=dict)
    # F2: what the row profile counted in this call (propose.Profile.summary): the keys counted, K6 and R6, what was not
    # reached. None: no profile ran (no connection, or profile off).
    profile: dict | None = None
    # CDS2: what a CSN file declared for this schema (csn.plan's report: keys, links, amounts with their level, what was
    # not applied and why). None: no CSN given. Its keys and links carry the rule "CSN metadata"; validate_plan counts them.
    csn: dict | None = None
    # BL42: what a Dataverse $metadata file declared for this schema (dataverse_meta.plan's report). Its keys and plain
    # lookups carry the rule "Dataverse metadata"; validate_plan counts them. None: no $metadata given.
    dataverse: dict | None = None
    # L1: what the tenant's earlier decisions did to this plan (decisions.plan's report: accepted keys and links applied
    # with the rule "decided", rejected ones not proposed, conflicts, what no longer applies). None: no decisions read.
    decisions: dict | None = None
    # FIX1: the silver step's combined key columns read back (combined_keys.read): {table: [{column, combines, for}]}.
    # Empty when the schema holds none, and then the plan is what it was before.
    combined_read: dict = field(default_factory=dict)
    # SR2: what the SAP Data Dictionary tables in the schema declared (ddic.plan's report: keys D1, links D2 with the
    # declared cardinality counted D3, gaps D6, the comparison with the SAP pack D7). Its keys and links carry the rule
    # "SAP DDIC"; validate_plan counts them. None: no dictionary tables in the schema.
    ddic: dict | None = None
    # SR4: SAP's texts and customizing as declared (sap_terms.check's report: data element texts D4, fixed values D5,
    # order types and item categories C1/C2 with C5/C6, the counted rules C3 and C4). The drafts read their descriptions
    # from it, marked as declared. None: no text or customizing tables in the schema.
    sap_terms: dict | None = None
    # SR5: a declared rules file (declared_rules.check's report: rules P1 and up counted, KPIs checked, terms applied as
    # declared). Set by declared_rules.apply or plan_from(rules_file=...). None: no file given.
    declared_rules: dict | None = None
    # NAMES1: the leading word every table name shares (bronze_, src_, saleslt_) that the name rules read as not part of a
    # table's name in this plan: {prefix, tables, why}. None: no such word, and the plan is what it was before.
    name_prefix: dict | None = None

    def summary(self) -> str:
        lines = [f"{len(self.schema)} tables, {len(self.keys)} with keys, {len(self.relationships)} relationships"]
        if getattr(self, "nothing_read", None):                        # NBDOC1: set by plan_from when it found no tables
            lines.append(self.nothing_read)
        if self.counted and (self.counted.get("candidates") or self.counted.get("queries")):   # nothing to count: no line
            c = self.counted
            lines.append(f"R5 counted {c['candidates']} code or role column(s) in the rows: {c['queries']} counting query(ies)"
                         + (f", at most {c['sample']} distinct values of a column each" if c.get("sample") else "")
                         + (f"; {c['not_counted']} candidate(s) left for validate_plan or suggest_relationships (limit {c['max_queries']} queries)"
                            if c.get("not_counted") else ""))
        if self.counted and (self.counted.get("not_checked_time") or self.counted.get("scan")):    # n226
            lines.append(f"R5: {self.counted.get('not_checked_time', 0)} candidate(s) not checked (time)"
                         + ("; " + self.counted["scan"] if self.counted.get("scan") else "")
                         + ": validate_plan or suggest_relationships count them in a call of their own")
        if self.profile:                                               # F2
            pr = self.profile
            line = (f"counted in this call: {pr['keys_counted']} key(s), {pr['keys_unique']} unique"
                    + (f"; {len(pr['keys_from_rows'])} key(s) from the rows where no name gave one (K6)" if pr.get("keys_from_rows") else "")
                    + (f"; {sum(1 for r in self.relationships if r.rule == 'R6')} link(s) from the rows (R6)"
                       if any(r.rule == "R6" for r in self.relationships) else ""))
            if pr.get("not_unique"):
                line += f"; not unique in the rows: {', '.join(sorted(pr['not_unique']))}"
            if pr.get("not_checked"):
                line += "; the profile did not reach everything (see plan.profile.not_checked)"
            lines.append(line)
        failed = [x for x in self.proposed if x.get("not_counted") == "failed"]
        if failed:                                                     # n172: said plainly, never as "not supported"
            lines.append(f"{len(failed)} candidate link(s) could not be counted because the counting query could not run: "
                         + ", ".join(f"{x['source']}.{'+'.join(x['source_cols'])} -> {x['target']}" for x in failed)
                         + "; not counted, neither confirmed nor rejected: planning again counts it; a confirmed link is counted by validate_plan")
        if self.pack and self.pack.get("lit_by"):                      # DV1: why the pack was read
            lines.append(self.pack["lit_by"]["words"])
        if self.name_prefix:                                           # NAMES1
            lines.append(f"the table names share the leading word {self.name_prefix['prefix']}; the name rules read each table "
                         "without it — see plan.name_prefix")
        if self.schema.left_out:                                       # HARDEN1
            from .refused_names import summary_line as _left_out_line
            lines.append(_left_out_line(self.schema.left_out))
        if self.keyless:
            lines.append("no key (query only; can reference others, cannot be referenced): " + ", ".join(self.keyless))
        if self.ambiguous:
            lines.append(f"{len(self.ambiguous)} ambiguous columns not applied — see plan.ambiguous")
        if self.synonyms:
            lines.append(f"{len(self.synonyms)} name(s) read through the synonym table (translations, abbreviations) — see plan.synonyms")
        if self.proposed:
            r6 = sum(1 for x in self.proposed if x.get("rule") == "R6")
            rows = sum(1 for x in self.proposed if x.get("kind") == "not in the rows")      # E2E2 (link_check.py)
            if len(self.proposed) > r6 + rows:
                lines.append(f"{len(self.proposed) - r6 - rows} code or role column(s) proposed by R5, not applied (the rows did not support them, or they "
                             "were not counted) — see plan.proposed")
            if r6:
                lines.append(f"{r6} link(s) proposed by R6 from the rows, not applied (the name gives no support, the rows fit several "
                             "tables, or only after a conversion) — see plan.proposed")
            if rows:
                lines.append(f"{rows} link(s) by name not applied: the rows say no — see plan.proposed")
        if self.csn:
            c = self.csn
            lines.append(f"{len(c['matched'])} table(s) described by CSN metadata ({', '.join(c['files'])}): {len(c['keys'])} key(s) and "
                         f"{len(c['links'])} link(s) declared, {len(c['not_applied'])} association(s) not applied (rule \"CSN metadata\"; "
                         "declared, not proven: validate_plan counts them) — see plan.csn")
        if self.ddic:                                                  # SR2
            d = self.ddic
            lines.append(f"SAP Data Dictionary tables in the schema: {len(d['keys'])} key(s) and {len(d['links'])} link(s) declared, "
                         f"{len(d['applied']['keys'])} key(s) and {len(d['applied']['links'])} link(s) put in the plan where the SAP pack "
                         f"says otherwise or nothing, {len(d['not_applied'])} not applied, {len(d['missing_check_tables'])} check "
                         "table(s) not landed (rule \"SAP DDIC\"; declared, not proven: validate_plan counts them) — see plan.ddic")
        if self.sap_terms:                                             # SR4
            t = self.sap_terms
            lines.append(f"SAP texts and customizing in the schema: {sum(len(v) for v in t['texts'].values())} column text(s), "
                         f"{len(t['codes'])} code list(s), {len(t['domains'])} field(s) with fixed values counted, {len(t['rules'])} "
                         f"customizing rule(s) counted (rule \"SAP terms\"; declared, then counted) — see plan.sap_terms")
        if self.dataverse:                                             # BL42
            d = self.dataverse
            lines.append(f"{len(d['matched'])} table(s) described by Dataverse metadata ({', '.join(d['files'])}): {len(d['keys'])} key(s) and "
                         f"{len(d['links'])} lookup(s) declared, {len(d['filtered'])} multi-table lookup link(s) and "
                         f"{len(d['not_applied'])} other(s) not applied (rule \"Dataverse metadata\"; declared, not proven: "
                         "validate_plan counts them) — see plan.dataverse")
        if self.decisions and self.decisions.get("rules"):
            from .decisions import summary_line
            lines.append(summary_line(self.decisions))
        if getattr(self, "guid_keys", None) and (self.guid_keys["keys"] or self.guid_keys["links"]):   # GUID2: switch on, a step ran
            from .guid_keys import summary_line as _guid_line
            lines.append(_guid_line(self))
        if getattr(self, "repo_hints", None):                          # SCAN2: set only when a repo's hints were given
            from .repo_hints import summary_line as _repo_line
            lines.append(_repo_line(self))
        if self.pack and len(self.pack.get("by_schema") or {}) > 1:     # SM5: one pack per schema of a combined plan
            per = ", ".join(f"{k}: {v}" for k, v in self.pack["by_schema"].items())
            lines.append(f"{len(self.pack['tables'])} table(s) recognised by a pack per schema ({per}): keys and relationships "
                         "from their public sources, to be checked with validate_plan — see plan.pack")
        elif self.pack:
            lines.append(f"{len(self.pack['tables'])} table(s) recognised by the {self.pack['pack']} pack: keys and relationships from its "
                         f"public sources (rule \"{self.label(self.pack['rule'])}\"), to be checked with validate_plan — see plan.pack")
        for name, x in ((self.pack or {}).get("also") or {}).items():   # SWALL1: a pack read beside it
            lines.append(f"{len(x['tables'])} table(s) recognised by the {name} pack, read beside it — see plan.pack.also")
        return "\n".join(lines)

    def label(self, rule: str, table: str | None = None) -> str:
        """The rule as a person reads it: the pack's own name for the pack rule (rule_label). E2E1: in a plan over several
        schemas each schema has its own pack, so the pack is the one of `table`'s schema; without `table`, and with
        more than one pack, no single name is right and it is said as such."""
        by = (self.pack or {}).get("by_schema") or {}
        if rule == PACK_RULE and len(set(by.values())) > 1:
            name = str(table or "").lower()                         # `bc.SALES_LINE`, or bc_SALES_LINE where the plan is built
            part = next((x for x in by if name.startswith((x.lower() + ".", x.lower() + "_"))), None)
            return rule_label(rule, by[part]) if part else "knowledge pack"
        return rule_label(rule, self.pack)

    def mermaid(self) -> str:
        from .prefixed_names import in_schema       # TB3: a VBAK~VBELN column is drawn as VBELN
        out = ["erDiagram"]
        for t in self.schema:
            out.append(f"  {_m(t.name)} {{")
            for c in t.column_names:
                mark = " PK" if c in self.keys.get(t.name, ([], ""))[0] else ""
                out.append(f"    {_m(in_schema(self.schema, t.name, c))} {_m(_type_word(t, c))}{mark}")
            out.append("  }")
        for r in self.relationships:
            cols = one_line("+".join(in_schema(self.schema, r.source, c) for c in r.source_cols)).replace('"', "#quot;")   # HARDEN1
            out.append(f'  {_m(r.target)} ||--o{{ {_m(r.source)} : "{cols} {self.label(r.rule, r.source)}"')
        return "\n".join(out)


# The rules, in the words of the docstring above. The site's demo and the MCP tools quote these, so the
# wording users read is the wording the engine documents. Kept in sync by a test.
RULES = {
    "K0": "declared primary key",
    "K1": "`keys` override from the caller",
    "K2": "a column named `id`, `no`, `nr`, `<table>_id`, `<table>id`, `<singular>_id`, `<singular>id`, `<table>_key`, `<table>_code`, "
          "`<table>_nr`, `<table>_no`, `<table>_sk`, `<table>_bk`, or an abbreviation of the table name (four letters or more) with one of those "
          "suffixes (`<table>snr` too: the Swedish genitive, `Leverantorsnr` in `Leverantor`); a leading `dim_`/`dimension_`/`fact_`/`tbl_` is not part of the table's name, nor a leading word every table name of the schema shares "
          "(`bronze_`, `src_`, `saleslt_`; all but one from four tables up; reported on `name_prefix`); a date table (`date`, `dates`, "
          "`calendar`) is keyed by its column `Date` of a date type; when nothing matches literally, the same through the "
          "synonym table (`KundNr` in `kunder`, `cust_id` in `dim_customer`), reported under `synonyms`; when no other name "
          "fits, `<table>_number` (`CustomerNumber` in `customers`), then a column named after the last word of a name of two "
          "or more words (`TerritoryID` in `SalesTerritory`) when no other table is named after that word or the words "
          "before it and one column fits",
    "K3": "nothing — the table gets no key; it can be queried but not by pk, and nothing can point at it",
    "K4": "junction: no column names a key and the table starts with two or more reference columns; together they are the key "
          "(not applied to history tables with a start_*/valid_from/effective_* column)",
    "K5": "line: no column names a key; the reference to the header table plus a line-number column (line_no, position, seq…)",
    "R0": "declared foreign key",
    "R1": "column named `<B>_id` / `<B>id` / `<singular B>_id` / `<singular B>id` (also _key, _code, _nr, _no, _sk, _bk) where B has a single key",
    "R2": "column has exactly the same name as B's single key column, and that name is not just `id`",
    "R3": "all of B's composite key columns appear in A",
    "R4": "weaker name match when R1 and R2 find nothing: the R1/R2 shapes through the synonym table (`Kunde_ID` → `Kunden`, `cust_id` → "
          "`customers`, noted on the relationship), a role before B's name (`manager_staff_id` → staff), or an abbreviation of B of four "
          "letters or more (`o_custkey` → customer); never across suffixes (`wwi_order_id` does not point at a table keyed by `order_key`); "
          "or B's name alone or with `number` (`invoices.Customer`, `CustomerNumber` → customers) where B's key is named after B "
          "(`CustomerNo`, `CustomerID`, `CustomerCode`) and the two types are of the same kind (whole numbers, text, guid; "
          "a list without types is not compared), noted on the relationship",
    "R5": "checked against the rows: a code column `<stem>_code` / `<stem>_no` / `<stem>_key` where a table with the same stem "
          "(singular/plural, snake/camel) has the key `code`/`no`/`key`, or a role name (`ship_to_id`, `created_by`, `approved_by`) "
          "whose role word says what the table holds; planned only when every value is in that table's key, the type family is "
          "the same, there are two or more distinct values and one table qualifies, otherwise proposed with the reason",
    "K6": "counted in the rows (with a connection and the row profile on), where no name gives a key: the column that is unique and never NULL in two or more rows and is named "
          "like an identifier (the first such column), or the table's first column when it is unique; else the shortest unique "
          "combination of the table's first two to four columns, never all of its columns",
    "R6": "counted in the rows (with a connection and the row profile on): a column the names left ambiguous or unlinked whose every value is in one single-column key of the "
          "same type; names rank the keys (the key's own name, then a column that carries the table's name), and between keys of one "
          "name the one with the fewest rows is the nearest; applied only "
          "with support from the name, otherwise proposed with the counts; whole numbers without name support are never linked",
    "confirmed": "given by the caller in `confirmed=[...]`, applied as-is, before inference",
}

_SPLIT = re.compile(r"[^a-z0-9]+")
_SUFFIXES = ("id", "key", "code", "nr", "no", "sk", "bk")
_SUFFIX_RE = re.compile(r"^(.*?)(id|key|code|nr|no|sk|bk)$")
_HEADER = ("header", "hdr")
_TRANSLIT = str.maketrans({"å": "a", "ä": "a", "ö": "o", "ü": "u", "ß": "ss", "é": "e", "è": "e", "ø": "o", "æ": "ae"})
_IRREGULAR = {"people": "person", "children": "child", "men": "man", "women": "woman", "indices": "index", "matrices": "matrix",
              "criteria": "criterion", "mice": "mouse", "geese": "goose", "staff": "staff", "data": "data"}
TABLE_PREFIXES = ("tbl", "t", "dim", "dimension", "fact", "stg", "vw", "v", "ref", "lkp")   # a leading word that says what kind of table, not what it holds
# NAMES1: a leading word every table of the schema shares (or all but one, from four tables up), `bronze_`, `src_`,
# `saleslt_`, is not part of a table's name either. Set by plan() for the duration of one plan (shared_prefix below)
# and reported on plan.name_prefix and on the note of every relationship that rests on it; empty outside plan().
_SHARED: ContextVar[str] = ContextVar("krusgraph_shared_table_prefix", default="")
_LEAD = re.compile(r"^([a-z][a-z0-9]+)[_ .-]+(?=[a-z0-9])")

# The synonym table: a word as it appears in a name -> the English singular the rest of the names use. Abbreviations
# first, then Swedish and German business words in singular and plural (after transliteration, so `leverantörer` is
# `leverantorer`). Used by K2, R1, R2 and R4 when the raw name finds nothing; every such match is reported in
# plan.synonyms and on the relationship's `note`, so a user can see that the link rests on this table.
SYNONYMS = {
    # abbreviations
    "cust": "customer", "prod": "product", "ord": "order", "emp": "employee", "inv": "invoice", "acct": "account", "acc": "account",
    "addr": "address", "cat": "category", "dept": "department", "dep": "department", "supp": "supplier", "vend": "vendor",
    "whs": "warehouse", "mgr": "manager", "org": "organization", "terr": "territory", "trans": "transaction", "txn": "transaction",
    "ctry": "country", "cntry": "country", "curr": "currency", "loc": "location", "proj": "project", "pos": "position",
    # Swedish
    "kund": "customer", "kunder": "customer", "artikel": "product", "artiklar": "product", "produkt": "product", "produkter": "product",
    "ordrar": "order", "faktura": "invoice", "fakturor": "invoice", "leverantor": "supplier", "leverantorer": "supplier",
    "anstalld": "employee", "anstallda": "employee", "medarbetare": "employee", "lager": "warehouse", "avdelning": "department",
    "avdelningar": "department", "adress": "address", "adresser": "address", "land": "country", "lander": "country", "konto": "account",
    "konton": "account", "betalning": "payment", "betalningar": "payment", "projekt": "project", "kategori": "category",
    "kategorier": "category", "butik": "store", "butiker": "store", "region": "region", "regioner": "region", "valuta": "currency",
    "valutor": "currency", "avtal": "contract", "person": "person", "personer": "person", "foretag": "company", "bolag": "company",
    # German
    "kunde": "customer", "kunden": "customer", "bestellung": "order", "bestellungen": "order", "auftrag": "order", "auftraege": "order",
    "auftrage": "order", "rechnung": "invoice", "rechnungen": "invoice", "lieferant": "supplier", "lieferanten": "supplier",
    "mitarbeiter": "employee", "abteilung": "department", "abteilungen": "department", "adresse": "address", "adressen": "address",
    "laender": "country", "konten": "account", "zahlung": "payment", "zahlungen": "payment", "produkte": "product", "kategorien": "category",
    "filiale": "store", "filialen": "store", "waehrung": "currency", "wahrung": "currency", "waehrungen": "currency", "vertrag": "contract",
    "vertraege": "contract", "vertrage": "contract", "firma": "company", "firmen": "company", "personen": "person", "standort": "location",
    "standorte": "location",
}
_PREFIX = re.compile(r"^([a-z]{1,4})_(?=.)")
_LINE_LIKE = {"line", "lineno", "linenumber", "linenr", "linenum", "position", "pos", "seq", "sequence", "seqno",
              "itemno", "rowno", "rownumber", "rad", "radnr", "radnummer", "zeile", "zeilennr", "zeilennummer", "posnr", "positionsnr"}
# E2E1: a key column named with nothing but one of these says no table's name, so the same bare name in another table is that
# table's own number, not a reference (Business Central's SALES_HEADER.NO is not a G_L_ACCOUNT.NO). cross_links.GENERIC, plus id.
_BARE_KEYS = {"id", "no", "nr", "key", "number", "num", "nummer"}
# FIX6: the names a database or an ERP system gives a table's own row number (Dolibarr's rowid, Dynamics AX's RecId). Every
# table counts from its own start, so equal numbers in two tables say nothing, as with a bare `id`: never a link by name.
_ROW_NUMBERS = {"rowid", "rowno", "rownum", "rownr", "rownumber", "recid", "recno", "recnum", "pk", "autoid", "autonumber"}
# These name a row too, but can be one value wherever the row stands (ServiceNow's sys_id in incident and in task) or a real
# reference in a column that is no key (uid in posts). Two keys named so, in whole numbers, are asked about, never linked.
_ROW_IDS = {"oid", "uid", "sysid", "systemid", "objectid", "hsobjectid", "recordid", "entryid"}
PACK_RULE = "SAP pack"
# Not in RULES: the rule tables a plan renders (data dictionary, docs) list it only when a pack was used, so answers on
# schemas without pack tables stay as they were. One rule for every pack: the pack's name is on plan.pack and the note.
PACK_RULES = {PACK_RULE: "keys and relationships of tables a knowledge pack describes (fabric_backend/packs/sap/: VBAK, VBAP, LIKP, "
                         "VBRK…; packs/younium_salesforce/ since round n78), recognised with or without a prefix; each "
                         "relationship names its pack and public source; name rules add nothing between two such tables"}
_CLIENT = ("MANDT", "RCLNT")
# CK1: a company column, the number series a document number is unique within: Infor M3's CONO, Dynamics 365 Finance and
# Operations' DATAAREAID (from general knowledge, not read from either system). Only K6 and R6 read it (propose.py), and
# only from the rows: one that leads the table, is never NULL and repeats (fewer distinct values than rows) is part of a
# key from the rows as the client column is. A company column unique alone is not taken this way: that table is the
# company table itself (M3's CMNCMP), keyed by it alone. Never read by a name rule, so a plan without rows is unchanged.
_COMPANY = ("CONO", "DATAAREAID")
# MLD: the rule of a link between two schemas a person accepted (cross_links.py, docs/MULTI-SOURCE.md). Not in RULES, as
# PACK_RULES: the rule tables a plan renders stay as they were; the texts that name a link's rule look it up here too.
CROSS_RULES = {"X3": "a link between two schemas accepted in the review, its values counted in the target's key (95 % or more "
                     "found, the key unique)",
               # MLE: the same, found by a weaker name (the R3, R4 or R5 shape across two schemas) and held to 10 or more values
               "X4": "a link between two schemas by a weaker name (a synonym, a role, an abbreviation, a code word or a composite "
                     "key), accepted in the review, its values counted in the target's key (95 % or more found, 10 or more "
                     "values, the key unique)"}


def rule_label(rule: str, pack=None) -> str:
    """The rule as a person reads it (n79). A plan's relationships and keys carry PACK_RULE ("SAP pack") for every pack,
    and the MCP answers keep that value in their `rule` fields; where the rule is written for a person (the /check map
    and findings, the data dictionary, the Power BI README, the data contracts) a pack other than SAP is named by its own
    rule label, "Younium + Salesforce pack". `pack` is plan.pack (or the pack's name); SAP and every other rule read as
    before."""
    if rule == PACK_RULE and isinstance(pack, dict) and pack.get("also"):    # SWALL1: several packs in the plan
        return " / ".join(dict.fromkeys(rule_label(rule, n) for n in (pack["pack"], *pack["also"])))
    name = pack.get("pack") if isinstance(pack, dict) else pack
    if rule != PACK_RULE or not name or name == "sap":
        return rule
    from . import sap_pack
    try:
        return sap_pack.load(name)["rule"]
    except KeyError:
        return rule
_HISTORY = re.compile(r"^(start|validfrom|effective)|from$")
_MIN_ABBREVIATION = 4
_DATE_TABLES = ("date", "dates", "calendar")                     # NAMES1: a date table keyed by its column `Date`


def _norm(s: str) -> str:
    return _SPLIT.sub("", s.lower().translate(_TRANSLIT))


def _words(name: str) -> list[str]:
    """`ShipToAddressID` -> [ship, to, address, id]; `manager_staff_id` -> [manager, staff, id]; `Leverantörer` -> [leverantorer]."""
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    return [w for w in _SPLIT.split(s.lower().translate(_TRANSLIT)) if w]


def _canon(words: list[str]) -> str:
    """The words with each one replaced by its synonym-table entry, joined: [kund, nr] -> customernr; [cust] -> customer."""
    return "".join(SYNONYMS.get(w, w) for w in words)


def _own_name(table: str) -> str:
    """MLD: a combined plan's table key without its schema (`crm.customers` -> `customers`): the name rules read the
    table's own name, so K2, R1 and R4 work inside each schema of a plan over several schemas as in a plan over one. A
    table name of a one-schema plan has no dot and comes back unchanged."""
    return table.split(".", 1)[1] if "." in table else table


def _without_shared(name: str) -> str:
    """NAMES1: the table's own name without the schema-wide leading word plan() found (`bronze_customers` -> `customers`
    while the plan's shared prefix is `bronze`); unchanged outside plan() or when the name does not carry it."""
    shared = _SHARED.get()
    if shared:
        m = _LEAD.match(name.lower())
        if m and m.group(1) == shared:
            return name[m.end():]
    return name


def _content_words(table: str) -> list[str]:
    """The words of a table name without a leading kind prefix: dim_customer -> [customer], tbl_orders -> [orders]; and
    without the schema's shared leading word (NAMES1): bronze_customers -> [customers] in a plan where every table is bronze_."""
    w = _words(_without_shared(_own_name(table)))
    return w[1:] if len(w) > 1 and w[0] in TABLE_PREFIXES else w


def shared_prefix(schema: Schema) -> str:
    """NAMES1: the leading word (before a separator) that every table name of the schema carries, or all but one from four
    tables up: `bronze` in bronze_customers, bronze_orders, bronze_products; `saleslt` in saleslt_Customer…. Not when the
    schema has fewer than three tables, the word is a kind prefix (dim_, tbl_ are read anyway), or the word is itself
    what a table of the schema holds (`order` next to `orders`: order_lines then belongs to that table). "" otherwise."""
    from . import multi_schema
    names = [t.name for t in schema]
    if len(names) < 3 or multi_schema.is_multi(schema.schema):
        return ""
    lead: dict[str, int] = {}
    for n in names:
        m = _LEAD.match(n.lower())
        if m:
            lead[m.group(1)] = lead.get(m.group(1), 0) + 1
    if not lead:
        return ""
    word, count = max(sorted(lead.items()), key=lambda x: x[1])
    if count < (len(names) - 1 if len(names) >= 4 else len(names)) or word in TABLE_PREFIXES:
        return ""
    forms = _singulars(word)
    if any(_singulars(_norm(n)) & forms for n in names):              # a table named `order(s)`: the word is its name
        return ""
    return word


def _singulars(name: str) -> set[str]:
    n = name.lower()
    out = {n}
    for plural, singular in _IRREGULAR.items():
        if n.endswith(plural) and (len(n) == len(plural) or not n[-len(plural) - 1].isalpha()) or n == plural:
            out.add(n[: -len(plural)] + singular)
    if n.endswith("ies"):
        out.add(n[:-3] + "y")
    if n.endswith("sses") or n.endswith("xes") or n.endswith("ches") or n.endswith("shes"):
        out.add(n[:-2])
    if n.endswith("s") and not n.endswith("ss"):
        out.add(n[:-1])
    return out


def _bases(table: str) -> set[str]:
    """The normalised names a key or reference may use for `table`: its singular forms, the same without a
    trailing `header` (SalesOrderHeader is keyed by SalesOrderID and referenced as SalesOrderID), and the same
    without a leading kind prefix (dim_customer answers to customer)."""
    table = _own_name(table)
    out = {_norm(x) for x in _singulars(table)}
    for n in {table.lower(), _without_shared(table).lower()}:      # NAMES1: saleslt_SalesOrderHeader answers to salesorder
        for h in _HEADER:
            for sep in ("_", ""):
                if n.endswith(sep + h) and len(n) > len(h) + len(sep):
                    out |= {_norm(x) for x in _singulars(n[: -len(h) - len(sep)])}
    content = _content_words(table)
    if content != _words(table):
        out |= {_norm(x) for x in _singulars("".join(content))}
    return {b for b in out if b}


def _canon_bases(table: str) -> set[str]:
    """The bases a key or reference may use for `table` through the synonym table: kunder -> customer, Kunden ->
    customer, dim_kund -> customer. Only the forms the raw bases do not already contain."""
    words = _content_words(table)
    canon = _canon(words)
    raw = _bases(table)
    out = {_norm(x) for x in _singulars(canon)} if canon != "".join(words) else set()
    for h in _HEADER:                                               # orderheader -> order, through the synonym too
        if len(words) > 1 and words[-1] == h:
            c = _canon(words[:-1])
            if c != "".join(words[:-1]):
                out |= {_norm(x) for x in _singulars(c)}
    return {b for b in out if b and b not in raw}


def _key_candidates(table: str, synonyms: bool = False) -> set[str]:
    c = {"id", "no", "nr"} if not synonyms else set()      # a bare No / Nr is the key of its table, as in many ERP exports
    for b in (_canon_bases(table) if synonyms else _bases(table)):
        c.update(b + suf for suf in _SUFFIXES)
        c.update(b + "s" + suf for suf in ("nr", "nummer"))   # the Swedish genitive: Leverantorsnr in Leverantor
    return c


def _ref_candidates(target: str, synonyms: bool = False) -> set[str]:
    c = set()
    for b in (_canon_bases(target) if synonyms else _bases(target)):
        c.update(b + suf for suf in _SUFFIXES)
        c.update(b + "s" + suf for suf in ("nr", "nummer"))
    return c


def _plain_match(n: str, target: str) -> bool:
    """NAMES1: whether the normalised column name `n` answers to `target` without the schema's shared leading word."""
    token = _SHARED.set("")
    try:
        return n in _ref_candidates(target)
    finally:
        _SHARED.reset(token)


def _canon_column(col: str) -> str:
    """The column name with its words passed through the synonym table: KundNr -> customernr, Kunde_ID -> customerid,
    cust_key -> customerkey. Equal to the plain normalised name when no word is in the table."""
    return _canon(_words(col))


def _table_prefix(t: Table) -> str:
    """`n_` when every column of NATION is N_…: a prefix shared by all columns is not part of the name. Round TB3:
    `vbak~` when columns are the table's own TABLE~FIELD (`VBAK~VBELN` in VBAK; prefixed_names), so every name rule
    reads them as their field; a foreign `KNA1~NAME1` is not stripped."""
    if any("~" in c for c in t.column_names):
        from .prefixed_names import own_field, split
        own = next((c for c in t.column_names if own_field(t.name, c)), None)
        if own:
            return split(own)[0].lower() + "~"
    if len(t.columns) < 2:
        return ""
    found = set()
    for c in t.column_names:
        m = _PREFIX.match(c.lower())
        if not m:
            return ""
        found.add(m.group(1))
    return found.pop() if len(found) == 1 else ""


def _strip_prefix(col: str, prefix: str) -> str:
    if prefix.endswith("~"):                                   # TB3: the table's own TABLE~FIELD
        return col[len(prefix):] if col.lower().startswith(prefix) else col
    return col[len(prefix) + 1:] if prefix and col.lower().startswith(prefix + "_") else col


def _bare(t: Table, prefix: str) -> dict[str, str]:
    """column name -> normalised name without the table-wide prefix."""
    return {c: _norm(_strip_prefix(c, prefix)) for c in t.column_names}


def _stem(col: str) -> tuple[list[str], str]:
    """Words before the reference suffix, and the suffix: `ShipToAddressID` -> ([ship, to, address], "id"),
    `custkey` -> ([cust], "key"); ([], "") when the column carries no such suffix."""
    words = _words(col)
    if not words:
        return [], ""
    if words[-1] in _SUFFIXES:
        return words[:-1], words[-1]
    m = _SUFFIX_RE.match(words[-1])
    if m and m.group(1):
        return words[:-1] + [m.group(1)], m.group(2)
    return [], ""


def _first_word(table: str) -> str:
    w = _words(_without_shared(_own_name(table)))
    return w[0] if w else ""


def _abbreviates(stem: str, table: str) -> bool:
    """`cust` abbreviates `customer` (the first word of the table's name): a proper prefix of at least four letters,
    or an entry of the synonym table that names the table's first word (`ord` -> order, `emp` -> employee)."""
    first = _first_word(table)
    if len(stem) >= _MIN_ABBREVIATION and len(stem) < len(first) and first.startswith(stem):
        return True
    canon = SYNONYMS.get(stem)
    return bool(canon) and canon != stem and canon in _singulars(first) | {_canon([first])}


def _starts_with(table: str, other: str) -> bool:
    """`transactionline` starts with `transaction`, `customer_orders` with `customers`: the table is named after the other."""
    return any(a != b and a.startswith(b) for a in _bases(table) for b in _bases(other))


def _names_its_own_table(stem: list[str], table: str, targets: list[str]) -> str:
    """LINKR1: whether R4's weak name (a role before a table's name, or an abbreviation) fits the column's own table as
    well as `targets`, the other tables it fits. A table is never its own target, and leaving it out before counting made
    one of two fits look like the only one: `transaction.tranid` was read as a reference to `transactionline`. Answers
      ""           it does not, or the own table is named after a target (`customer_orders.cust_id` is the customer)
      "own"        every target is named after the own table: `tranid` in transaction is the document's own number
      "ambiguous"  neither: `prod_id` in products next to producers"""
    if len(stem) == 1:
        if not _abbreviates(stem[0], table) or any(_starts_with(table, b) for b in targets):
            return ""
        return "own" if all(_starts_with(b, table) for b in targets) else "ambiguous"
    mine = _bases(table) | _canon_bases(table)
    for words in (stem, [SYNONYMS.get(w, w) for w in stem]):
        ends = {"".join(words[i:]) for i in range(1, len(words))}
        longest = max((e for e in ends if any(e in _bases(b) | _canon_bases(b) for b in targets)), key=len, default="")
        if longest:
            return "ambiguous" if longest in mine else ""
    return ""


def infer_keys(schema: Schema, keys: dict[str, list[str]] | None = None, notes: list[dict] | None = None,
               pack_keys: dict[str, list[str]] | None = None) -> dict[str, tuple[list[str], str]]:
    keys = {k.lower(): v for k, v in (keys or {}).items()}
    out: dict[str, tuple[list[str], str]] = {}
    index: NameIndex | None = None                                         # HARDEN1: every table's names, read once
    for t in schema:
        if t.name.lower() in keys:
            out[t.name] = ([t.col(c) for c in keys[t.name.lower()]], "K1")
        elif t.keys:
            out[t.name] = (list(t.keys), "K0")
        elif pack_keys and t.name in pack_keys:
            out[t.name] = (list(pack_keys[t.name]), PACK_RULE)
        else:
            prefix = _table_prefix(t)
            bare = _bare(t, prefix)
            cands = _key_candidates(t.name)
            hits = [c for c in t.column_names if bare[c] in cands]
            if not hits:                                                   # LINK1: <table>_number, only when no other K2 name is there
                numbered = {b + "number" for b in _bases(t.name)}
                hits = [c for c in t.column_names if bare[c] in numbered]
            if not hits and "".join(_content_words(t.name)) in _DATE_TABLES:   # NAMES1: Date in dimension_date, of a date type
                hits = [c.name for c in t.columns if c.name in bare and bare[c.name] == "date" and _family(c.data_type) == "date"]
            # prefer the most specific name: <table>_id over id
            hits.sort(key=lambda c: (bare[c] == "id", len(c)))
            via = ""
            if not hits:                                                   # the synonym table: KundNr in kunder, cust_id in dim_customer
                syn = _key_candidates(t.name, synonyms=True) | cands
                hits = [c for c in t.column_names if _canon_column(_strip_prefix(c, prefix)) in syn and bare[c] != "id"]
                hits.sort(key=len)
                via = "synonym"
            if not hits:                                                   # abbreviation: cust_key in customer
                index = index or NameIndex(o.name for o in schema)
                lined = any(_line_like(_strip_prefix(c, prefix)) for c in t.column_names)
                for c in t.column_names:
                    stem, suf = _stem(_strip_prefix(c, prefix))
                    # ps_partkey in PARTSUPP names PART, another table: a reference, not an abbreviated key
                    if suf and len(stem) == 1 and _abbreviates(stem[0], t.name) and not index.names_another(stem[0], t.name):
                        # NR1: ordernr in orderrader, next to a line number (radnr), where orderhuvud starts with the same
                        # word: the order the line belongs to, not the line's key (K5 makes that ordernr + radnr)
                        if lined and any(o != t.name for o in index.abbreviated(stem[0])[:2]):
                            continue
                        hits.append(c)
                hits.sort(key=len)
                via = "abbreviation"
            if not hits:                                                   # LINK1: SalesTerritory keyed by TerritoryID
                hits = _last_word_key(t, index, bare)
            if hits:
                out[t.name] = ([hits[0]], "K2")
                if via == "synonym" and notes is not None:
                    notes.append({"table": t.name, "column": hits[0], "rule": "K2", "via": _synonym_words(t.name, hits[0])})
    return out


def _last_word_key(t: Table, index: NameIndex, bare: dict[str, str]) -> list[str]:
    """K2, last word (round LINK1): a table whose name has two or more words and no column named after the whole name,
    keyed by a column named after its last word with a key suffix (`SalesTerritory.TerritoryID`). Only when no table of
    the schema is named after that last word (a `territories` table would own `TerritoryID`), when the words before it
    name no table (`order_items.item_id` is the item, not the line), when that column is not a line number
    (`order_lines.line_no`), and when exactly one column fits."""
    words = _content_words(_without_shared(_own_name(t.name)))
    if len(words) < 2:
        return []
    last = {_norm(x) for x in _singulars(words[-1])}
    head = {_norm(x) for x in _singulars("".join(words[:-1]))} | {_norm(x) for w in words[:-1] for x in _singulars(w)}
    if any(index.names_another(w, t.name, synonyms=False) for w in last | head):
        return []
    hits = [c for c in t.column_names if any(bare[c] == b + suf for b in last for suf in ("id", "key", "code", "no", "nr"))]
    if any(_line_like(c) for c in hits):                  # order_lines.line_no numbers the lines of an order: K5's, not a key
        return []
    return hits if len(hits) == 1 else []


def _synonym_words(*names: str) -> str:
    """Which entries of the synonym table a match rested on: `kunder -> customer, kund -> customer`."""
    used = []
    for name in names:
        for w in _content_words(name):
            if w in SYNONYMS and SYNONYMS[w] != w and f"{w} -> {SYNONYMS[w]}" not in used:
                used.append(f"{w} -> {SYNONYMS[w]}")
    return ", ".join(used)


_TN_KEY_SUFFIXES = _SUFFIXES + ("number",)     # R4 table name (LINK1): the target's key is <table> plus one of these (CustomerNo, CustomerID)
_TN_COLUMN_SUFFIXES = ("number",)               # R4 table name: the column is the table's name alone, or the name plus one of these
_UNKNOWN_TYPES = ("", "unknown")                # a columns list without types: R4's table-name shape cannot compare them
_TN_FAMILIES = {
    "number": {"int", "integer", "bigint", "smallint", "tinyint", "int64", "int32", "int16", "long", "short", "byte",
               "decimal", "numeric", "number", "float", "real", "double", "float64", "float32"},
    "text": {"varchar", "nvarchar", "char", "nchar", "string", "text", "ntext", "str", "character", "varchar2", "nvarchar2", "object"},
    "guid": {"uniqueidentifier", "uuid", "guid"},
}


def _type_known(data_type: str | None) -> bool:
    return (data_type or "").strip().lower() not in _UNKNOWN_TYPES


def _tn_family(data_type: str | None) -> str:
    """The kind of value R4's table-name shape compares: number, text or guid; a type outside these (a date, an alias
    type such as AdventureWorks' `OrderNumber`) is its own kind, so it never matches by accident."""
    t = (data_type or "").strip().lower().split("(")[0].strip()
    return next((f for f, names in _TN_FAMILIES.items() if t in names), "other:" + t)


def _tn_forms(n: str) -> set[str]:
    """What a column names when it is a table's name alone (`Customer`, `customers`) or that name plus `number`
    (`CustomerNumber`): the singular forms of that name, normalised. Empty for a bare suffix (`number`)."""
    out = {n}
    for suf in _TN_COLUMN_SUFFIXES:
        if n.endswith(suf) and len(n) > len(suf):
            out.add(n[: -len(suf)])
    return {_norm(x) for f in out for x in _singulars(f) if x}


def _tn_targets(t: Table, c: str, n: str, by_table_name: dict[str, list[str]], types: dict[str, dict[str, str]],
                single_key: dict[str, str]) -> list[str]:
    """R4, table name (round LINK1): the tables a column is named after without a reference suffix (`invoices.Customer`
    -> customers keyed by CustomerNo), when the column's type and the key's type are of the same kind (number, text,
    guid). Another kind, a date or an alias type is not linked: `Customers.Region` (text, the region's name) does not
    point at Region keyed by RegionID (int). A type that is not known (a columns list without types) is not compared.
    A column named after a word of its own table's name describes that table (`Account.AccountNumber`,
    `Z_CUST_ACCOUNTS.ACCOUNT_NUMBER`) and points at nothing."""
    own = {_norm(x) for w in _words(_own_name(t.name)) for x in _singulars(w)} | _bases(t.name)
    if _tn_forms(n) & own:                       # Account.AccountNumber, Z_CUST_ACCOUNTS.ACCOUNT_NUMBER: the table's own number
        return []
    named = dict.fromkeys(b for f in _tn_forms(n) for b in by_table_name.get(f, []) if b != t.name)
    mine = types[t.name].get(c, "")
    out = []
    for b in named:
        theirs = types[b].get(single_key[b], "")
        if not (_type_known(mine) and _type_known(theirs)) or (_tn_family(mine) == _tn_family(theirs) and not _tn_family(mine).startswith("other:")):
            out.append(b)
    return out


def infer_relationships(schema: Schema, keys: dict[str, tuple[list[str], str]],
                        confirmed: list[dict] | None = None, notes: list[dict] | None = None,
                        pack: list[dict] | None = None, pack_tables: set[str] | None = None) -> tuple[list[Relationship], list[dict]]:
    """confirmed: [{"source": "orders", "source_cols": ["customer_id"], "target": "customers",
    "target_cols": ["customer_id"]}] — applied as-is, before inference, and never contradicted."""
    rels: list[Relationship] = []
    ambiguous: list[dict] = []
    seen: set[tuple] = set()

    def add(r: Relationship) -> None:
        if r.key in seen:
            return
        seen.add(r.key)
        rels.append(r)

    names = {t.name.lower(): t for t in schema}
    pinned: set[tuple[str, str]] = set()                                  # (table, column) a confirmed entry already links
    for c in confirmed or []:
        src, tgt = names.get(str(c["source"]).lower()), names.get(str(c["target"]).lower())
        scols = [src.col(str(x)) if src else x for x in c["source_cols"]]  # the schema's own spelling, as check_input accepts any case
        tcols = [tgt.col(str(x)) if tgt else x for x in (c.get("target_cols") or c["source_cols"])]
        add(Relationship(src.name if src else c["source"], scols, tgt.name if tgt else c["target"], tcols,
                         "confirmed", field_name=c.get("field_name") or "", reverse_name=c.get("reverse_name") or ""))
        if src and len(scols) == 1:
            pinned.add((src.name, scols[0]))
    pack_tables = pack_tables or set()
    said = {(x.source, tuple(c.lower() for c in x.source_cols)) for x in rels if x.rule == "confirmed"}
    for r in pack or []:                                                  # SAP pack: after confirmed, before the name rules
        rel = Relationship(r["source"], list(r["source_cols"]), r["target"], list(r["target_cols"]), PACK_RULE, note=r.get("note", ""))
        if (r["source"], tuple(c.lower() for c in r["source_cols"])) in said:
            continue
        add(rel)
        pinned.update((r["source"], c) for c in r["source_cols"] if c.split("~")[-1].upper() not in _CLIENT)

    prefixes = {t.name: _table_prefix(t) for t in schema}
    bares = {t.name: _bare(t, prefixes[t.name]) for t in schema}
    single_key: dict[str, str] = {t: k[0] for t, (k, _) in keys.items() if len(k) == 1}
    from . import multi_schema
    across = multi_schema.is_multi(schema.schema)                         # MLA: several schemas in one plan
    by_ref_name: dict[str, list[str]] = {}
    by_key_name: dict[str, list[str]] = {}                                # R2 index: normalised key column -> tables
    by_syn_ref: dict[str, list[str]] = {}                                 # the same two indexes through the synonym table
    by_syn_key: dict[str, list[str]] = {}
    index = NameIndex(single_key)                                         # HARDEN1: the keyed tables' names, read once
    key_suffix: dict[str, str] = {}
    by_table_name: dict[str, list[str]] = {}                              # R4 table name: a table's own name -> tables keyed by <name><suffix>
    for t, k in single_key.items():
        for cand in _ref_candidates(t):
            by_ref_name.setdefault(cand, []).append(t)
        for cand in _ref_candidates(t, synonyms=True):
            by_syn_ref.setdefault(cand, []).append(t)
        by_key_name.setdefault(bares.get(t, {}).get(k, _norm(k)), []).append(t)
        by_syn_key.setdefault(_canon_column(_strip_prefix(k, prefixes.get(t, ""))), []).append(t)
        key_suffix[t] = _stem(_strip_prefix(k, prefixes.get(t, "")))[1]
        kb = bares.get(t, {}).get(k, _norm(k))                            # R4 table-name index (LINK1)
        if any(kb == b + suf for b in index.bases(t) for suf in _TN_KEY_SUFFIXES):
            for b in index.bases(t):
                by_table_name.setdefault(b, []).append(t)
    types: dict[str, dict[str, str]] = {}                                 # a table's column -> its type (the first of a name)
    for t in schema:
        types[t.name] = {}
        for x in t.columns:
            types[t.name].setdefault(x.name, x.data_type)
    composite: dict[str, list[tuple[int, str, list[str], list[str]]]] = {}   # R3: by the key column fewest composite keys have
    wide = [(i, b, bk, [bares[b].get(k, _norm(k)) for k in bk]) for i, (b, (bk, _)) in enumerate(keys.items()) if len(bk) > 1]
    often = Counter(w for *_, wanted in wide for w in set(wanted))
    for entry in wide:
        composite.setdefault(min(entry[3], key=lambda w: often[w]), []).append(entry)

    for t in schema:
        own_key = set(x.lower() for x in keys.get(t.name, ([], ""))[0])
        bare = bares[t.name]
        for cols, target, tcols in t.foreign_keys:                     # R0
            if target in schema and not (len(cols) == 1 and (t.name, cols[0]) in pinned):
                add(Relationship(t.name, cols, target, tcols, "R0"))
        in_pack = t.name in pack_tables
        for c in t.column_names:
            if (c.lower() in own_key and len(own_key) == 1) or (t.name, c) in pinned:  # confirmed: never inferred again or ambiguous
                continue
            n = bare[c]
            via = ""
            weak: list[str] = []                                          # the words of a role or an abbreviation R4 matched on
            targets = [b for b in by_ref_name.get(n, []) if b != t.name]  # R1
            rule = "R1"
            own_number = n in _BARE_KEYS or n in _ROW_NUMBERS             # E2E1: a bare `No`; FIX6: a `rowid`
            if not targets and not own_number:                            # R2; such a name is every table's own number
                targets = [b for b in by_key_name.get(n, []) if b != t.name]
                rule = "R2"
            if not targets and n != "id":                                 # R4 (a): the R1 and R2 shapes through the synonym table
                cn = _canon_column(_strip_prefix(c, prefixes[t.name]))
                targets = [b for b in by_syn_ref.get(cn, []) + by_ref_name.get(cn, []) if b != t.name]
                if not targets and not own_number:                        # E2E1: as R2, a bare `No` names no table
                    targets = [b for b in by_syn_key.get(cn, []) if b != t.name]
                rule = "R4"
                if targets:
                    via = "synonym"
                    stem, suf = _stem(_strip_prefix(c, prefixes[t.name]))
                    if suf and len(stem) == 1:                           # prod_id with both products and producers: still ambiguous
                        have = set(targets)
                        targets += [b for b in index.abbreviated(stem[0]) if b != t.name and b not in have]
            if not targets:                                               # R4: role before the name, or abbreviation
                stem, suf = _stem(_strip_prefix(c, prefixes[t.name]))
                if suf:
                    cstem = [SYNONYMS.get(w, w) for w in stem]
                    targets = [b for b in index.role_targets(stem) if b != t.name] or [b for b in index.role_targets(cstem) if b != t.name]
                    if not targets and len(stem) == 1:
                        targets = [b for b in index.abbreviated(stem[0]) if b != t.name]
                    # the weakest rule does not cross suffixes: `WWI Order ID` is not a reference to a table keyed by `Order Key`
                    targets = [b for b in targets if not key_suffix.get(b) or key_suffix[b] == suf or {key_suffix[b], suf} <= {"id", "key", "sk"} and key_suffix[b] == suf]
                    rule = "R4"
                    weak = stem
                    if targets and cstem != stem:
                        via = "synonym"
            if not targets and n != "id":                                 # R4 (c), LINK1: named after the table, no suffix
                targets = _tn_targets(t, c, n, by_table_name, types, single_key)
                rule = "R4"
                if targets:
                    via = "table name"
            if in_pack:                                                   # between two pack tables the pack has said it all
                targets = [b for b in targets if b not in pack_tables]
            if across:                                                    # MLA: a combined plan links by name only inside a schema
                targets = [b for b in targets if multi_schema.same_part(schema.schema, t.name, b)]
            if weak and targets:                                          # LINKR1: the name fits the column's own table too
                fits = _names_its_own_table(weak, t.name, targets)
                if fits:
                    if fits == "ambiguous":
                        ambiguous.append({"table": t.name, "column": c, "candidates": [t.name] + targets, "rule": rule})
                    continue
            if len(targets) > 1:                                         # two tables answer to the name: the one whose key carries
                suf = _stem(_strip_prefix(c, prefixes[t.name]))[1]       # the column's suffix wins (customer_sk -> dim_customer, not customers)
                narrowed = [b for b in targets if key_suffix.get(b) == suf]
                if len(narrowed) == 1:
                    targets = narrowed
            if len(targets) > 1:
                ambiguous.append({"table": t.name, "column": c, "candidates": targets, "rule": rule})
                continue
            if targets:
                b = targets[0]
                r = Relationship(t.name, [c], b, [single_key[b]], rule)
                if rule in ("R1", "R4") and _SHARED.get() and _without_shared(_own_name(b)) != _own_name(b) and not _plain_match(n, b):
                    r.note = f"the shared leading word {_SHARED.get()}_ read as not part of {b}'s name (NAMES1)"
                if via == "synonym":
                    r.note = "through the synonym table: " + (_synonym_words(c, b) or "a translated or abbreviated name")
                    if notes is not None:
                        notes.append({"table": t.name, "column": c, "target": b, "rule": rule, "via": _synonym_words(c, b)})
                if via == "table name":                                  # LINK1: say what the link rests on, and what it does not
                    mine = types[t.name].get(c, "")
                    r.note = (f"named after {b} without a key suffix, and {b} is keyed by {single_key[b]}"
                              + (", the same kind of type" if _type_known(mine) else "; the types are not known, so not compared")
                              + ": by name only until the rows are counted (validate_plan)")
                add(r)
        mine = {v: k for k, v in bare.items()}
        for _, b, bk, wanted in sorted(e for w in mine for e in composite.get(w, ())):   # R3, in the order of the keys
            if b == t.name or (in_pack and b in pack_tables):
                continue
            if across and not multi_schema.same_part(schema.schema, t.name, b):
                continue
            if all(w in mine for w in wanted) and set(x.lower() for x in bk) != own_key:
                add(Relationship(t.name, [mine[w] for w in wanted], b, list(bk), "R3"))

    _name_fields(rels, prefixes)
    return rels, ambiguous


_CODE_WORDS = ("code", "no", "key")                     # R5: the suffixes of a code column and the bare keys it points at
_ROLE_END = ("id", "by", "key", "no", "code", "nr")     # R5: the last word of a role name (ship_to_id, created_by)
R5_MIN_DISTINCT = 2


def _family(data_type: str) -> str:
    t = (data_type or "").lower()
    return "number" if any(w in t for w in ("int", "decimal", "double", "float", "numeric", "real", "number", "money")) else \
           "date" if "date" in t or "time" in t else "text"


def _r5_candidates(schema: Schema, keys: dict[str, tuple[list[str], str]], linked: set[tuple[str, str]],
                   pack_tables: set[str]) -> list[dict]:
    """Columns R0–R4 left unlinked that R5 could link, each with every table that answers to its name:
    {"source", "column", "kind": "code"|"role", "targets": [(table, key column, needs_key)]}."""
    from .graphs import ROLE_WORDS                                    # lazily: graphs imports this module
    from . import budget
    from . import multi_schema
    single = {t: k[0] for t, (k, _) in keys.items() if len(k) == 1}
    index = NameIndex(b.name for b in schema)                         # HARDEN1: the tables' names, read once
    by_name = {b.name: b for b in schema}
    prefixes = {b: _table_prefix(x) for b, x in by_name.items()}
    persons: dict[int, list[tuple[str, str]]] = {}                    # a role's nouns -> the keyed tables named after one
    bwords = {b: set(_content_words(b)) | {w for x in _singulars(b) for w in _words(x)} for b in single}
    bare_named: dict[tuple[str, str], list[str]] = {}                 # (table, suffix) -> its columns named by the suffix alone
    if multi_schema.is_multi(schema.schema):                          # MLA: R5 never links across two schemas
        def apart(a: str, b: str) -> bool:
            return not multi_schema.same_part(schema.schema, a, b)
    else:
        def apart(a: str, b: str) -> bool:
            return False
    out = []
    for t in schema:
        if budget.expired():                                          # n226: the scan stops with the call's time
            break
        prefix = _table_prefix(t)
        own = {c.lower() for c in keys.get(t.name, ([], ""))[0]}
        for c in t.column_names:
            if c.lower() in own or (t.name, c.lower()) in linked:
                continue
            words = _words(_strip_prefix(c, prefix))
            if len(words) > 2 and words[-1] == "c" and c.lower().endswith("__c"):
                words = words[:-1]                                    # Salesforce's custom-field suffix
            found: list[tuple[str, str, bool]] = []
            kind = ""
            if len(words) >= 2 and words[-1] in _CODE_WORDS:          # <stem>_code / _no / _key
                suf, stem = words[-1], words[:-1]
                for b in index.answering("".join(stem[k:]) for k in range(len(stem))):
                    if b == t.name or (t.name in pack_tables and b in pack_tables) or apart(t.name, b):
                        continue
                    keyed = {_norm(x) + suf for x in index.bases(b)} | {suf}
                    if b in single:
                        if _norm(_strip_prefix(single[b], prefixes[b])) in keyed:
                            found.append((b, single[b], False))
                    elif b not in keys:
                        if (b, suf) not in bare_named:
                            bare_named[(b, suf)] = [x for x in by_name[b].column_names if _norm(_strip_prefix(x, prefixes[b])) == suf]
                        if len(bare_named[(b, suf)]) == 1:
                            found.append((b, bare_named[(b, suf)][0], True))
                kind = "code"
            if not found and len(words) >= 2 and words[-1] in _ROLE_END:  # role name: ship_to_id, created_by
                for i, (roles, nouns, _why) in enumerate(ROLE_WORDS):
                    if not set(words[:-1]) & roles:
                        continue
                    if i not in persons:
                        persons[i] = [(b, k) for b, k in single.items() if bwords[b] & nouns]
                    for b, k in persons[i]:
                        if b == t.name or (t.name in pack_tables and b in pack_tables) or apart(t.name, b):
                            continue
                        found.append((b, k, False))
                    kind = "role"
                    break
            if found:
                out.append({"source": t.name, "column": c, "kind": kind, "targets": found})
    return out


def _r5_check(schema: Schema, execute, source: str, column: str, target: str, key: str, needs_key: bool,
              sample: int | None = None, budget: list[int] | None = None) -> tuple[bool, str]:
    """Count in the rows whether source.column can point at target.key: (supported, what was counted). `sample`: only
    the first so many distinct values of the column are compared (one query either way). `budget`: a one-element list
    with the counting queries still allowed; each query takes one, and at zero the candidate is not counted."""
    from . import evidence
    from .dialects import of as dialect_of
    s, b = schema[source], schema[target]
    types = {x.name: x.data_type for x in s.columns}, {x.name: x.data_type for x in b.columns}
    fa, fb = _family(types[0][column]), _family(types[1][key])
    if fa != fb:
        return False, f"{source}.{column} is {fa}, {target}.{key} is {fb}"
    from . import budget as _time
    dialect = dialect_of(execute)
    need = 2 if needs_key else 1
    if _time.expired():                                            # n226: the call's time budget, before any query
        return False, _time.NOT_CHECKED
    if budget is not None and budget[0] < need:
        return False, R5_NOT_COUNTED
    if budget is not None:
        budget[0] -= need
    try:
        if needs_key:
            row = (list(execute(evidence.key_sql(schema.schema, target, [key], dialect))) or [{}])[0]
            n, nulls, d = (evidence._int(row.get(x)) for x in ("n", "nulls", "distinct_keys"))
            if not n or nulls or d != n:
                return False, f"{target}.{key} is not unique and non-NULL in the rows ({n} rows, {d} distinct, {nulls} NULL), so it is no key"
        row = (list(execute(evidence.inclusion_sql(schema.schema, source, column, target, key, dialect, sample))) or [{}])[0]
    except Exception as e:                                         # noqa: BLE001 - a candidate the rows could not answer stays a proposal
        if isinstance(e, _time.TimeUp) or _time.expired():
            return False, _time.NOT_CHECKED
        return False, count_failed(e)
    with_value, matched, distinct = (evidence._int(row.get(x)) for x in ("with_value", "matched", "distinct_values"))
    what = f"of the first {sample} distinct values of {source}.{column}" if sample and distinct >= sample else f"value(s) of {source}.{column}"
    if not with_value:
        return False, f"{source}.{column} has no values to compare"
    if matched != with_value:
        return False, f"{with_value - matched} of {with_value} {what} are not in {target}.{key}"
    if distinct < R5_MIN_DISTINCT:
        return False, f"{source}.{column} has {distinct} distinct value: too few to tell"
    return True, (f"{with_value} of {with_value} {what} are in {target}.{key}, same type family ({fa})"
                  + (" (a sample: validate_plan counts every row)" if sample and distinct >= sample else ""))


R5_NOT_COUNTED = "not counted: the counting queries allowed in this call were used up; validate_plan or suggest_relationships confirm it"
R5_COUNT_FAILED = "not counted: the counting query could not run"


def count_failed(e: BaseException) -> str:
    """n172: a counting query that failed (after the connection's own retries, platforms/fabric.py): said plainly, so
    the candidate reads as not counted, never as unsupported by the rows."""
    from .errors import transient
    why = "the connection to the SQL endpoint dropped" if transient(e) else f"{type(e).__name__}"
    detail = " ".join(str(e).split())[:200]
    return (f"{R5_COUNT_FAILED} ({why}{': ' + detail if detail and transient(e) else ''}); it is neither confirmed nor "
            "rejected: plan again to count it")


def not_counted(reason: str) -> str | None:
    """n172: why a candidate was not counted: "failed" (the query could not run), "budget" (no queries left), or None."""
    if reason.startswith(R5_COUNT_FAILED):
        return "failed"
    if reason == R5_NOT_COUNTED:
        return "budget"
    if reason == "not checked (time)":                             # n226: budget.NOT_CHECKED
        return "time"
    return None


def infer_from_rows(schema: Schema, keys: dict[str, tuple[list[str], str]], rels: list[Relationship], ambiguous: list[dict],
                    execute, pack_tables: set[str] | None = None, sample: int | None = None, max_queries: int | None = None,
                    counted: dict | None = None) -> tuple[list[Relationship], dict[str, tuple[list[str], str]], list[dict]]:
    """R5: the code and role columns R0–R4 left unlinked, checked against the rows. Returns the relationships the rows
    support, the keys R5 gave keyless targets, and the proposals with their reasons (plan.proposed). `sample` and
    `max_queries` bound the work for a tool that plans in one call (plan_backend): the first `sample` distinct values of
    a column, one counting query per candidate target, at most `max_queries` of them; what is left over is proposed.
    `counted`, a dict, receives the numbers (candidates, queries, not_counted)."""
    linked = {(r.source, c.lower()) for r in rels for c in r.source_cols} | {(a["table"], a["column"].lower()) for a in ambiguous}
    new_rels: list[Relationship] = []
    new_keys: dict[str, tuple[list[str], str]] = {}
    proposed: list[dict] = []
    budget = [int(max_queries)] if max_queries is not None else None
    from . import budget as _time
    cands = _r5_candidates(schema, keys, linked, pack_tables or set())
    scan_cut = _time.expired()                                      # n226: the scan itself stopped with the call's time
    n_budget = failed = timed = 0
    for cand in cands:
        src, col = cand["source"], cand["column"]
        results = [(b, k, nk) + _r5_check(schema, execute, src, col, b, k, nk, sample, budget) for b, k, nk in cand["targets"]]
        n_budget += sum(1 for r in results if r[4] == R5_NOT_COUNTED)
        failed += sum(1 for r in results if r[4].startswith(R5_COUNT_FAILED))
        timed += sum(1 for r in results if r[4] == _time.NOT_CHECKED)
        ok = [r for r in results if r[3]]
        if len(ok) == 1:
            b, k, nk, _, why = ok[0]
            if nk:
                new_keys[b] = ([k], "R5")
            new_rels.append(Relationship(src, [col], b, [k], "R5", note=f"R5 ({cand['kind']} column), counted in the rows: {why}"))
            continue
        for b, k, nk, supported, why in results:
            reason = why if not supported else f"the rows fit {len(ok)} tables ({', '.join(r[0] for r in ok)}); which one is for a person to say"
            entry = {"source": src, "source_cols": [col], "target": b, "target_cols": [k], "rule": "R5", "kind": cand["kind"],
                     "reason": reason, "confirmed": {"source": src, "source_cols": [col], "target": b, "target_cols": [k]}}
            if not supported and not_counted(why):                  # n172: not counted is not "the rows did not support it"
                entry["not_counted"] = not_counted(why)
            proposed.append(entry)
    if counted is not None:
        counted.update({"rule": "R5", "candidates": len(cands), "queries": (int(max_queries) - budget[0]) if budget is not None else
                        sum(2 if nk else 1 for c in cands for _, _, nk in c["targets"]), "not_counted": n_budget})
        if failed:
            counted["failed"] = failed
        if timed or scan_cut:                                       # n226: said, never passed off as "nothing found"
            counted["not_checked_time"] = timed
            if scan_cut:
                counted["scan"] = "the search for code and role columns stopped when the call's time budget ran out"
    return new_rels, new_keys, proposed


def _line_like(col: str) -> bool:
    """`line_no`, `LineNumber`, `position`, `order_line`, `item_seq`: the last word (or two) names a line number."""
    w = _words(col)
    return bool(w) and (w[-1] in _LINE_LIKE or "".join(w[-2:]) in _LINE_LIKE)


def composite_keys(schema: Schema, keys: dict[str, tuple[list[str], str]],
                   rels: list[Relationship]) -> dict[str, tuple[list[str], str]]:
    """K5 and K4 for the tables still without a key, from the single-column references already inferred or confirmed."""
    out: dict[str, tuple[list[str], str]] = {}
    single: dict[str, list[Relationship]] = {}                              # HARDEN1: each table's references, read once
    for r in rels:
        if len(r.source_cols) == 1:
            single.setdefault(r.source, []).append(r)
    named: Counter | None = None                                            # a column's name -> how many tables have it
    for t in schema:
        if t.name in keys:
            continue
        prefix = _table_prefix(t)
        bare = _bare(t, prefix)
        refs = single.get(t.name)
        if not refs:
            continue
        ref_cols = {r.source_cols[0] for r in refs}
        lines = [c for c in t.column_names if c not in ref_cols and _line_like(_strip_prefix(c, prefix))]
        if lines:                                                                                          # K5
            stem = _first_word(t.name).rstrip("s")
            header = [r for r in refs if _first_word(r.target).rstrip("s").startswith(stem)
                      or stem.startswith(_first_word(r.target).rstrip("s"))]
            ref = min(header or refs, key=lambda r: t.column_names.index(r.source_cols[0]))
            out[t.name] = ([ref.source_cols[0], lines[0]], "K5")
            continue
        if any(_HISTORY.search(bare[c]) for c in t.column_names):
            continue
        leading = []
        for c in t.column_names:                                                                           # K4
            if c in ref_cols:
                leading.append(c)
            else:
                break
        if len(leading) >= 2:
            named = named or Counter(v for o in schema for v in set(_bare(o, _table_prefix(o)).values()))
            if not _referenced_by_name(t, set(bare.values()), named):
                out[t.name] = (leading, "K4")
    return out


def _referenced_by_name(t: Table, own: set[str], named: Counter) -> bool:
    """LINK1: another table has a column named after this one with a reference suffix (`Store.SalesPersonID` for
    SalesPerson): the table is a thing others point at by one column, not a junction, so K4 does not key it by two."""
    return any(named[v] > (v in own) for v in _ref_candidates(t.name) if v in named)


_REF_SUFFIX = re.compile(r"(_?(id|key|code|nr|no))$", re.I)


def _role(r: Relationship, prefix: str = "") -> str:
    """The name a single-column reference gives its target: `ship_to_id` -> `ship_to`, `manager_id` -> `manager`,
    `origin_airport_id` -> `origin_airport`. Empty when the column is just the target's own name (`customer_id` ->
    customers, `o_custkey` -> customer), or composite."""
    if len(r.source_cols) != 1:
        return ""
    col = _strip_prefix(r.source_cols[0], prefix)
    stem = _REF_SUFFIX.sub("", col).strip("_")
    if not stem or _norm(stem) in _bases(r.target) | {_norm(r.target)} or _abbreviates(_norm(stem), r.target):
        return ""
    return stem


def _name_fields(rels: list[Relationship], prefixes: dict[str, str] | None = None) -> None:
    """GraphQL field names: `customer` on orders, `orders` on customers. A column that names a role rather than the
    target (`ship_to_id` -> addresses) gives the field that role's name. Names given in `confirmed` are kept.
    Any remaining clash on the same table is disambiguated by column."""
    prefixes = prefixes or {}
    for r in rels:
        role = _role(r, prefixes.get(r.source, ""))
        if not r.field_name:
            r.field_name = _gql(role or sorted(_singulars(r.target), key=len)[0])
        if not r.reverse_name:
            r.reverse_name = _gql(f"{r.source}_as_{role}" if role else r.source)
    for attr, owner in (("field_name", "source"), ("reverse_name", "target")):
        counts = Counter((getattr(r, owner), getattr(r, attr)) for r in rels)
        for r in rels:
            if counts[(getattr(r, owner), getattr(r, attr))] > 1 and r.rule != "confirmed":
                tilde = prefixes.get(r.source, "") if prefixes.get(r.source, "").endswith("~") else ""
                cols = [_strip_prefix(c, tilde) for c in r.source_cols]    # TB3: VBELN, not VBAK~VBELN (n_ prefixes stay)
                setattr(r, attr, _gql(f"{getattr(r, attr)}_by_{'_'.join(cols)}"))


RESERVED_FIELDS = {"items", "edges", "nodes", "pageinfo", "endcursor", "hasnextpage"}


def _gql(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]", "_", s).lower()
    s = s if not s[:1].isdigit() else "_" + s
    # "items" as a relationship field collides with the GraphQL connection's own `items` list (500 in Fabric)
    return s + "_lines" if s in RESERVED_FIELDS else s


class PlanInputError(ValueError):
    """`keys=` or `confirmed=` names a table or column that is not in the schema (or an entry is malformed)."""


def check_input(schema: Schema, keys: dict[str, list[str]] | None, confirmed: list[dict] | None) -> None:
    """Every table and column the caller names must exist, so a typo is reported here and never reaches Fabric
    as a definition that refers to a column that is not there."""
    tables = {t.name.lower(): t for t in schema}
    problems: list[str] = []
    for name, cols in (keys or {}).items():
        t = tables.get(str(name).lower())
        if t is None:
            problems.append(f"keys: table {name!r} is not in the schema")
        elif not cols:
            problems.append(f"keys: table {name!r} has an empty column list")
        else:
            problems += [f"keys: column {c!r} is not in table {name!r}" for c in cols if not t.has(str(c))]
    for i, c in enumerate(confirmed or []):
        if not isinstance(c, dict) or not c.get("source") or not c.get("target") or not c.get("source_cols"):
            problems.append(f"confirmed[{i}]: each entry needs source, source_cols and target")
            continue
        problems += [f"confirmed[{i}]: {k} {shown(c[k])!r} holds a control character" for k in ("field_name", "reverse_name")   # HARDEN1
                     if refused(c.get(k) or "")]
        for side, cols in (("source", c["source_cols"]), ("target", c.get("target_cols") or c["source_cols"])):
            t = tables.get(str(c[side]).lower())
            if t is None:
                problems.append(f"confirmed[{i}]: {side} table {c[side]!r} is not in the schema")
            else:
                problems += [f"confirmed[{i}]: column {col!r} is not in table {c[side]!r}" for col in cols if not t.has(str(col))]
    if problems:
        raise PlanInputError("; ".join(problems))


def exact_names(schema: Schema, keys: dict[str, list[str]] | None, confirmed: list[dict] | None):
    """n175: keys and confirmed with every table and column spelled as the metadata spells it ("Orders" given, "orders"
    in the lakehouse), so no query or definition carries a name the case-sensitive SQL endpoint would not find. Call
    after check_input: every name is known."""
    tables = {t.name.lower(): t for t in schema}

    def col(t, c):
        return t.col(str(c)) if t is not None and t.has(str(c)) else c

    def tab(name):
        t = tables.get(str(name).lower())
        return (t.name if t is not None else name), t
    k = None
    if keys is not None:
        k = {}
        for name, cols in keys.items():
            n, t = tab(name)
            k[n] = [col(t, c) for c in cols]
    c2 = None
    if confirmed is not None:
        c2 = []
        for c in confirmed:
            (sn, st), (tn, tt) = tab(c["source"]), tab(c["target"])
            e = {**c, "source": sn, "target": tn, "source_cols": [col(st, x) for x in c["source_cols"]]}
            if c.get("target_cols"):
                e["target_cols"] = [col(tt, x) for x in c["target_cols"]]
            c2.append(e)
    return k, c2


def check_tables(schema: Schema, tables: list[str] | None) -> None:
    """A `tables=` filter must name tables that exist; a filter that matches nothing would build an empty API."""
    if tables is None:
        return
    known = {t.name.lower() for t in schema}
    missing = [str(t) for t in tables if str(t).lower() not in known]
    if missing:
        raise PlanInputError("tables: not in the schema: " + ", ".join(repr(m) for m in missing))
    if not tables:
        raise PlanInputError("tables: the list is empty; omit it to take every table")


def _pack(schema: Schema, keys: dict[str, list[str]] | None) -> tuple[dict | None, dict[str, list[str]], list[dict], set[str]]:
    """What the knowledge packs recognise in the schema: (summary for plan.pack, keys, relationships, tables)."""
    from . import multi_schema, packs_together, propose, sap_pack
    if multi_schema.is_multi(schema.schema):       # SM5 (G4): each schema of a combined plan gets its own pack
        return multi_schema.packs(schema, keys, _pack)
    gated = packs_together.gated_matches(schema)   # SWALL1: [] unless a pack behind a switch recognises tables here
    only = {"names": packs_together.ungated_packs()} if gated else {}
    m = sap_pack.match_any(schema, **only)         # SAP, or Younium + Salesforce (round n78); see match_any for when a pack counts
    # F2: tables the SAP pack does not know by name but whose first columns are a pack table's key (propose.signature_aliases).
    # The pack then matches over the same tables under their pack names; a match that recognises no more tables is dropped.
    by_signature, unresolved = propose.signature_aliases(schema) if (m is None or m.pack == "sap") else ({}, {})
    if by_signature:
        m2 = sap_pack.match_any(propose.with_aliases(schema, by_signature), **only)
        if m2 is not None and m2.pack == "sap" and len(m2.tables) > (len(m.tables) if m else 0):
            m = propose.unalias_match(m2, {v: k for k, v in by_signature.items()})
        else:
            by_signature = {}
    if gated:                                      # SWALL1: read beside the schema's own pack, not instead of it
        return packs_together.merged([_pack_parts(x, by_signature if x is m else {}, unresolved if x is m else {})
                                      for x in packs_together.matches(m, gated)])
    if m is None:
        return None, {}, [], set()
    return _pack_parts(m, by_signature, unresolved)


def _pack_parts(m, by_signature: dict, unresolved: dict) -> tuple[dict, dict[str, list[str]], list[dict], set[str]]:
    """One pack's match as _pack answers it: (summary for plan.pack, keys, relationships, tables)."""
    from . import sap_pack
    p = sap_pack.load(m.pack)
    rels = []
    for r in m.relationships:
        why = "; ".join(x for x in (r.get("condition", ""), "source: " + "; ".join(p["sources"][i]["title"].split(":")[0] for i in r["sources"])) if x)
        rels.append({**r, "note": f"{m.pack} pack ({r['module']}): {why}"})
    summary = {"pack": m.pack, "rule": PACK_RULE, "tables": dict(m.tables), "status": "documented, not verified against data",
               "not_applied": m.not_applied, "missing_tables": m.missing_tables, "missing_columns": m.missing_columns,
               "client_dropped": m.client_dropped, "variant_hint": m.variant_hint,
               "amounts": sap_pack.amounts(m),
               "sources": sorted({i for r in m.relationships for i in r["sources"]} | {i for n in m.tables.values() for i in p["tables"][n]["sources"]}),
               "traps": [{"id": t["id"], "title": t["title"]} for t in p["traps"]]}
    if m.lit_by:                                   # DV1: ordinary-word Dataverse tables, counted by Link to Fabric landing evidence
        summary["lit_by"] = dict(m.lit_by)
    if by_signature:
        summary["by_signature"] = {t: {"pack_table": n, "why": f"after the client column its first columns are the key of {n} "
                                                              f"({', '.join(c for c in p['tables'][n]['key'] if c not in sap_pack.CLIENT_COLUMNS)}) "
                                                              "and it has more of the columns the pack documents for it than any other pack table"}
                                   for t, n in by_signature.items() if t in m.tables}
    if unresolved and m.pack == "sap":
        summary["signature_unresolved"] = unresolved
    # FIX7: the last set is where the pack alone decides; a pack with name_rules leaves what it does not settle to the name rules
    return summary, m.keys, rels, set() if p.get("name_rules") else set(m.tables)


def plan(schema: Schema, keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None, packs: bool = True,
         execute=None, sample: int | None = None, max_queries: int | None = None, profile: bool = False,
         profile_queries: int | None = None, declared=None) -> Plan:
    """The plan (see _plan). NAMES1: a leading word shared by the schema's table names (shared_prefix) is read as not part
    of a table's name for the duration of this plan, and reported on plan.name_prefix; a schema without one plans as before."""
    word = shared_prefix(schema)
    token = _SHARED.set(word)
    try:
        out = _plan(schema, keys, confirmed, packs, execute, sample, max_queries, profile, profile_queries, declared)
    finally:
        _SHARED.reset(token)
    if word:
        out.name_prefix = {"prefix": word + "_", "tables": [t.name for t in schema if _LEAD.match(t.name.lower()) and _LEAD.match(t.name.lower()).group(1) == word],
                           "why": f"every table name (or all but one) starts with {word}_, so the name rules read customers in "
                                  f"{word}_customers; a relationship that rests on it says so in its note"}
    return out


def _typed_where(schema: Schema, r: dict) -> list[dict]:
    """E2E1: a pack relationship's filters in the column's own type. A pack names every spelling an export writes (Business
    Central's line Type is 2, or 'Item' as text); a whole-number column compared with 'Item' stops a T-SQL statement
    (the text is converted to a number, which has the higher precedence), so there only the numbers are kept."""
    out = []
    for w in r.get("where") or []:
        t = schema.tables.get(r["source"] if w["side"] == "source" else r["target"])
        kind = next((str(c.data_type).lower() for c in t.columns if c.name == w["column"]), "") if t else ""
        whole = [int(v) for v in w.get("in", []) if str(v).lstrip("-").isdigit()]
        out.append({**w, "in": whole} if whole and re.match(r"(big|small|tiny)?int|long|short|byte$", kind) else w)
    return out


def _plan(schema: Schema, keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None, packs: bool = True,
          execute=None, sample: int | None = None, max_queries: int | None = None, profile: bool = False,
          profile_queries: int | None = None, declared=None) -> Plan:
    """packs=False plans by the name rules alone, as before the knowledge packs (for comparison). With `execute` (a
    read-only query callable over the same tables) R5 also counts code and role columns in the rows; without it the
    plan is exactly the plan by names. `sample` and `max_queries` bound R5 for a tool that plans in one call
    (plan_backend: the first `sample` distinct values of a column, at most `max_queries` counting queries); the
    candidates left over are in plan.proposed, and plan.counted says what was counted. `declared` reads the rows of
    declared metadata in the schema (round SR2: the SAP Data Dictionary tables, ddic.py) when `execute` is not given;
    False never reads them. A schema without DD03L gets exactly the plan it got before."""
    reader = execute if declared is None else declared              # SR2: the SAP Data Dictionary, when it has landed
    if packs and reader not in (None, False):
        from . import ddic, sap_terms
        terms = sap_terms.present(schema)                           # SR4: SAP's texts and customizing
        if ddic.present(schema) or terms:
            p = (ddic.plan(schema, reader, keys=keys, confirmed=confirmed, execute=execute, sample=sample,
                           max_queries=max_queries, profile=profile, profile_queries=profile_queries)[0] if ddic.present(schema) else
                 plan(schema, keys, confirmed, packs, execute, sample, max_queries, profile, profile_queries, declared=False))
            if terms:
                p.sap_terms = sap_terms.check(p, schema, reader)
            return p
    check_input(schema, keys, confirmed)
    keys, confirmed = exact_names(schema, keys, confirmed)          # n175: the metadata's spelling before any query
    summary, pack_keys, pack_rels, pack_tables = _pack(schema, keys) if packs else (None, {}, [], set())
    plain = lambda r: r.get("kind", "key") == "key" and not r.get("where")
    special = [r for r in pack_rels if not plain(r)]                  # not plain key joins: plan.extended, never plan.relationships
    pack_rels = [r for r in pack_rels if plain(r)]
    notes: list[dict] = []
    k = infer_keys(schema, keys, notes, pack_keys)
    from . import guid_keys                         # GUID2: GUID keys and references, only with KRUSGRAPH_GUID2 on
    guid_report = None
    if guid_keys.enabled():
        k, guid_report = guid_keys.keys(schema, k)
    # a pack relationship whose target has another key now (K0/K1 given by the caller) is left to the name rules
    pack_rels = [r for r in pack_rels if [c.lower() for c in k.get(r["target"], ([], ""))[0]] == [c.lower() for c in r["target_cols"]]
                 or k.get(r["target"], ([], ""))[1] == PACK_RULE]
    rel_notes: list[dict] = []
    rels, amb = infer_relationships(schema, k, confirmed, rel_notes, pack_rels, pack_tables)
    extra = composite_keys(schema, k, rels)
    if extra:                                   # K4/K5 keys can be R3 targets: run the relationships once more
        k.update(extra)
        rel_notes = []
        rels, amb = infer_relationships(schema, k, confirmed, rel_notes, pack_rels, pack_tables)
    from . import link_check                        # E2E2: a role before a key's name, only with KRUSGRAPH_LINK_CHECK on
    if link_check.on() and (more := link_check.links(schema, k, rels, amb, pack_tables)):
        rels += more
        _name_fields(rels, {t.name: _table_prefix(t) for t in schema})
    guid_extended: list = []
    if guid_report is not None:                     # GUID2: R1 GUID, after the name rules have linked their columns
        rels, amb, guid_extended = guid_keys.links(schema, k, rels, amb, guid_report)
    from . import combined_keys                     # FIX1: a silver table's own combined key columns, read back
    k, rels, combined_read = combined_keys.read(schema, k, rels)
    proposed: list[dict] = []
    counted: dict | None = None
    prof = None
    if execute is not None and profile:         # F2 (propose.py): count the keys in this call; K6 where no name gives a key
        from . import propose
        prof = propose.Profile(schema, execute, sample, profile_queries, pack_tables)
        prof.count_keys(k, rels, ("K2", "K4", "K5", PACK_RULE))
        # K6 keys are not given to the name rules: a link into such a table is made by R6 below, from the rows, so a
        # key the rows gave never turns a same-named column elsewhere into a link by name alone
        k6 = prof.keys_from_rows(k)
        gave_way = {t for t in k6 if t in k}    # a key by name the rows refuted: links by name into it go with it
        k.update(k6)
        if gave_way:
            rels = [r for r in rels if r.target not in gave_way or r.rule in ("R0", "confirmed")]
        # E2E2: a key the rows gave is no reference, as a key by name is none
        rels, not_links = link_check.own_key(schema, rels, k6, prof)
    if execute is not None:                     # R5: code and role columns, only where the rows support them
        counted = {"sample": int(sample) if sample else None, "max_queries": int(max_queries) if max_queries is not None else None}
        r5, r5_keys, proposed = infer_from_rows(schema, k, rels, amb, execute, pack_tables, sample, max_queries, counted)
        if r5:
            k.update(r5_keys)
            rels += r5
            _name_fields(rels, {t.name: _table_prefix(t) for t in schema})
    if prof is not None:                        # F2: R6, links from the rows; then the keys R5 and R6 point at are counted too
        r6, proposed6, decided, replaced = prof.links_from_rows(k, rels, amb, proposed)
        if r6:
            rels = [r for r in rels if r.key not in replaced] + r6
            amb = [a for a in amb if (a["table"], a["column"].lower()) not in decided]
            _name_fields(rels, {t.name: _table_prefix(t) for t in schema})
        proposed += proposed6
        proposed += not_links
        if link_check.on():                     # E2E2: a link by name with none of its values in the target
            rels, none_found = link_check.contradicted(schema, rels, prof)
            proposed += none_found
            if (more := link_check.into_counted_keys(schema, k, rels, amb, pack_tables, k6, prof)):
                rels += more
                _name_fields(rels, {t.name: _table_prefix(t) for t in schema})
    # an extended relationship stands while the target's key is still the pack's: a caller's own key says otherwise
    extended = [ExtendedRelationship(r["source"], list(r["source_cols"]), r["target"], list(r["target_cols"]), PACK_RULE,
                                     note=r.get("note", ""), kind=r.get("kind", "key"), valid_on=r.get("valid_on"),
                                     cardinality=r.get("cardinality", "many-to-one"), where=_typed_where(schema, r))
                for r in special if k.get(r["target"], ([], ""))[1] == PACK_RULE]
    extended += guid_extended
    out = Plan(schema, k, rels, amb, keyless=[t.name for t in schema if t.name not in k], synonyms=notes + rel_notes, pack=summary,
               extended=extended, proposed=proposed, counted=counted, profile=prof.summary(k) if prof is not None else None,
               combined_read=combined_read)
    if guid_report is not None:                     # GUID2: set only with the switch on, so a plan without it is unchanged
        out.guid_keys = guid_report
    from . import coverage                                          # n226: the call's answer gets this plan's coverage
    coverage.note(out)
    return out


def _m(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", s)


def _type_word(t: Table, c: str) -> str:
    for col in t.columns:
        if col.name == c:
            return re.sub(r"[^a-z0-9]", "", col.data_type.split("(")[0]) or "string"
    return "string"
