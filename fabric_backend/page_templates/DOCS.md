# {{PRODUCT}} docs

**What {{PRODUCT}} does**

See how your tables connect: the rule behind every proposed link, and the row counts once you run the check.

- Checked against your rows: every link shows its basis and the checks you run show their counts.
- Errors before anyone sees them: the total that doubles, keys that are not unique, references with no matching row.
- One checked plan, every starting point: in Fabric, from the plan you reviewed, Krusgraph creates silver and gold notebooks, a pipeline, a semantic model, a report and an ontology (each created live on synthetic data); creating a data agent or a new item for an API for GraphQL is experimental (an existing API was updated in place live), and an App (preview) is built by Krusgraph for Fabric only; the silver and gold tables fill when the pipeline runs. On /check, in your browser, the same plan gives drafts.

[SAP tables: keys with MANDT and the order-to-cash links, each citing a public SAP page](/sap).

**The same plan in every way in.** Krusgraph for Fabric, an item in your workspace, and the MCP server for AI assistants use the same rules, the same plan and the same checks: [Two ways in, one plan](/docs/get-started/two-ways-in-one-plan). The Krusgraph app, a guided chat in the browser, is the third way in: [Three ways in](/ways).

**To start in Fabric:** in your workspace, choose **+ New item → Krusgraph** and pick a lakehouse. The item is in public preview and is there once it has been published to your organisation's tenant: [Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric).

**Try it first: pick what you have**

- **No account and no Fabric.** [The guided demo](/check?example=sample&guide=1) runs on a synthetic shop in your browser, with no sign-in.
- **Your own tables, nothing connected.** On [/check](/check), paste a list of columns (`orders.customer_id`, one per line) or drop CSV or Excel exports. They are read in your browser and are not uploaded. You get the proposed keys and links with the rule behind each.
- **A Microsoft work account and an AI assistant.** [Connect](/docs/get-started/connect) it ([pick your tool](/docs/connect)), then type *start Krusgraph*. Your tables are in a lakehouse, warehouse, SQL database or mirrored database in Fabric; with none yet, type *start Krusgraph with the sample*.
- **Something stopped you.** [First-time errors](/docs/get-started/first-time-errors) has each one with what to do, and who does it.

**Start here: pick your role**

Three short ways into these docs. Read each list in order; each line says what the page gives you.

**Business owner**

1. [Business first](/docs/why/business-first): the business need, and who does what above and under the Fabric hood.
2. [Business value](/docs/why/business-value): the flow from a business question to a number you can check.
3. [The guided demo](/check?example=sample&guide=1): the path on a synthetic shop in your browser, with no account.
4. [What you can ask](/docs/get-started/what-you-can-ask): one example question per tool, in the order a first session goes.
5. [From question to decision](/docs/get-started/from-question-to-decision): one question followed from Claude to Power BI, with the status of each step.

**IT or platform owner**

1. [Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric): how Krusgraph for Fabric (public preview) reaches your tenant, and what your administrator does once.
2. [Permissions in plain words](/docs/krusgraph-for-fabric/permissions-in-plain-words): every call runs as the signed-in person, with that person's own Fabric rights.
3. [What it accesses](/docs/hosting-and-permissions/what-it-accesses): each delegated permission the Entra app asks for, and what uses it.
4. [Network hosts](/docs/krusgraph-for-fabric/network-hosts): the hosts to allow on port 443 when outbound traffic is filtered.
5. [Security and data](/trust): what passes through, what is stored and where, and the gaps named as gaps.
6. [Business continuity and disaster recovery]({{GITHUB}}/blob/main/docs/BCDR.md): the plan for the hosted service, written and not yet rehearsed.

**Data engineer**

1. [The short version](/docs/concepts/the-short-version): from your tables to a checked plan, a dry run, your yes and what was built.
2. [How relationships are inferred](/docs/concepts/how-relationships-are-inferred): the named rules behind every key and link, and what is never guessed.
3. [Review, check, then create](/docs/explore-and-check/review-check-then-create): read the plan, count it against the rows, then create after a dry run.
4. [One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces): the API, views, semantic model, ontology and data agent from one plan.
5. [Keep your review](/docs/explore-and-check/keep-your-review): the plan, your decisions and the checks as one file for your repository.
6. [Tool reference](/docs/reference): each tool, what it reads, returns or changes, and its test status.

{{WHICH_KRUSGRAPH}}

<!-- figure:overview-film -->
<!-- /figure -->

<!-- figure:what-you-can-build -->
**What you can build.** {{CLAIMS_INTRO}}

{{CLAIMS_TABLE}}
<!-- /figure -->

Connect {{PRODUCT}} to Claude to inspect a Fabric schema, review the suggested relationships, check them against your
data and build from the plan. Start with [the connection guide](/start), or try the [guided demo](/check?example=sample&guide=1) and
[the example's map](/check?example=sample#check-map) without an account. [A worked example](/docs/concepts/worked-example) follows the same sample from its seven tables to a dry run, with the code's own numbers. The tool reference explains what each tool reads, returns or changes, and
how far it has been tested.

Where this is going: [a sketch of where Krusgraph is heading](#where-krusgraph-is-heading), with what is true today.

**Data and access**

Planning uses schema metadata. If you ask for data checks, samples or queries, the relevant counts or results pass through {{PRODUCT}} to Claude. Access depends on your Microsoft account and the permissions granted to the connector. [Read how data and access are handled](/privacy).

> {{PRODUCT}} stores no table contents. Names, counts and the sample rows you ask for pass through the service in memory and reach your AI client; the hosted service runs in the EU, and you can run it in your own Azure, so that nothing passes through Kruse Consulting. Either way, your AI client and its AI provider receive the tools’ answers. [Where your data goes](/it#data-goes).

- **How it connects.** {{PRODUCT}} connects {{MCP_CLIENTS}} to Microsoft Fabric through MCP. You sign in with your Microsoft work account, and every call runs with your own Fabric permissions.
- **Nothing is created until you ask.** Planning and checking only read. Creating an API or views is a separate request, and the drafts create nothing.
- **Open source.** Read the code, inspect the inference rules or host {{PRODUCT}} yourself. The source is available under the MIT licence on [GitHub]({{GITHUB}}).

## Why {{PRODUCT}}

**{{PRODUCT}} does not save rows from your tables; what it does keep, such as a usage record per tool call without table or column names, is listed on [the IT page](/it#stored).** It reads your lakehouse, warehouse or SQL database where it is (warehouses and SQL
databases are experimental). Plans come from table and column metadata
and the bounded counts of rule R5 (below), checks run as counting queries in Fabric, and the samples and query results you ask for pass through to your MCP
client without being kept. What it creates is created in Fabric.

**Why not just Microsoft's tools?** {{PRODUCT}} works beside them: [the comparison on /choose](/choose#why-not-microsoft)
says, for the Fabric API for GraphQL by hand, the GraphQL and Fabric MCP servers, Power BI's automatic relationships and
dbt tests, what each does and what {{PRODUCT}} adds. Security, data and what is in place: [Security and data](/trust).

**Rules you can check, not guesses.** Keys and relationships come from documented rules ([K0–K5,
R0–R4](#how-relationships-are-inferred)) and, for SAP tables, a pack built from public SAP documentation (a draft). Every
key and relationship shows the rule or source behind it. Columns that could mean more than one thing are reported, not
guessed.

**Checked against the data.** `validate_plan` counts, per key, the rows, the empty key values and the distinct values,
and, per relationship, the references with no matching row, over the whole table, for up to `max_items` keys and
relationships per call (default {{VALIDATE_MAX_ITEMS}}); its summary says when it checked fewer than the plan has. By
default (`detail="summary"`) the answer is the verdict line, the totals checked, passed and failed, and every check that
failed or could not be counted in full, with its counts and rule; passing checks appear as a count, and the answer says
how many it left out. `detail="full"` lists every check with its counts. It is
a separate step: run it before you create anything, because `create_backend` does not run it for you. `plan_backend`
counts less on its own: its rule R5 reads the first {{R5_SAMPLE}} distinct values of a code or role column the names left
unlinked, with at most {{R5_MAX_QUERIES}} counting queries per call, and the answer's `counted_in_rows` says how many
candidates it counted and how many were left for `validate_plan` or `suggest_relationships`.

**One reviewed plan, several Fabric items.** The same plan drafts the API for GraphQL, a Power BI semantic model, a
Fabric IQ ontology, views, a data agent and silver notebooks, so they agree on how the tables relate.
{{CREATE_API_PLAIN}}; {{EXPERIMENTAL_BUILDS}}.

**Your Microsoft account and permissions.** On the hosted service you sign in with your work account, and {{PRODUCT}}
acts with delegated permissions as you, so it sees only what your Fabric permissions allow. An app built on the API
has its own identity and access settings; see [App access](#app-access) before you publish one.

**Drafts first.** Every creating tool answers with what it would create until you pass `dry_run=false`; use
`plan_backend`, `validate_plan` and, for an existing API, `plan_drift` before `create_backend` writes.

**Open source.** MIT-licensed. Use the hosted service or run it yourself ([locally](/local), or in your own Azure
subscription with `deploy/krusgraph.sh`).

**What we believe.** [Why {{PRODUCT}}](/docs/why): the reason we make it, on one page.

**In eight points.** [Why choose {{PRODUCT}}](/docs/why-krusgraph): one line each, with the page that backs it.

**When {{PRODUCT}} is not the right tool:** if your data isn't in Fabric yet, if you're building a transactional app
that needs its own database, or if you need row-level security defined in the API itself. Fabric's API for GraphQL has
no row-level security of its own; it applies what the source enforces for the identity that queries it (see
[App access](#app-access)), and {{PRODUCT}} does not create security policies.

## Why {{PRODUCT}}

<!-- figure:why-film -->
<!-- /figure -->

<!-- figure:why-hero -->
**We believe data work should start with what's true, not with what someone guessed.**
<!-- /figure -->

<!-- figure:why-problem -->
Most data projects begin with a guess. Someone looks at the tables, assumes how they fit together, and builds. The report looks right. The totals look right. Until someone notices an order counted twice, or a link that points at nothing. By then it is built on, shared and trusted.

We think that is the wrong order.

So we do it the other way around.
<!-- /figure -->

<!-- figure:why-commitments -->
- **We count before we build.** Every key and every link is checked against your rows.
- **We show our work.** Every rule, every number, every reason.
- **We say so when we don't know.** What the rows can't prove, we hand to you instead of guessing.
- **You decide.** Nothing is created or changed without your yes, and nothing is deleted.
- **We check what we built.** Read back from Fabric, compared with the plan, counted again.
<!-- /figure -->

<!-- figure:why-beliefs -->
We believe people should spend their time deciding, not double-checking.

We believe trust is earned with numbers, not promises.
<!-- /figure -->

<!-- figure:why-engineering -->
**What we believe about data engineering**

**When you know what's true, you can build what you actually need.**

Most data platforms aren't built on what the data is. They're built on what someone thought it was. So we believe in a different order:

- **Counting over assuming.** A key is a key when the rows say so.
- **Evidence over confidence.** Every link comes with the rule that found it and the count that proves it.
- **"I don't know" over a good guess.** What the rows can't prove goes to a person, not into the model.
- **People decide, tools prepare.** The tool does the counting; you make the call.
- **A dry run over an apology.** See what will be built before anything is built.
- **Checking what was built over hoping it works.** Read it back, compare it, count it again.
- **Open rules over black boxes.** You can read every rule we use.

The things on the right have their place. We just think the things on the left should come first.
<!-- /figure -->

<!-- figure:why-close -->
**Know what's true. Build what you need.**

We just happen to make it for Microsoft Fabric.

**{{PRODUCT}}. Count first.**
<!-- /figure -->

<!-- figure:why-signature -->
Gustav Kruse

Founder, {{PRODUCT}}
<!-- /figure -->

<!-- figure:why-see -->
- [The guided demo](/check?example=sample&guide=1)
- [One shared ontology](/docs/build-from-a-plan/shared-ontology)
- [Connect {{PRODUCT}} to Claude](/start)
<!-- /figure -->

### Why choose {{PRODUCT}}

Eight points, each in one line with the page that backs it. They say what {{PRODUCT}} does today; where a part is a
pilot, experimental or planned, the line says so.

{{WHY_POINTS}}

What these points do not say: nothing here claims a speed, a saving or a price, because none is measured or set; the
numbers that are measured, keys and relationships found, missed and wrong on schemas whose answers are known, are in
[`docs/scores.json`]({{GITHUB}}/blob/main/docs/scores.json), and on [the scores page](/scores) where the server carries
that file. {{PRODUCT}} itself calls no AI model, but your MCP client's model reads its answers, and a
data agent it creates answers with Fabric's own model ([Where it runs](/docs/concepts/where-it-runs)).

### Business value

**A CFO wants a margin figure that holds up in the board meeting. A CEO wants to ask "which customers are we losing
money on?" and get an answer that can be checked.** Neither of those is a technical question. They are business
questions that happen to depend on whether a few hundred tables join the way everyone assumes.

This page is laid out the way Microsoft documents its reference architectures: the picture, the steps in it, the parts,
then where it is useful and what to weigh.

<!-- figure:needs-hourglass -->
Start from what the business needs. On top, ten needs, each with its status:

- Ask in plain words in Microsoft 365 Copilot or a Teams chat, through a Fabric data agent: Microsoft's tool.
- KPIs and reports in Power BI, on a semantic model built from the plan: built.
- Forecasting, a notebook drafted for Fabric Data Science: draft.
- Analysis, such as customer segments (RFM) and ABC/XYZ, and which analyses the data supports: draft.
- Alerts by email or Teams with Fabric Activator, when a number crosses a line: Microsoft's tool. Krusgraph itself never
  sends anything.
- Data to another system through an API for GraphQL on the checked tables: built.
- An app for the team on that API, for example with Lovable: draft.
- Requests to answers, KPI requests matched to the data with what is missing: draft.
- Meaning for agents, a Fabric IQ ontology of the business: built.
- Data products people can find, OneLake catalog entries with the checks behind them: experimental.

In the middle, a thin data layer: Krusgraph works directly on OneLake, reading your tables where they are, with your
own permissions, and writing back into your workspace only what you approve. Below, the
source systems, such as SAP, Monitor ERP, Business Central, Dynamics 365, Salesforce, your CRM, SQL Server, Excel and
files, other ERP systems and REST APIs, landed with Fabric's own tools; Krusgraph setting this up is planned. The thin
layer is the point: the needs above and the systems below keep changing, and the checked plan is what they share.
<!-- /figure -->

#### The business flow

Who does what, from a need to an answer. The business owns the need, the requirement and the decision; Krusgraph does
the checking in between.

<!-- figure:business-flow -->
Three lanes: the business, Krusgraph on OneLake and Microsoft Fabric. Seven steps:

1. **Need.** A question that matters to the business, asked by the person who owns the answer: "Why did margin per
   customer fall in Q3?" You have a question worth answering.
2. **Requirement.** The KPI in plain words: what it means, who owns it and which number it must match, for example
   margin per customer and month, owned by the CFO, matching the ledger. You have a KPI with an owner.
3. **Check against the data.** Krusgraph matches each KPI to tables, as answerable, a trap or missing, and counts the
   keys and links on your rows: the actual delivery date is not loaded yet, and one link would double revenue. You
   have a list of what holds and what is missing. Matching KPI requests to tables is a draft today; counting keys and
   links is built.
4. **Decision.** The owner reads the dry run and says yes to names, gaps and what gets built. You have a decision on
   record.
5. **Build.** The semantic model, report, ontology and data agent are created from the checked plan in your
   workspace. The semantic model, report and ontology are created live on synthetic data; the data agent is
   experimental.
6. **Answers.** In Power BI, Copilot or Teams, each number traced back to its tables and the check behind it. You have
   a number you can defend.
7. **Watch.** A drift monitor notebook re-counts keys and links, so a change shows up before the board meeting does. It is
   created live on synthetic data, with its schedule off until you turn it on. New questions start the next round.
<!-- /figure -->

#### Architecture

<!-- figure:value-flow -->
1. Your tables from SAP, your ERP and your CRM, landed in Fabric by Business Process Solutions, mirroring or your own
   pipelines.
2. Krusgraph makes a checked plan: keys and links proposed by rule and counted on your rows. A person accepts or
   rejects each one, and every link keeps its rule, its count and who said yes.
3. One model of the business is built from that plan: a semantic model and an ontology, created live on synthetic
   data, and a data agent, which is experimental.
4. People ask where they already work: Power BI reports, Microsoft 365 Copilot, agents built in Copilot Studio, and
   Joule through them.
5. The question from the CFO, CIO or CEO, answered with a number and the way back to where it comes from.

The gap Krusgraph fills is between landed tables and the model everyone asks. Krusgraph does not decide what a KPI
means; your finance team does.
<!-- /figure -->

#### Dataflow

The second picture shows everything Krusgraph can build in Fabric from one plan, with each item's status.

<!-- figure:fabric-items -->
1. The tables land in Fabric through tools that are not Krusgraph: Business Process Solutions for SAP, mirroring, a
   designed route from Monitor ERP, or your own pipelines.
2. Krusgraph reads them with your own sign-in and permissions and makes one checked plan: keys and links proposed by
   rule, counted on your rows, each accepted or rejected by a person.
3. From the plan, each after a dry run and your yes: clean data (silver notebook, gold views, pipeline and drift
   monitor, created live on synthetic data; T-SQL views, experimental), meaning (semantic model and ontology, created
   live on synthetic data; catalog entries, experimental) and use (Power BI report and API for GraphQL, created live on
   synthetic data; data agent, experimental; App, preview in Krusgraph for Fabric only).
4. The items are used in Power BI and your own apps. GitHub Copilot in VS Code works as an MCP client of Krusgraph (tried
   8 December 2026). Microsoft 365 Copilot, Copilot in Teams and Copilot Studio are Microsoft's tools, Joule is SAP's and
   Measure Killer is Brunner BI's.

The gaps Krusgraph fills: (A) how the landed tables relate, checked on the rows, before anything is built on them; (B)
one plan for every item, so the model, the ontology and the agent agree on the keys and links; (C) a record of every
decision, the rule, the count and the yes, as a file in your own repository.
<!-- /figure -->

#### Components

- **Microsoft Fabric** holds the tables and the items, in your tenant and on your capacity.
- **Business Process Solutions, mirroring or your own pipelines** land the data. They are not Krusgraph.
- **Krusgraph** works out how the tables relate, counts it on the rows and builds the items you approve
  ([How relationships are inferred](/docs/concepts/how-relationships-are-inferred)).
- **Power BI, Microsoft 365 Copilot, Copilot Studio and Joule** are where people read and ask. They are Microsoft's and
  SAP's products, each as its own documentation describes it.

#### Scenario details

Most of the effort in a KPI is not the formula. It is the joins under it. An order joined to its order lines repeats
the freight on every line, so a three-line order shows its freight three times
([Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled)). A customer number in the CRM
that matches nothing in SAP drops quietly out of a sum. Nobody sees either in the report. They see a number that is a
bit off, and then they stop trusting the next one.

Krusgraph does that part before the report exists: it proposes the keys and links, counts them on your rows, and shows
what would go wrong as a count. A person decides. Everything built afterwards, the model, the ontology, the data
agent, stands on the same decisions, so the report and the assistant's answer are meant to agree.

#### Potential use cases

- **A KPI the CFO can defend.** Gross margin per customer, with each join under it counted on the rows and the record
  of who approved it. For finance and controlling.
- **One customer across SAP and the CRM.** Customers matched across systems and counted, so sales and finance look at
  one list instead of two that do not add up ([Match records across systems](/docs/explore-and-check/match-records-across-systems)).
  For sales and finance.
- **Questions in Copilot that stand on checked data.** A data agent built from the same plan as the reports, so a question
  in an assistant and a figure in a report use the same links. The data agent is experimental, and the route from Copilot
  Studio and Joule is on a page of its own ([Copilot Studio, Joule and
  Krusgraph](/docs/get-started/copilot-studio-joule-and-krusgraph)). For the CIO and the people who ask.
- **From a lakehouse to a data product.** A semantic model, a report, an ontology and the pipeline under them, built
  from one approved plan instead of one item at a time by hand ([One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)).
  For the data team.

The examples are run on synthetic data, and this page claims no saving and no speed.

#### Considerations

- **Where the data stays.** Krusgraph reads with your own sign-in and permissions. The rows stay in your Fabric; the
  checks return counts ([What it accesses](/docs/hosting-and-permissions/what-it-accesses)).
- **Control.** Nothing is created before a dry run and your yes, and no Krusgraph tool deletes an item.
- **Traceability.** Each key and link keeps its rule and its count, and the review can be kept as a file in your own
  repository ([Keep your review](/docs/explore-and-check/keep-your-review)).
- **Capacity.** The checks and the built items run on your Fabric capacity, as any query or notebook does.
- **What it does not do.** Krusgraph does not define your KPIs, does not replace the tools that land the data, and does
  not answer questions itself: Fabric's data agent or your assistant does.

#### Status

- Krusgraph for Fabric is in public preview. The name Krusgraph.Modeler is registered with Microsoft; it is published
  to an organisation's tenant on request ([Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)).
- The statuses in the pictures are those in the [tool table](/docs/reference/tools) on 4 December 2026.

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft or SAP. Microsoft, Microsoft
Fabric, Power BI, Microsoft 365 Copilot and Copilot Studio are trademarks of the Microsoft group of companies. SAP and
Joule are trademarks or registered trademarks of SAP SE in Germany and other countries.*

### Business first

**Start from what the business needs, and let the Fabric work happen under the hood.** A finance controller, a sales
manager or a plant manager should not have to learn lakehouses, keys, joins and semantic models to get a number they
can stand behind. They know the question, what the answer means and what they will do with it. The rest is
mechanics, and mechanics can be done by rules and shown as counts. New to these words? The [Glossary](/docs/reference/glossary) explains them in plain words.

<!-- figure:business-first-helpers -->
Onto finds and maps the tables. Thinker counts every key and link on your rows. Builder builds, always after your yes.
<!-- /figure -->

#### The business need, in short

- **One number everyone trusts.** The margin in the board report, in the sales team's report and in an assistant's
  answer should agree, because they stand on the same checked links.
- **Ask in your own words.** The question comes first, not the table names.
- **See why a number is what it is.** Each figure with the way back to its tables, the rule behind each join and the
  count that checked it.
- **Stay in control.** Nothing is built or changed without a yes from the person who owns the answer.
- **Keep it right as the business changes.** A new region, a new system or a changed field shows up as a difference,
  not as a quietly wrong report.

**What we are working toward:** people who are not technical owning and looking after their own data, and making
decisions on numbers that have been checked. Krusgraph's part is to take the complexity under the Fabric hood off
their hands and to show what it did in plain words. Today a platform owner is still needed for parts of it; this page
says which ([What it takes today](#what-it-takes-today)).

#### In three pictures

The short version, for anyone who is not technical. The detailed sketches follow further down.

<!-- figure:business-first-simple-hood -->
**You ask, say yes and decide. The rest is done for you.** What you do: 1. ask, in your own words ("Which customers
are we losing money on?"); 2. say yes, after reading what will be built and what it stands on, because nothing is
built before your yes; 3. decide, with every number traceable to where it comes from. Done for you under the Fabric
hood, before your yes: find the tables, check every link on your rows, catch the traps that would make a number
wrong. After your yes: build the report, model and data agent, then read them back and compare them with the dry run.
<!-- /figure -->

<!-- figure:business-first-simple-owners -->
**Who does what: you own the answer.** You, the business owner: the question, what each KPI means, yes or no to what
is built, the decision, and asking again when the business changes. Your IT, once: consent to Krusgraph's sign-in, a
workspace on a Fabric capacity, and the data brought into OneLake (Krusgraph bringing it in is planned). Krusgraph:
finds and maps the tables, counts keys and links on the rows, builds after your yes, and re-counts each night when you
turn it on, showing each step in plain words with its rule and its count.
<!-- /figure -->

<!-- figure:business-first-simple-trace -->
**Every number can be followed back.** From the decision to your data, in seven steps: the decision, the number in
the report, the meaning of the KPI, the model, the checked links with their rule and count, the yes kept as a file,
and the rows in your Fabric where the counts were taken.
<!-- /figure -->

#### Above and under the Fabric hood

What the business person sees is three things: a question, a yes and an answer. Under the hood are the table and
column names, the keys, the joins and their traps, the semantic model, the ontology, the notebooks and the calls to
Fabric that build them. Krusgraph does that part by fixed rules, counts it on the rows, and shows the result as a dry
run before anything is built.

<!-- figure:business-first-hood -->
Three lanes: above the hood (the business), under the Fabric hood (Krusgraph) and Microsoft Fabric. Seven steps:

1. **Ask.** Say what you need to know, in your own words: "Which customers are we losing money on?" You have a need
   in plain words.
2. **Find the tables.** Krusgraph reads the table and column names in your lakehouse, with your own sign-in: orders,
   order lines, customers, invoices. Matching a question in plain words to tables is a draft for SAP order-to-cash;
   finding the tables of a source and planning on them is built.
3. **Link and count.** Keys and links proposed by fixed rules and counted on the rows: 0 order lines without an order.
   Built.
4. **Catch the traps.** What would make a number wrong is named before anything is built: freight that repeats on
   every order line, a field that is not loaded, a link that points at nothing. Built for doubled totals and links;
   naming a missing field is a draft.
5. **Say yes.** The owner reads what will be built and what it stands on. Nothing is created before the yes. You have
   a decision on record.
6. **Build and check.** Semantic model, report and data agent built from the checked plan in your workspace, then read
   back and compared with the dry run. Created live on synthetic data; the data agent is experimental.
7. **Decide.** In Power BI, each number comes with the way back to its tables, rules and counts. You have a decision
   on checked numbers.
<!-- /figure -->

#### Who owns what

The business owns the need, the meaning of each KPI and every decision about what is built. The platform owner sets
things up once. Krusgraph does the mechanics in between and shows them.

<!-- figure:business-first-owners -->
Four lanes: the business owner, the platform owner, Krusgraph and Microsoft Fabric. Seven steps:

1. **Set up once.** The platform owner consents to Krusgraph's sign-in for the tenant and gives a workspace on a
   Fabric capacity.
2. **Land the data.** The platform owner brings the source systems into a lakehouse in OneLake with mirroring, a Copy
   job or Business Process Solutions. Krusgraph doing this is planned.
3. **Own the meaning.** The business owner writes what each KPI means, who owns it and which number it must match:
   margin per customer and month, matching the ledger.
4. **Do the mechanics.** Krusgraph plans, counts, drafts and builds, and shows each step in plain words with its rule
   and its count: 6 of 6 keys unique, one link that would double revenue.
5. **Decide what is built.** The business owner says yes or no to each name, each gap and each item, after the dry
   run. Control stays with the business.
6. **Keep it in Fabric.** The semantic model, the ontology and a drift monitor notebook are ordinary items in your
   workspace. The drift monitor re-counts the keys and links once you turn its schedule on; it is created live on
   synthetic data, with the schedule off.
7. **Look after it.** The business owner asks again when the business changes, and the next round begins from the
   same checked plan. The business owns and manages its data.
<!-- /figure -->

#### A decision you can trace

A validated decision is one you can follow back. Read this sketch from the decision down: each step keeps what the
one before it stands on.

<!-- figure:business-first-trace -->
Three lanes: the business, Krusgraph's record and Microsoft Fabric. Seven steps, from the decision to the rows:

1. **The decision.** What the business chose to do, and the number it rested on: review terms with the four customers
   below zero margin.
2. **The number.** The figure in the Power BI report: customer 1042, margin −3.1 %.
3. **The meaning.** The KPI as its owner wrote it, with the number it must match.
4. **The model.** The semantic model measure and the relationships it uses, built from the checked plan.
5. **The links.** Each link with the rule that found it and the count that checked it: rule R1, 0 of 48,210 invoice
   lines without an invoice.
6. **The yes.** Each link and gap accepted or rejected, with its reason, kept as a review file in your own repository
   ([Keep your review](/docs/explore-and-check/keep-your-review)).
7. **The rows.** Your lakehouse tables in OneLake, where the counts were taken. The rows stay in your Fabric; the
   checks return counts.

Following a number back is done today by reading these records; there is no single button for it yet. The examples
use synthetic data.
<!-- /figure -->

#### What it takes today

- **The data in Fabric.** Krusgraph reads tables that have landed in a lakehouse, warehouse or SQL database. Landing
  them is done with Fabric's own tools ([Intent-driven design](/docs/concepts/intent-driven-design#on-the-roadmap)).
- **A one-time setup.** An administrator consents to Krusgraph's sign-in for the tenant. Viewer on the workspace is
  enough to read and plan; Contributor is needed to build
  ([Permissions in plain words](/docs/krusgraph-for-fabric/permissions-in-plain-words)).
- **A place to ask.** The Krusgraph item in Fabric, or an AI assistant that connects to the Krusgraph MCP server, such
  as Claude ([Connect](/docs/get-started/connect)). In an assistant, typing "start" opens a guided path: one step at a
  time, each explained in plain words. Krusgraph for Fabric is in public preview and is published to an organisation's
  tenant on request ([Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)).
- **Someone who owns the answer.** Krusgraph does not decide what a KPI means; the business does.

This page claims no saving and no speed.

#### Automated today, and what is still to come

| The work under the hood | State |
| --- | --- |
| Reading table and column names with your sign-in | Works today |
| Proposing keys and links by rule, and counting them on the rows | Works today |
| Naming doubled totals and links that point at nothing | Works today |
| Matching a KPI in plain words to tables, and naming a missing field | Draft, SAP order-to-cash |
| A dry run, then building after your yes | Works today, created live on synthetic data; the data agent is experimental |
| Reading back what was built and comparing it with the dry run | Works today |
| Re-counting keys and links each night | Drift monitor created live on synthetic data, schedule off by default |
| Bringing data in from the source systems | Planned, designed, no date |
| SAP Joule naming the process and the schemas behind a KPI | Planned, no date |
| Fixing safe changes on its own | Direction ([Vision](/docs/why/vision)) |

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft or SAP. Microsoft, Microsoft
Fabric, OneLake and Power BI are trademarks of the Microsoft group of companies. SAP and Joule are trademarks or
registered trademarks of SAP SE in Germany and other countries.*

### Vision

<!-- figure:vision-films -->
Where {{PRODUCT}} is going, and why, in four short films; the plan in words follows them.

**The vision in four films**

1. Data is a business question: [film](/static/media/krusgraph-vision-business.mp4). A trustworthy answer should not take a team of specialists: you ask, it counts, you decide.
2. A golden record you can prove: [film](/static/media/krusgraph-golden-record.mp4). One customer in a CRM, an ERP and master data, matched on a key and counted, not guessed.
3. Build only what the question needs: [film](/static/media/krusgraph-vision-less-waste.mp4). Start from what is true in the data and the question asked, and build only what that needs.
4. Why we do this: [film](/static/media/krusgraph-vision-purpose.mp4). Tools that show their work, evidence instead of guesses, and data architecture that lasts.

A vision of where {{PRODUCT}} is going. Made with AI. Synthetic data.
<!-- /figure -->

<!-- figure:vision -->
**One place for your Fabric data. Proof at every step.**

Where {{PRODUCT}} is today, and where it is going.

**Available today: Check and create**

- Map how your tables connect
- Count keys and links against the rows (up to 200 per call)
- Create Fabric items when you ask

**Next: Check what comes in**

- See if incoming data matches its source
- Set up Fabric's own tools, with your approval

**Vision: One place for the whole chain**

- From source system to report
- Any source, with the tool you choose

**The goal: nothing gets built on a link nobody counted.**

Next and Vision are direction, not current features.
<!-- /figure -->

A sketch of the app we are drawing toward: [Where Krusgraph is heading](#where-krusgraph-is-heading).

#### Where Krusgraph is heading

**Status: This is a sketch of where we are heading, not what ships today. Today every step is rules; whether Ask, Run and Use get an optional model is being decided. Data stays in your Fabric either way.**

Onto drew it on the whiteboard: one sign-in, one approval, and a sensible default for everything else. Today's path is the five steps of the start card ([Connect](#connect)); this is where that path is going.

<!-- figure:heading-sketch -->
- **Your Fabric tenant** (a dashed line around everything): your data stays here. You sign in with Entra.
- **Your estate:** bronze ✓, silver ✓ (keys 6/6), gold missing, model missing, catalog missing: what you want next to what is there.
- **The mascots suggest:** “You have no gold for orders.” Buttons: Build gold + model, Add a key check, Show why. One tap is a dry run.
- **Plan:** + 4 gold views, + a model on gold, + 12 tests, the rest are defaults. **Approve** turns it into a pull request in Fabric Git.
- **One sign-in + one approval.** Everything else is a default.
- **Behind the scenes:** Find → Ask → Build → Approve → Run → Use → Improve. Gray is rules (Find, Build, Improve), purple is where a model proposes (Ask, Run, Use), amber is you (Approve). Data rows are read only inside Fabric.
<!-- /figure -->

**What each pane does**

- **Your estate** compares what you asked for with what is in your Fabric, layer by layer, and marks what is missing.
- **The mascots suggest** names the next useful step in one line and offers it as a button; a tap shows a dry run and changes nothing.
- **Plan** lists exactly what would be added; nothing is created until you press Approve, and then it arrives as a pull request in Fabric Git.

**Three kinds of helper**

- **Answer:** reads and replies. It writes nothing.
- **Propose:** drafts something, such as a view, a test or a plan. A rule or a person decides whether it is used.
- **Experiment:** tries an idea in a sandbox. A person promotes it, or it stays there.

**What is never a helper.** The compiler, which turns a plan into Fabric items, and the approver are not agents. So the same plan gives the same result every time.

#### Portability: no lock-in to one platform

**Status: direction. Planned, not built yet, no date.**

What you work out with {{PRODUCT}} should not tie you to one platform. The direction: export the ontology and the data
product in open formats, each carrying the rule behind every key and link and the rows that were counted, as a receipt,
and make it possible to share the data with others. It is meant for three readers: someone who wants to be able to
leave Fabric, someone who shares data with another organisation, and someone who wants to avoid lock-in from the start.

**What exists today**

- The plan as an Apache Ossie (incubating) file, and an Ossie file's keys and links counted on your rows. How it
  works, and what we have submitted to the Ossie project: [Ossie and Krusgraph](/docs/build-from-a-plan/ossie-and-krusgraph#what-we-have-submitted).
- `ontology_draft`: the ontology as an OWL file in Turtle (the library also writes RDF/XML).
- A data contract in the Open Data Contract Standard (ODCS), from what `validate_plan` counted: a library function
  ([data contract in the repository](https://github.com/Krusmaster/fabric-backend/blob/main/docs/DATA-CONTRACT.md)).
- `dbt_schema` (dbt sources and tests), `export_item_definitions` (Fabric's Git format) and the API for GraphQL that
  `create_backend` builds.
- A converter for Fabric semantic views to and from Ossie (`contrib/ossie-converters`), written by the team behind {{PRODUCT}}.
  It is submitted as a pull request to [apache/ossie-converters](https://github.com/apache/ossie-converters), approved in review
  and still open.
  [What it does](/docs/build-from-a-plan/ossie-and-krusgraph#what-we-have-submitted).

**What is planned**

- A library with a command line, next to the Ossie export, and no new MCP tools. It writes a data product description
  in the Open Data Product Standard (ODPS) on top of the ODCS contract, and an Ossie ontology with the rule and the
  counted rows as annotations. From that file, Apache Ossie's own converters write OWL, SHACL and LinkML. Everything would
  be a draft and a dry run, the same for the same plan, and tested on the synthetic shop sample.
- Later, and only after a separate decision: exports or shares that are actually created, with the signed-in user's
  own permissions. Until then, the plan is a checklist of the steps, and nothing is shared.

A format that changes upstream changes with it: Ossie is an unreleased draft, so the exports would name the version
they were tested against. {{PRODUCT}} is independent and not affiliated with the Apache Software Foundation.

#### What Krusgraph builds in your Fabric

<!-- figure:heading-sketch-fabric -->
- **Your Fabric tenant** (a dashed line around everything): every item below is built there.
- **Sources:** SAP, Salesforce, Dynamics and more sources, brought in by mirroring or shortcuts.
- **Bronze → Silver → Gold:** bronze is a lakehouse with the raw data, silver is a notebook where the keys are checked, gold is views in a star schema.
- **Data products · domain: Sales:** the cards Customer, Product and Order, each with a key, an owner and a contract; interface arrows lead into Product.
- **What people use:** Semantic model, Ontology, Data agent, Report, GraphQL API.
- **Around it:** Pipeline, dbt tests, Catalog, Domains, Alerts, Fabric Git.
- **Same plan, same items · every change is a PR.**
- **Colours:** coral is raw, amber is refined, purple is a data product, teal is what people use, gray is run and govern.
<!-- /figure -->

- **Sources:** SAP, Salesforce and Dynamics 365, and other sources, land in your Fabric by mirroring or shortcuts, and {{PRODUCT}} reads what has landed there.
- **Bronze, silver, gold:** the raw tables stay as they are, a silver notebook checks the keys, and gold views shape the tables into a star schema.
- **Data products:** each product in a domain has a key, an owner and a contract, and the products meet through named interfaces.
- **What people use:** the semantic model, ontology, data agent, report and GraphQL API are all built from the same plan, so they agree with each other.
- **Around it:** a pipeline runs the layers, dbt tests and alerts watch them, the catalog and domains describe them, and Fabric Git keeps every version.

**What it builds today.** From one plan, {{PRODUCT}} builds each of these on its own when you ask, with a dry run first: the silver notebook (`create_silver_notebook`), the gold views (`create_gold_views`), the pipeline (`create_pipeline`), the semantic model (`create_semantic_model`), the ontology (`create_ontology`), the data agent (`create_data_agent`), the report (`create_report`), the GraphQL API (`create_backend`), a nightly drift monitor that e-mails its changes (`create_drift_monitor`), and the catalog entries of the data products (`publish_catalog`). It drafts dbt tests (`dbt_schema`) and domains with their contracts (`domain_draft`) for you to apply. Mirroring and shortcuts are set up in Fabric; {{PRODUCT}} reads mirrored databases but does not create them. **The direction:** building all of it in one go from one plan, with every change arriving as a pull request in Fabric Git.

#### How it keeps itself up to date

<!-- figure:heading-sketch-loop -->
- **It watches:** a new column in a source, a new table, a key that is no longer unique, data that is not fresh, a broken relationship, unused items, cost running away.
- **Watch** (every night + on change) → **Compare** (desired vs actual = plan) → **Classify** (rules decide the risk).
- Two branches: **Safe: done on its own** (catalog, tests, a new column) and **Risky: draft PR** (a mascot explains, you approve).
- **Rebuild + test** (dbt tests, the rows prove it) → **Learn from the decision** (the same choice becomes the default) → back to **Watch**, round after round.
- **Today: watching and dry runs. Next: fixing on its own.**
<!-- /figure -->

- **It watches** the sources and what is built on them for anything that would make the plan and Fabric disagree.
- **Watch** runs every night and whenever something changes.
- **Compare** sets what you want, the plan, next to what is in Fabric.
- **Classify** uses rules, not a model, to decide how risky each difference is.
- **Safe changes** are done on their own; **risky ones** become a draft pull request that a mascot explains and you approve.
- **Rebuild + test** runs the dbt tests and counts the rows, so the result is proved, not assumed.
- **Learn from the decision** makes the choice you made the default the next time the same thing happens.

**What it does today.** The nightly drift monitor (`create_drift_monitor`) compares the plan with the last saved one and reports tables and columns that were added or removed, changed types, changed keys and relationships that are no longer inferred, with what reads the tables that changed. `plan_drift` compares today's plan with an existing GraphQL API, and `verify_build` reads back what was built and compares it with the dry run. Every change is a dry run until you confirm it. **The direction:** watching freshness, usage and cost, classifying by risk, fixing safe changes on its own, opening draft pull requests for the rest and learning from your decisions.

You can try today's version: [use it in Claude](#connect), or start with the [guided demo](/check?example=sample&guide=1).

## Get started

New to a Fabric lakehouse? Start with how its tables fit together. Connect the hosted server to Claude, then ask a first question. The [guided demo](/check?example=sample&guide=1) runs the engine on a synthetic shop in your browser. It needs no account. Onto leads four steps over its map. The first three show how the tables connect, the total that doubles and a suggestion to decide on. The fourth leads on to Power BI or an app.

Do you build reports? [Work with {{PRODUCT}} in Claude](/docs/get-started/work-in-claude) lists thirteen jobs you can ask for in your own words.

The start card is what *start Krusgraph* answers with in your assistant. Its five steps are today's path; [Where Krusgraph is heading](#where-krusgraph-is-heading) sketches where it is going.

**Bought {{PRODUCT}} in Microsoft Marketplace?** The page Microsoft opens after the purchase (**Configure Account**)
shows a getting-started list for your organisation, with one button per step: approve the app for your organisation
(an administrator's admin consent, once), choose your way in (the Krusgraph item in Fabric or your AI assistant), and
check your own tables, or the sample data first. The same list, with the steps your organisation has done, stays at
`/marketplace/welcome`; sign in with your work account to open it. Trying {{PRODUCT}} without a purchase? The same
three steps are at `/welcome` for any work account, with your organisation's progress. How buying works:
[Pricing](/pricing#buy-marketplace).

> “Krusgraph har förändrat hur mitt team jobbar med data engineering. Det som tidigare tog lång tid kan vi nu bygga på en eftermiddag: hela flöden och ett ekosystem för vår data. Jag rekommenderar deras MCP-server till alla som jobbar med data engineering.”
>
> “Krusgraph has changed how my team works with data engineering. What used to take a long time we can now build in an afternoon: whole flows and an ecosystem for our data. I recommend their MCP server to anyone who works with data engineering.” (English translation)
>
> — Data engineer at a Swedish company (anonymous by request)

### Two ways in, one plan

Get the connections right first. Build the rest on them.

This page puts two of the [three ways in](/ways) side by side:

- **Krusgraph for Fabric**, an item in your Fabric workspace. It is in public preview and is published to an
  organisation's tenant on request ([Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)). You
  click through the steps in Fabric's own editor.
- **An MCP server for AI assistants**: Claude{{#IF CLIENT_REGISTRATION}}, and GitHub Copilot in VS Code, Cursor and Lovable,
  which sign in at `{{CONNECT_URL}}`{{/IF}} ([Connect](/docs/get-started/connect)). You ask in the chat, and the assistant calls the tools.

Both use the same rules, the same plan and the same checks, and both build the same kinds of Fabric items: the
silver and gold notebooks, the pipeline, the semantic model, the report, the API for GraphQL, the ontology and the
data agent. In an assistant, the AI model writes the conversation; the keys, the links and the counts come from the
rules, as in the item.

**What the checks do.** A key or a link that the rules propose is not yet a fact. The check counts it on your rows:
for each key, the rows, the empty values and the duplicates; for each link, the references with no matching row. It
then shows what does not hold, such as a total that would double. It does not fix anything on its own.

**Who decides.** A person accepts or rejects each key and link, with its rule and its count next to it. Nothing is
created before a dry run has shown what would be built and you have said yes. Nothing is deleted.

**Start in one, continue in the other.** The same tables give the same plan in both, and what either one built is an
ordinary Fabric item in your workspace. So you can, for example, check and build in the item and then ask an assistant
what builds on a table (`lineage`) or whether a built item matches its dry run (`verify_build`). Your decisions are
kept as a review file in both: the item keeps its own, and in an assistant `review_plan` writes one for your
repository ([Keep your review](/docs/explore-and-check/keep-your-review)).

Which one suits you: [Which Krusgraph should I use?](/choose)

The Krusgraph app, the guided chat in the browser, is a third way in, with the same rules. {{APP_LINE}} What a
subscription is about, and who each way suits: [Three ways in](/ways).

### Connect

The [step-by-step guide on /start](/start) shows each step in Claude with a picture, the steps for the other clients that sign in on their own, a box for your IT admin and what to do when something goes wrong. Another assistant than Claude? [Pick your tool](/docs/connect). In short:

1. **Your Entra admin grants consent once** for your organization:
   [grant admin consent](https://login.microsoftonline.com/organizations/adminconsent?client_id={{CLIENT_ID}}&redirect_uri={{CONSENT_URL_ENC}}).
   This lets the connector call Fabric and SQL as each signed-in user. It allows nothing more. Microsoft then sends the
   admin to [{{DOMAIN}}/consent/done](/consent/done). That page says whether the consent was granted, and what to do next if it was not.
   **Not an admin?** Go on to step 2. If the consent is missing, Microsoft's sign-in says an administrator's approval
   is needed. Then send your admin the e-mail to copy under [For your IT admin](/start#it-admin).
2. **In Claude:** {{#IF CLAUDE_DIRECTORY}}{{PRODUCT}} is listed in Claude's connector directory as a community connector.
   The easiest way: open [{{PRODUCT}}'s listing in Claude's connector directory]({{CLAUDE_DIRECTORY}}), choose **Connect**
   and sign in with your Microsoft work account. The listing's server address is `{{CLAUDE_DIRECTORY_SERVER}}`. Or add it
   as a custom connector: {{/IF}}{{CLAUDE_PATH}}, with the URL
   `{{CLAUDE_URL}}`. {{#IF CLIENT_REGISTRATION}}Keep **Register automatically** selected (no client ID or secret), add it, and
   sign in with your Microsoft work account now.
   {{CLAUDE_WHY}} VS Code, Cursor and other MCP clients that sign in on their own use the same `{{CONNECT_URL}}`
   ([below](#other-mcp-clients)).{{/IF}}{{#IF NO_CLIENT_REGISTRATION}}Sign in with your Microsoft work account.
   {{/IF}}{{#IF NO_CLIENT_REGISTRATION}}The hosted service supports Claude, and Claude is the client it has been tested
   with. Claude Code and Cursor sign in through a local redirect that is not registered on the Entra app yet. So they
   can't sign in to {{DOMAIN}} today. For other MCP clients, host {{PRODUCT}} yourself.{{/IF}}
3. **In Fabric:** you need access to the workspace you want to use: **Viewer** is enough to read and plan,
   **Contributor** to create. The tables are in a lakehouse, warehouse, SQL database or mirrored database; a semantic
   model alone is not a source. You also need a Fabric capacity. A trial is fine. A workspace on no capacity, or on a
   paused one, answers `capacity`: [First-time errors](/docs/get-started/first-time-errors).
4. **In a new chat, type `start Krusgraph`.** Claude leads you one step at a time: the workspace, the lakehouse,
   warehouse or mirrored database, the schema, the map of keys and links with the rule behind each, the check against
   your rows, what needs your decision, where a total doubles, and a dry run of what would be built. Up to the dry run
   every step only reads and answers with counts, not row values. Nothing is created until you have seen the dry run and
   said yes to the names. No Fabric data yet? Type *start Krusgraph with the sample*: the same path on a synthetic
   shop, where no Fabric is read and nothing is created. The sample runs in the connector, so steps 1 and 2 come
   first; with no work account, [the guided demo](/check?example=sample&guide=1) needs no sign-in. The same path is the
   connector's prompt **Start Krusgraph**, where your client lists a connector's prompts (in Claude Code:
   `/<the name you gave the server>:start`).

**If you see this on the way in:**

| You see | What to do |
| --- | --- |
| Microsoft says an administrator's approval is needed | Your Entra admin grants consent once (step 1). The e-mail to send is under [For your IT admin](/start#it-admin). After they accept, disconnect and reconnect the connector. |
| The browser says the sign-in page "uses an unsupported protocol" | A web filter on the company network stops it. Sign in from another network, or ask IT to allow {{DOMAIN}}. |
| Your workspace is not in the list | Check that you signed in with your work account, then ask the workspace owner for a role on the workspace. |
| A tool answers with a `kind`, such as `consent`, `no_access` or `capacity` | [First-time errors](/docs/get-started/first-time-errors) has each `kind` with what to do, and who does it. |

Every call runs with your own Fabric permissions. The step-by-step version is on [/start](/start). The server is published
in the [MCP Registry](https://registry.modelcontextprotocol.io/v0.1/servers?search=com.krusgraph%2Fkrusgraph) as
`com.krusgraph/krusgraph` (read back 26 October 2026), and listed on Glama as a
[server](https://glama.ai/mcp/servers/bvyhihljl6){{#IF CLIENT_REGISTRATION}} and a
[connector](https://glama.ai/mcp/connectors/com.krusgraph/krusgraph){{/IF}}. Prefer your own machine and a SQL Server? The
same engine runs locally over ODBC. See [/local](/local). Adding Krusgraph to an agent in Microsoft Copilot Studio?
[Krusgraph in Copilot Studio](/docs/get-started/krusgraph-in-copilot-studio) has the steps as Microsoft documents them.
Planning to use Krusgraph from Microsoft Copilot Studio or SAP Joule? [Copilot Studio, Joule and
Krusgraph](/docs/get-started/copilot-studio-joule-and-krusgraph) says what Microsoft documents, what is planned and what
is tested.

{{#IF CLIENT_REGISTRATION}}<!-- figure:guide-film-tutorial-keys-and-joins -->
See how your lakehouse tables connect, 43 seconds: Connect Krusgraph in Claude, start it, pick a lakehouse, and see each link with its rule, counted on the rows. [Film](/static/media/krusgraph-tutorial-keys-and-joins.mp4) · [Captions](/static/media/krusgraph-tutorial-keys-and-joins.en.vtt). Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic.
<!-- /figure -->

The other tutorials, one per thing to build, are on [Videos](/docs/get-started/videos).{{/IF}}
{{#IF CLIENT_REGISTRATION}}
### Other MCP clients

VS Code, Cursor and other MCP clients that register themselves sign in at `{{CONNECT_URL}}`, the address Claude's
connector dialog uses too (with "Register automatically"). {{PRODUCT}} identifies the client by the metadata document it publishes. A client without one gets a
strict registration. {{PRODUCT}} then shows its own approval page with the client's name, its domain and where the answer
goes. Only after that does it send you to Microsoft. Every call still runs with your own Fabric permissions. Claude
connectors added earlier with `{{MCP_URL}}` keep working.
{{CONNECT_TESTED}}.

- **GitHub Copilot in VS Code** (agent mode, as an MCP client; tried on 8 December 2026): in `.vscode/mcp.json` or
  *MCP: Open User Configuration*, add
  `{"servers": {"{{PRODUCT_LOWER}}": {"type": "http", "url": "{{CONNECT_URL}}"}}}`, then *MCP: List Servers* → Start.
  Sign in when VS Code asks: {{PRODUCT}}'s approval page, then Microsoft's sign-in. Each user signs in with their own
  account, so every call runs with that user's own Fabric permissions. Then ask in Copilot Chat in agent mode, for example *"start Krusgraph"*. The answer
  goes to a program on your computer, so the approval page comes back at each new sign-in.
- **Cursor:** in `~/.cursor/mcp.json`, add `{"mcpServers": {"{{PRODUCT_LOWER}}": {"url": "{{CONNECT_URL}}"}}}`, then sign in
  from Cursor's MCP settings. {{PRODUCT}} does not accept the `cursor://` address Cursor registers next to its https and
  local ones: it leaves that one out and keeps the others. If the sign-in stops on the redirect address and the operator has turned on
  dynamic registration (`KRUSGRAPH_CLIENT_REGISTRATION_DCR=1`, on at krusgraph.com; a self-hosted server has it off unless
  set), register Cursor once with its local address, `curl -s {{CONNECT_URL_OAUTH}}/register -H 'Content-Type: application/json' -d '{"client_name": "Cursor", "redirect_uris": ["http://localhost:8787/callback"]}'`,
  and give Cursor the `client_id` from the answer as `"auth": {"CLIENT_ID": "…"}` next to the `url`.
- **Glama:** add `{{CONNECT_URL}}` in Glama's MCP connector. Glama identifies itself with its metadata document.
- **Claude Code:** {{CLAUDE_CODE_CONNECT}}

The approval page and Microsoft's sign-in open in your own browser. A web filter on a company network can stop them.
The browser then says the site "uses an unsupported protocol". Sign in from another network, or ask IT to allow
{{DOMAIN}}.
{{/IF}}
### Read-only address for agents you build yourself

An agent you build yourself, for example in Azure AI Foundry or Microsoft Copilot Studio, may call tools without
asking a person first. For such an agent {{PRODUCT}} has a second address, `{{READ_URL}}`, where nothing can be created.

- **What it serves.** The tools that read names and counts or write drafts: workspaces, sources and tables, the plan,
  the check against the rows, join paths, the drafts and `verify_build`. Which tools those are is read from each tool's
  own status in the code, so a new tool is left out until it is classified.
- **What it leaves out.** The tools that create or change something in Fabric (the `create_` tools and
  `publish_catalog`), `sample_rows` and `query_graphql`, which return row values, and the `show_personal_data` option.
  Row values are taken out of the other answers as `KRUSGRAPH_NO_ROW_VALUES=1` does: a list of rows becomes its count.
- **Asking it to create.** A creating tool called by name answers with `kind` `not_available_here` and, where this
  server offers the {{PRODUCT}} app, a link to `/app`. Creating happens there: a dry run first, then a person confirms
  the names. `start`, the guided path, stops before its dry run and Create step and points to `/app` for them.
- **Sign-in.** The same as `{{MCP_URL}}`: a Microsoft Entra work account, the same consent, audience and scopes, and the
  same rate limits. Every call runs with the signed-in person's own Fabric permissions. The address has no client
  registration of its own: the agent signs in with Microsoft Entra directly.{{#IF CLIENT_REGISTRATION}} The self-registration that
  `/mcp/connect` offers, which the Copilot Studio steps below use, is not offered at this address.{{/IF}}
- **What protects it.** The address, not the sign-in: the same token also works at `{{MCP_URL}}`, where the creating
  tools are. Keep the agent's token and its server address where only the agent's owners can change them.

**Who it is meant for.** Agents built in Azure AI Foundry and Copilot Studio. Where the agent has its own tool approval,
keep it on as a second lock; this address does not depend on it.

### Krusgraph in Copilot Studio

**Want an agent you build in Microsoft Copilot Studio to use Krusgraph?** Add Krusgraph to the agent as an MCP server
with OAuth 2.0. Each person who chats with the agent then signs in with their own Microsoft work account, and
Krusgraph runs with that person's own Fabric permissions.

**Where the steps come from.** They follow Microsoft's documentation on Microsoft Learn, read on 10 December 2026, and
name the buttons in Copilot Studio as Learn names them. The clients tested today are on
[Connect](/docs/get-started/connect).
{{#IF NO_CLIENT_REGISTRATION}}
**This server has no client registration switched on**, so Copilot Studio cannot sign in to it. The steps apply to a
server where it is on, such as krusgraph.com.
{{/IF}}
#### Before you start

- **Copilot Studio.** A work or school account with Copilot Studio. Learn says the trial "gives you access to Copilot
  Studio to create agents. You can test your agents using the test chat panel. However, you can't publish the agent."
  So a trial is enough for steps 1 to 3. To publish to Teams and Microsoft 365 Copilot (step 4) you need a licence
  that allows publishing; which one, and what the agent consumes, is in Microsoft's
  [Copilot Studio Licensing Guide](https://go.microsoft.com/fwlink/?linkid=2320995).
- **Generative orchestration.** Learn: "You must turn on generative orchestration to use MCP." Learn's comparison
  table lists generative orchestration as not available in the Copilot Studio for Teams plan that comes with some
  Microsoft 365 subscriptions.
- **A Power Platform environment** where you can create agents. Learn: access to MCP servers "relies on Power Platform
  connectors", so a data policy that your Power Platform admin sets for connectors also covers Krusgraph and its tools.
- **Krusgraph approved for your organisation.** The first sign-in may need your Entra admin's consent for Krusgraph,
  given once for the organisation ([for your IT admin](/start#it-admin)).
- **Fabric.** Each person who uses the agent needs their own access to the Fabric workspace: **Viewer** is enough to
  read and plan, **Contributor** is needed to create.

#### 1. Add Krusgraph as an MCP server

Learn's page for this is
[Connect your agent to an existing MCP server](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-add-existing-server-to-agent).

1. Open your agent in Copilot Studio and check that generative orchestration is on.
2. Go to the agent's **Tools** page, select **Add a tool**, then **New tool**, and under **Create new** select
   **Model Context Protocol**. Learn calls what opens the MCP onboarding wizard.
3. Fill in **Server name** (`{{PRODUCT}}`), **Server description** and **Server URL**: {{#IF CLIENT_REGISTRATION}}`{{CONNECT_URL}}`{{/IF}}{{#IF NO_CLIENT_REGISTRATION}}the connect address of a server with client registration on{{/IF}}. Learn: "The
   agent orchestrator uses this information to identify whether to call your server at runtime." A description that
   works: *Reads tables in Microsoft Fabric, proposes their keys and relationships by rule, checks them against the
   rows, and builds Fabric items after a dry run.*{{#IF CLIENT_REGISTRATION}} Use the address that ends in `/mcp/connect`: the one ending in
   `/mcp` is for Claude's connector and does not let a client register itself.{{/IF}}
4. Under authentication, select **OAuth 2.0**, and as its **Type** select **Dynamic discovery**. Learn: with it, "the
   client can use a discovery endpoint to automatically discover the necessary endpoints and register itself with the
   identity provider." {{PRODUCT}} publishes that discovery information and lets a client register itself (dynamic
   registration, on at krusgraph.com; a self-hosted server has it off unless `KRUSGRAPH_CLIENT_REGISTRATION_DCR=1`).
   There is no client ID, client secret or API key to enter.
5. Select **Create**, then **Next**. On **Add tool**, select **Create a new connection**, then **Add to agent**.

The other choices do not fit {{PRODUCT}}: **None** gets no access, {{PRODUCT}} has no **API key**, and **Manual** asks
for a client secret, which {{PRODUCT}} does not issue: it accepts only clients without a secret.

#### 2. Sign in with Microsoft

Creating the connection signs you in: a window should open with {{PRODUCT}}'s approval page, before Microsoft's sign-in. A
client that registered itself shows there under the name it gave, with "Its name is not verified", and the address the
answer goes to. Check that the address is one of Microsoft's before you click **Allow and sign in with Microsoft**. Then
sign in with your Microsoft work account, the one you use for Fabric.

For the people who chat with the agent, Learn's
[Configure user authentication for tools](https://learn.microsoft.com/en-us/microsoft-copilot-studio/configure-enduser-authentication)
describes two settings:

- **User authentication**: "if the agent is meant to retrieve data that only the user has access to, or to perform
  work on their behalf." Choose this one for {{PRODUCT}}. When a tool needs a connection, "the agent displays a
  connection card"; the user selects **Connect**, signs in in a separate window, and the agent retries the tool.
- **Agent author authentication**: everyone would then use the author's sign-in, and so the author's Fabric
  permissions. Do not use it for {{PRODUCT}}.

Learn's MCP pages do not say where this setting sits for an MCP tool; look in the tool's settings in the agent.

#### 3. Check it works: Start Krusgraph

In the agent's test chat, type *Start Krusgraph*. The answer is the first step, the choice of a Fabric workspace.
Every step up to the dry run only reads; nothing is created until you have seen the dry run and said yes to the names.
No Fabric data yet? Type *start Krusgraph with the sample*.

Learn: "Copilot Studio currently supports MCP tools and resources." MCP prompts are not among them, so the prompt
**Start Krusgraph** that other clients list does not appear. The guided start is also a tool (`start`), which the
agent can call. To see the tools, select {{PRODUCT}} on the agent's **Tools** page: its settings page lists them, and
**Allow all** is on. Learn: "When you turn off **Allow all**, any new tools added to the MCP server are turned off
by default."

#### 4. Publish to Teams and Microsoft 365 Copilot

Learn's page for this is
[Connect and configure an agent for Teams and Microsoft Copilot](https://learn.microsoft.com/en-us/microsoft-copilot-studio/publication-add-bot-to-microsoft-teams).
In short:

1. Publish the agent at least once.
2. On the top menu bar select **Channels**, then the **Microsoft 365 and Microsoft Teams** tile. Keep **Make agent
   available in Microsoft Copilot** selected if you want it there as well as in Teams, and select **Add channel**.
3. **See agent in Teams**, then **Add**, installs it for you. In Microsoft 365 Copilot, type **@** and choose the
   agent.
4. **Availability options** shares it: **Copy link**, **Show to my teammates and shared users**, or **Show to everyone
   in my org**, which goes to your admin for approval. Only people the agent is shared with can chat with it.

Learn names conditions that may matter here:

- Your organisation must allow Power Platform apps in Teams.
- In the table of channels for user authentication, Learn adds for Teams: "If you also use the Teams channel, follow the
  instructions in Configure single sign-on with Microsoft Entra ID for agents in Teams. Otherwise, authentication always
  fails for users in Teams." Look at that page if sign-in fails in Teams.
- "Agents available in Microsoft Copilot don't work inside Office host applications."
- In Teams group chats and channels, agents cannot use knowledge sources that need the user's own sign-in; "These
  agents are supported only in 1:1 chats." Use {{PRODUCT}} in a one-to-one chat with the agent.

#### Troubleshooting

| You see | What to do |
| --- | --- |
| Microsoft says an administrator's approval is needed | Your Entra admin approves {{PRODUCT}} once for the organisation: [for your IT admin](/start#it-admin). Then connect again. |
| {{PRODUCT}}'s page says the redirect address is not registered or that PKCE was not sent, or Copilot Studio says the registration failed | Copilot Studio's registration does not fit {{PRODUCT}}'s rules. Tell us what the page said ({{CONTACT}}). |
{{#IF CLIENT_REGISTRATION}}| Discovery finds no endpoints | Try **Dynamic** instead of **Dynamic discovery**, with `{{CONNECT_URL_OAUTH}}/authorize` as the authorization URL and `{{CONNECT_URL_OAUTH}}/token` as the token URL. Learn describes its authorization URL as where "the client registration and authorization endpoints can be accessed", which leaves open whether it wants that address or `{{CONNECT_URL_OAUTH}}`. |
{{/IF}}| **Connection failed** on the connection card | Select **Try again**. The approval page and Microsoft's sign-in open in your browser, and a web filter on a company network can stop them; sign in from another network or ask IT to allow {{DOMAIN}}. |
| {{PRODUCT}}'s tools do not show | Check that generative orchestration is on and that no data policy blocks the connector. Learn: a tool can be unavailable "when an organization policy limits the tool to specific users or groups"; a Microsoft 365 administrator reviews that under **Agents** > **Tools** > **Requests** in the Microsoft 365 admin center. Learn also says a changed tool list can take "approximately 12–24 hours" to show. |
| A long answer is cut, or the agent reports a token limit | Learn lists "A large MCP tool result is shortened or causes a token-limit error". Ask for one schema or fewer tables at a time. |
| A tool answers with `kind` `consent`, `no_access` or `capacity` | See [First-time errors](/docs/get-started/first-time-errors). |

Learn's other known issues for MCP tools: tools whose inputs use reference types are filtered out, and an input whose
type is a list of several types is cut. {{PRODUCT}}'s tool inputs use neither (a test checks this); one input of
`lineage` is a fixed list of values, which Learn says Copilot Studio reads as a plain string.

#### What Krusgraph does with your sign-in

Every call runs on behalf of the signed-in user, with delegated permissions only, so the agent can read and change in
Fabric only what that person can. Access tokens are kept in memory only.{{#IF CLIENT_REGISTRATION}} For a client that signs in at
`/mcp/connect` (Copilot Studio, Claude's connector dialog and other MCP clients), Microsoft's refresh token is kept encrypted,
is used for at most 90 days from the first sign-in and is deleted by a sweep after that.{{/IF}} Nothing is created before a
dry run and the user's yes, and the MCP tools never delete. The layers that decide what an agent can do, from your
Entra sign-in to Fabric's workspace roles, are in [Copilot Studio, Joule and Krusgraph](/docs/get-started/copilot-studio-joule-and-krusgraph#sign-in-and-permissions).

#### Sources

Microsoft Learn, read on 10 December 2026, with the date each page gives:
[Connect your agent to an existing MCP server](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-add-existing-server-to-agent) (18 November 2026),
[Extend your agent with Model Context Protocol](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agent-extend-action-mcp) (19 November 2026),
[Add tools and resources from an MCP server to your agent](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-add-components-to-agent) (30 October 2026),
[Troubleshooting MCP integration](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-troubleshooting) (12 November 2026),
[Configure user authentication for tools](https://learn.microsoft.com/en-us/microsoft-copilot-studio/configure-enduser-authentication) (14 October 2026),
[Connect and configure an agent for Teams and Microsoft Copilot](https://learn.microsoft.com/en-us/microsoft-copilot-studio/publication-add-bot-to-microsoft-teams) (19 November 2026) and
[Get access to Copilot Studio](https://learn.microsoft.com/en-us/microsoft-copilot-studio/requirements-licensing-subscriptions) (27 October 2026).
None of these pages marks connecting an MCP server as a preview; Learn marks the other route it names, registering a
server with Microsoft Agent 365, as a preview.

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft. Microsoft, Microsoft 365
Copilot, Microsoft Copilot, Copilot Studio, Microsoft Teams, Power Platform and Fabric are trademarks of the Microsoft
group of companies.*

### Copilot Studio, Joule and Krusgraph

**Want to reach Krusgraph from SAP Joule or Microsoft 365 Copilot?** Here is the route through an agent built in
Copilot Studio, step by step, with the status of each step.

The page follows Microsoft's documentation, and for the SAP side one Microsoft page in German, each linked below. There is a gap in the route: Microsoft Learn describes no way from Joule to an agent built in Copilot Studio. GitHub Copilot in VS Code, in agent mode, works as an MCP client of Krusgraph (tried 8 December 2026). To connect a client today, see [Connect](/docs/get-started/connect).

<!-- figure:cj-film -->
Film: [Copilot Studio, Joule and Krusgraph](/static/media/krusgraph-cj-route.mp4), about 105 seconds, with drawn screens.
Made with AI.
<!-- /figure -->

#### Two routes from one question

A question asked in Microsoft 365 Copilot, Teams or Joule takes one of two routes. Live questions about what is
happening in SAP right now go to SAP through Joule. Questions about why, over time and across SAP and other systems
run on SAP data that is already in OneLake. That second route is where Krusgraph works, so the Joule and Microsoft 365
Copilot integration is not needed for it.

<!-- figure:assistant-business-flow -->
One question, asked in Microsoft 365 Copilot, Teams or SAP Joule, takes one of two routes.

1. **Live in SAP**, for example "Has order 4711 left the warehouse?" A Joule agent answers from the live SAP system.
   Agents reach each other over Agent2Agent (A2A), and SAP's MCP gateway offers SAP APIs as tools. This is SAP's and
   Microsoft's route, not Krusgraph's. SAP's own pages differ on how far it is available: its reference architecture
   says the agent gateway is not yet released for everyone and works in one direction, outbound, only.
2. **Analysis in OneLake**, for example "Why did margin per customer fall in Q3?" A Fabric data agent or Power BI
   answers from a semantic model and an ontology. Krusgraph built them from a checked plan: keys and links between SAP
   and the other systems, counted on the rows. The SAP data was landed in OneLake by Business Process Solutions or
   mirroring, next to the CRM and other sources. Krusgraph's check and build are tested end to end with other MCP
   clients on synthetic data.

**Planned: Joule as the first step of intent-driven design.** Between the two routes, the sketch shows a planned piece:
Joule names the business process behind a request, the integration candidates and their schemas, and Krusgraph plans how
those tables land in the lakehouse and checks them there. Not built; see [Intent-driven
design](/docs/concepts/intent-driven-design#on-the-roadmap).

Asking the analysis route from Joule itself meets the gap described below.
<!-- /figure -->

#### The route, step by step

<!-- figure:cj-architecture -->
Joule, on the SAP side, and Microsoft 365 Copilot talk to each other. An agent built in Copilot Studio connects to the
Krusgraph MCP server, the bridge, and Krusgraph works in Microsoft Fabric with each user's own sign-in. The step from
the Joule and Copilot integration to an agent built in Copilot Studio is the gap: Microsoft Learn says such agents are
not routed through that integration.
<!-- /figure -->

| Step | Status |
| --- | --- |
| Joule and Microsoft 365 Copilot talk to each other | Available: a managed integration of SAP and Microsoft, described on Microsoft Learn |
| From that integration to an agent built in Copilot Studio | **The gap.** Microsoft Learn says agents built in Copilot Studio aren't routed through that integration |
| Joule and Copilot Studio agents over Agent2Agent (A2A) | A Microsoft page in German says an A2A integration on the SAP side is being tested with selected customers |
| Copilot Studio agent to the Krusgraph MCP server | Supported by Copilot Studio, on Microsoft Learn |
| Krusgraph to Microsoft Fabric | What Krusgraph does: tested end to end with other MCP clients |
| What Joule reads on the SAP side | Described by SAP, not on this page |

#### Joule and Microsoft 365 Copilot

Microsoft Learn: "SAP Joule and Microsoft Copilot provide a bidirectional integration." Users can ask Joule from within
Microsoft Copilot and Microsoft Teams, and Joule can use Microsoft 365 context. Learn calls it "a managed SAP and
Microsoft feature"
([SAP Joule and Microsoft Copilot integration](https://learn.microsoft.com/en-us/azure/sap/microsoft-ai/joule/joule-copilot-overview)).

How Joule reads SAP data is SAP's to describe, and this page leaves it to SAP.

#### The gap: agents built in Copilot Studio

The same Learn page says the integration "doesn't extend to custom-built agents (for example, agents built in Copilot
Studio)", and: "Custom skills or agents built in Copilot Studio aren't routed through this integration."

So the managed integration does not carry a request between Joule and an agent built in Copilot Studio, and so not
on to Krusgraph. That is the gap in the route.

#### Agent2Agent between Joule and Copilot Studio agents

On the Copilot Studio side, Microsoft Learn says: "You can connect your custom agent to another agent that supports the
A2A protocol."
([Connect to an agent over the Agent2Agent (A2A) protocol](https://learn.microsoft.com/en-us/microsoft-copilot-studio/add-agent-agent-to-agent)).

On the SAP side the source is a Microsoft page in German (Microsoft TechWiese, 29 October 2026). It lists an SAP Agent
Gateway integration based on the Agent2Agent protocol as "derzeit mit ausgewählten Kunden getestet", that is, being tested
with selected customers ([SAP on Azure: Neuerungen zur SAP TechEd
2026](https://www.microsoft.com/de-de/techwiese/news/sap-on-azure-neuerungen-zur-sap-teched-2026-fuer-ki-integration-sicherheit-und-betrieb.aspx)).
The page does not say that it is released, or that it links Joule to Copilot Studio agents.

#### Copilot Studio and the Krusgraph MCP server

Microsoft Learn, read on 3 December 2026, describes how an agent built in Copilot Studio connects to an MCP server that
already runs somewhere else:

- **Connecting a server.** "If you already set up a Model Context Protocol (MCP) server, you can connect the MCP server
  to your agent." The recommended way is the MCP onboarding wizard on the agent's Tools page, with the server's name,
  a description and its URL.
- **Transport.** "Copilot Studio supports the Streamable transport type." Learn adds that SSE is no longer supported
  for MCP.
- **Sign-in per user.** The choices are none, an API key or OAuth 2.0. "OAuth 2.0 lets individual users authenticate
  with the server and grant permissions to your application (agent) without sharing their credentials."
- **Tools, not prompts.** "Copilot Studio currently supports MCP tools and resources." MCP prompts are not among them.
  Krusgraph's guided start is also a tool, so an agent could still use it.
- **Generative orchestration.** "You must turn on generative orchestration to use MCP."
- **Data policies.** Access to MCP servers goes through Power Platform connectors, so a data policy that regulates
  those connectors also regulates the MCP server and its tools.

Sources on Microsoft Learn:
[Connect your agent to an existing Model Context Protocol (MCP) server](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-add-existing-server-to-agent),
[Extend your agent with Model Context Protocol](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agent-extend-action-mcp)
and [Troubleshooting Model Context Protocol (MCP) integration](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-troubleshooting).

<!-- figure:cj-request -->
1. A user asks in SAP Joule or Microsoft 365 Copilot.
2. The request reaches an agent built in Copilot Studio. This is the gap: Microsoft Learn says agents built in Copilot
   Studio aren't routed through the Joule integration.
3. The agent calls the Krusgraph MCP server over MCP, with Streamable transport and OAuth 2.0: the user signs in with
   their own Microsoft account. Supported by Copilot Studio, says Microsoft Learn.
4. Krusgraph reads the tables in Microsoft Fabric with that user's own permissions: it plans the keys and links by
   rule, counts them on the rows and shows a dry run.
5. Only after the user has seen the dry run and said yes, Krusgraph creates the items approved in the user's Fabric
   workspace: notebooks and a pipeline, a semantic model, a report, a data agent and the others. Nothing is deleted;
   an item of the same name is updated in place.
6. The answer goes back the same way.
<!-- /figure -->

**The setup**, as Learn describes it: an agent with generative orchestration on, Krusgraph added as an MCP server with the
connect address from [Connect](/docs/get-started/connect), and OAuth 2.0 so that each user signs in with their own
Microsoft account. The steps, as Learn describes them: [Krusgraph in Copilot
Studio](/docs/get-started/krusgraph-in-copilot-studio). Krusgraph lets a client register itself and shows its own approval
page before Microsoft's sign-in.

Learn lists known issues that could affect Krusgraph's tools. Look for each of them in your agent:

- **Reference-type inputs.** "Tools with reference type inputs in the schema are filtered from the list of available tools
  for MCP server." Check that every Krusgraph tool appears in the agent.
- **Fields with several types.** The input schema "is truncated when a type in a tool definition is an array of multiple
  types instead of a single type." Check that each tool's inputs arrive whole.
- **Enums.** "Tools with enum type inputs in the schema are interpreted as string instead of enum." Check that a choice
  from a fixed list still reaches Krusgraph as one of its values.
- **Long results.** "A large MCP tool result is shortened or causes a token-limit error because it exceeds the model's
  context window." A long answer, such as a plan over many tables, is where to look.

#### Krusgraph and Microsoft Fabric

Krusgraph is the bridge: an MCP server for Microsoft Fabric. An assistant connected to it can ask it to:

- **Propose keys and links by rule.** Krusgraph reads the tables in a lakehouse, warehouse or mirrored database and
  proposes how they relate. Each key and link carries the rule that produced it. For SAP tables the rule comes from its
  SAP pack, a list of known SAP keys and links ([SAP on Fabric](/docs/concepts/sap-on-fabric)). A column whose meaning
  is unclear is reported, not guessed.
- **Count them on the rows.** Every key and link is counted against your rows. A key that is not unique, or a link with
  rows that match nothing, shows with its count
  ([Review, check, then create](/docs/explore-and-check/review-check-then-create)).
- **Build what you approve.** After a dry run and your yes, it creates silver and gold notebooks, a check notebook and a
  data pipeline that runs them in that order and stops on a failed check. It does not run or schedule the pipeline.
  From the same plan it can also create a semantic model, a Power BI report, a Fabric IQ ontology, an API for GraphQL
  and a data agent, each after a dry run
  ([One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)). A last step reads back what was
  built and compares it with the dry run.

Every call runs with your own Microsoft sign-in and your own Fabric permissions.

#### Sign-in and permissions

Several layers decide what an agent can do through Krusgraph. Your organisation, the agent's author and the user
control most of them; Krusgraph's code and its operator control the rest.

<!-- figure:cj-layers -->
1. Your Microsoft Entra sign-in: your Entra admin decides who can sign in.
2. Copilot Studio's MCP connection: the agent's author chooses OAuth 2.0, so each user signs in.
3. Power Platform data policies: your Power Platform admin decides whether agents may use the connector.
4. Krusgraph acts as the user, with delegated permissions only.
5. Fabric workspace roles and item permissions: the workspace owner decides what the user can read and change.
6. Consent for creating: your Entra admin grants the permissions a create needs.
7. Dry run, then the user's yes: nothing is created before it; the MCP tools never delete.
8. Columns that look like personal data are masked in sample rows unless the user asks for them.
9. What the Krusgraph server keeps: it runs in Azure, Sweden Central, and stores no table contents.
<!-- /figure -->

| Layer | Who controls it | What it decides | Source |
| --- | --- | --- | --- |
| Your Microsoft Entra sign-in | Your Entra admin | Who can sign in. Conditional Access policies apply to sign-ins: "if a user wants to access a resource, then they must complete an action". Removing the admin consent for the Krusgraph app stops new tokens. | [Conditional Access overview](https://learn.microsoft.com/en-us/entra/identity/conditional-access/overview) (Learn); [Trust](/trust) |
| Copilot Studio's MCP connection | The agent's author | None, API key or OAuth 2.0. Choose OAuth 2.0: "OAuth 2.0 lets individual users authenticate with the server", so Krusgraph runs with each user's own permissions. | [Connect your agent to an existing MCP server](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-add-existing-server-to-agent) (Learn) |
| Power Platform data policies | Your Power Platform admin | Access to MCP servers goes through Power Platform connectors, so a data policy over those connectors also covers the MCP server and its tools. | [The same Learn page](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-add-existing-server-to-agent) |
| Krusgraph acts as the user | Krusgraph's code | Delegated permissions only: every call runs on behalf of the signed-in user, with no application permissions. Each token is checked for signature, expiry, audience, issuer and tenant. | [Trust](/trust); [What it accesses](/docs/hosting-and-permissions/what-it-accesses) |
| Fabric workspace roles and item permissions | The workspace owner | What the user, and so Krusgraph, can read and change. Viewer is enough to read and plan; Contributor is needed to create. | [First-time errors](/docs/get-started/first-time-errors) |
| Consent for creating | Your Entra admin | A create that needs a permission not yet granted answers "consent" and names the scope. The dry run still works. | [First-time errors](/docs/get-started/first-time-errors) |
| Dry run, then the user's yes | The user | Nothing is created until the user has seen the dry run and said yes. The MCP tools never delete; an item of the same name is updated in place. | [Review, check, then create](/docs/explore-and-check/review-check-then-create) |
| Columns that look like personal data | Krusgraph's rules | Masked in sample rows unless the user asks for them. | [Tools](/docs/reference/tools) |
| What the Krusgraph server keeps | The Krusgraph operator | Runs in Azure, Sweden Central. Access tokens are kept in memory only.{{#IF CLIENT_REGISTRATION}} For a client that signs in at `/mcp/connect` (Claude's connector dialog included), Microsoft's refresh token is kept encrypted, is used for at most 90 days from the first sign-in and is deleted by a sweep after that.{{/IF}} No table contents are stored. | [Trust](/trust) |

#### Status

- Tested: the Krusgraph MCP server, end to end with Claude and with the other clients that
  [the clients and their status](/docs/reference/overview-tools-functions-and-clients) marks as tested.
- GitHub Copilot in VS Code, in agent mode, works as an MCP client of Krusgraph (the day it was tried is at the top
  of this page; [Connect](/docs/get-started/connect) has the setup).
- From Joule there is no described way on to an agent built in Copilot Studio, and so none to Krusgraph.

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft or SAP. Microsoft, Microsoft
Fabric, Microsoft 365 Copilot, Microsoft Copilot, Copilot Studio, Microsoft Teams, Power Platform, Power BI and Fabric
IQ are trademarks of the Microsoft group of companies. SAP and Joule are trademarks or registered trademarks of SAP SE
in Germany and other countries.*

### Ask from Copilot

**Built a semantic model, an ontology or a data agent with {{PRODUCT}}, and want to ask it from Microsoft's Copilot?**
Microsoft documents a different route for each. They are listed with the fewest steps for you first.

After a Create that succeeded, and in `verify_build`, {{PRODUCT}} gives what each route needs, under **Hand-over**: the
semantic model's link, the text for a named agent and an app package for your admin, the ontology's workspace id,
ontology id and MCP URL, or the data agent's page and its publish step. A line appears only for an item that was built.

Each route below is Microsoft's and follows Microsoft Learn, read on 11 December 2026, with the date each page gives. Each
route's status is Microsoft's, as Learn states it, and says nothing about {{PRODUCT}}.

| You have | Where you ask | Your steps after the Create | Microsoft's status |
| --- | --- | --- | --- |
| A semantic model | Microsoft 365 Copilot Chat, with the model's link | Paste the link | Available, on Microsoft Learn |
| A semantic model | A named agent in Microsoft 365 Copilot (Fabric capability) | Paste the text into Agent Builder, or your admin uploads the package | Available, on Microsoft Learn |
| A data agent | Microsoft 365 Copilot, once published to the Agent Store | One publish step in Fabric | The data agent: available, on Microsoft Learn |
| An ontology | The data agent above, with the ontology as another data source | None more: `create_data_agent` adds it | Preview |
| An ontology | An MCP client, with the ontology's MCP URL | Set up the client | Preview |
| An agent you build in Copilot Studio | Teams and Microsoft 365 Copilot | See its page | See its page |

#### You have a semantic model

Learn: "You can paste a semantic model URL into Copilot Chat to ask questions directly against the model. These
answers use the semantic model without using report visuals as grounding." The Hand-over line gives the model's link;
open it, or paste it into Copilot Chat.

- **Microsoft's status: GA.** Learn marks data answering from Power BI content in Microsoft 365 Copilot Chat as GA,
  a feature of Microsoft Fabric.
- **What you need**, as Learn lists it: a Microsoft 365 Copilot Premium licence to ask in the Microsoft 365 Copilot app
  or on the web, and permission and licensed access to view the semantic model. Copilot uses your own permissions,
  row-level and object-level security included.
- **Data freshness.** Learn: "Answers are only as current as the most recent successful refresh." A new Direct Lake
  model shows no data until it is refreshed once; `verify_build` says whether it was.

Source: [Fabric IQ in Microsoft 365 Copilot Chat](https://learn.microsoft.com/en-us/fabric/iq/connectors/microsoft-365-copilot-overview)
(15 September 2026).

#### You want a named agent for the semantic model

Learn: "The **Fabric** capability in Microsoft 365 Agent Builder connects a declarative agent to Fabric IQ. After you
enable the capability, the agent can answer natural-language questions by using Power BI reports and semantic models
that the user can access." The Hand-over line for a semantic model carries two ways to such an agent, under
`copilot_agent`:

- **Agent Builder, for yourself or a few people.** The line gives the agent's name, description, instructions and three
  suggested prompts, all naming the model. In Microsoft 365 Copilot: select **New agent**, then **Skip**; paste the
  name, description and instructions; under **Work content**, turn on **Fabric** (some tenants show it as **Power
  BI**); add the suggested prompts; select **Create**, and **Share** if you like. No admin is needed for this.
- **An app package, for your organization.** The line gives the files of an app package, `manifest.json`,
  `declarativeAgent.json` (declarative agent schema 1.9, with the capability `{"name": "Fabric"}`), `color.png` and
  `outline.png`, and the same four as one ZIP file. Your admin uploads it: in the Microsoft 365 admin center,
  **Agents** → **All agents** → **Add agent**, choose the ZIP file, choose who can install it and, if they want, who
  gets it preinstalled, then **Finish deployment**. {{PRODUCT}} never uploads or publishes it. The package names
  {{PRODUCT}} as its developer; your admin can change that in `manifest.json` before the upload.

- **Microsoft's status: GA**, as Learn states it for the Fabric capability in Agent Builder.
- **What you need**, as Learn lists it: a Microsoft 365 Copilot Premium licence for whoever builds and uses the agent,
  access to the model in Power BI, and the admin setting **Fabric data available in M365 Copilot**. Outside the United
  States and the European Union, a Fabric administrator also allows Azure OpenAI processing outside the capacity's
  region.
- **What it does not do.** Learn documents no way to limit the capability to one model; the instructions name the
  model and ask the agent to prefer it. The capability reads and answers; it changes no Power BI content.

Sources: [Use Fabric IQ in Microsoft 365 Agent Builder](https://learn.microsoft.com/en-us/fabric/iq/connectors/agent-builder-overview)
(3 December 2026), [Declarative agent schema 1.9 for Microsoft 365 Copilot](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/declarative-agent-manifest-1.9)
(30 November 2026) and [Agent Registry in Microsoft 365 admin center](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/agent-registry-overview#upload-custom-agent)
(10 December 2026).

#### You have a data agent

Learn: "As part of the publish process, you can also make the agent available to the Agent Store in Microsoft Copilot
by selecting **Publish to Agent Store**." In Microsoft 365 Copilot you then chat with the agent, or type **@** and choose
it. The Hand-over line gives the agent's page in Fabric and the step: open the agent, select **Publish**, tick
**Publish to Agent Store** and select **Publish**. {{PRODUCT}} cannot do this step: Microsoft documents no API for it.

- **Microsoft's status: the data agent is GA** (Learn, Fabric data agent creation). Learn's page on Microsoft Copilot
  marks no preview.
- **What you need**, as Learn lists it: an F2 or higher capacity (or P1 or higher with Fabric enabled), the tenant
  settings for Copilot and Azure OpenAI, a Microsoft Copilot licence or Office 365 commercial subscription, a user
  licence for each person, and the agent and Copilot in the same tenant with the same sign-in. If the agent does not
  show, Learn says to ask your Microsoft 365 admin whether Copilot extensibility is on.
- Learn also says responses "might be sent outside of Fabric's compliance boundary or geographic region".
- `create_data_agent` is experimental in {{PRODUCT}}.

Sources: [Consume a data agent from Microsoft Copilot](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-microsoft-365-copilot)
(26 October 2026) and [Fabric data agent creation](https://learn.microsoft.com/en-us/fabric/data-science/concept-data-agent)
(11 May 2026).

#### You have an ontology

Learn: "Fabric data agents and ontologies can't answer questions in Copilot Chat without an explicitly published
Microsoft 365 agent." Two routes are documented:

- **A data agent with the ontology as a data source**, then published to the Agent Store (the route above). Give
  `create_data_agent` the ontology's name, `ontology="shop_ontology"`, and it adds the ontology as another data source
  beside the tables. The dry run says whether the ontology was found and whether {{PRODUCT}} built it from the same
  source and schema; without the ontology, the Create changes nothing. Learn: the ontology "provides semantic
  meaning but isn't the query execution endpoint." Microsoft's API takes no example
  queries for an ontology, so it gets none; Learn recommends the agent's preview runtime. **Microsoft's status:
  preview.** Source: [Use Ontology as context in Fabric data agent](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-ontology-sources)
  (10 December 2026).
- **The ontology's MCP server.** An MCP client, such as Visual Studio Code in agent mode, asks the ontology through its
  MCP URL. The Hand-over line gives the workspace id, the ontology id and the URL. **Microsoft's status: preview.** It
  needs an F2 or higher capacity, Service Principal is not supported, and Learn says the URL can change. The details
  are in [Fabric IQ: ask the ontology over MCP](/docs/build-from-a-plan/fabric-iq-the-same-graph-as-an-ontology#ask-the-ontology-over-mcp).

#### You build your own agent in Copilot Studio

An agent you build in Microsoft Copilot Studio can call {{PRODUCT}} itself as an MCP server, and you can publish it to
Teams and Microsoft 365 Copilot. The steps, as Microsoft documents them, are in
[Krusgraph in Copilot Studio](/docs/get-started/krusgraph-in-copilot-studio); the route from SAP Joule is in
[Copilot Studio, Joule and Krusgraph](/docs/get-started/copilot-studio-joule-and-krusgraph).

#### Sources

Microsoft Learn, read on 11 December 2026, with the date each page gives:
[Fabric IQ in Microsoft 365 Copilot Chat](https://learn.microsoft.com/en-us/fabric/iq/connectors/microsoft-365-copilot-overview) (15 September 2026),
[Use Fabric IQ in Microsoft 365 Agent Builder](https://learn.microsoft.com/en-us/fabric/iq/connectors/agent-builder-overview) (3 December 2026),
[Declarative agent schema 1.9 for Microsoft 365 Copilot](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/declarative-agent-manifest-1.9) (30 November 2026),
[Agent Registry in Microsoft 365 admin center](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/agent-registry-overview#upload-custom-agent) (10 December 2026),
[Consume a data agent from Microsoft Copilot](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-microsoft-365-copilot) (26 October 2026),
[Fabric data agent creation](https://learn.microsoft.com/en-us/fabric/data-science/concept-data-agent) (11 May 2026),
[Use Ontology as context in Fabric data agent](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-ontology-sources) (10 December 2026) and
[Use Ontology MCP Server (Preview)](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-mcp-server) (6 November 2026).

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft. Microsoft, Microsoft 365
Copilot, Microsoft Copilot, Copilot Studio, Microsoft Teams, Power BI, Visual Studio Code and Fabric IQ are trademarks
of the Microsoft group of companies.*

### What you can ask

Here is one example per tool. They are in the order a first session usually goes (list, plan, look at rows if needed, check, create, describe, query).

<!-- figure:replay -->
**A replay of {{PRODUCT}}'s answers**, shortened, on synthetic shop data:

1. *"How are the tables in my lakehouse connected?"* `plan_backend`: 7 tables, 6 with keys, 7 relationships.
2. *"Check the plan against the data."* `validate_plan`: keys 6 of 6 hold, links 7 of 7 hold, 1 open question.
3. *"Create an ontology from my shop data."* `create_ontology`: shop_ontology with 7 entity types and 7 relationship types.
4. *"Build a Power BI model from my lakehouse."* `create_semantic_model`: shop_model_live, 7 tables, Direct Lake, not refreshed yet.
<!-- /figure -->

- `list_workspaces`: *"Which Fabric workspaces can I see?"*
- `list_sources`: *"List the data sources in the demo workspace."*
- `list_tables`: *"Which tables are in demo_lh, schema shop?"*
- `plan_backend`: *"Plan a backend over demo_lh, schema shop."* Nothing is deployed. You get keys, relationships, the rule for each, ambiguous columns, suggested composite keys and an ER diagram. *"Treat order_id plus line_no as the key of order_items"* passes `keys`.
- `sample_rows`: *"Show me a few rows of orders."* Use it when a column's meaning is unclear before you decide on keys.
- `validate_plan`: *"Check the plan against the data."* Keys are counted for uniqueness and NULLs and relationships for orphans, over whole tables: up to 60 per call (200 at most), keys first, and the answer lists what it did not count. The [example on /check](/check?example=sample) shows what the answer looks like.
- `create_backend`: *"Create it as shop_api."* This creates the API for GraphQL item. If the name exists, it updates that item in place. It does a dry run first.
- `describe_backend`: *"What can I query in shop_api?"* You get the types, fields and relationship names a query uses.
- `query_graphql`: *"Using shop_api, which customers ordered a trail bike in October?"* The query is read-only. Relationships nest.
- `rayfin_connector`: *"Generate Rayfin connector entities for it."* You get TypeScript entity classes for Fabric Apps.
- `ontology_draft`: *"Draft a Fabric IQ ontology from demo_lh."* You get entity types, keys and relationship types with their rules, ready to import.
- `compare_semantic_model`: *"Compare our Sales model with the plan for demo_lh."* You see what the model lacks, what a rule or the data contradicts, and the measures it could add.
- `gold_views_draft`: *"Draft gold views for demo_lh, schema shop."* You get one materialized lake view per fact table over the silver tables, with data quality rules.
- `export_item_definitions`: *"Export what you would create, in Fabric's Git format."* You get the item folders to commit to your own repository.
- `review_plan`: *"Keep this review as a file: accept ship_to_id as the ship-to address, leave audit_log without a key, and run the checks."* You get a file to commit next to your code. Next time, ask *"Read back krusgraph-review.demo-lh.shop.json and tell me what changed."*

**Five first questions on a lakehouse nobody has documented** (each is useful on its own):

1. *"Read demo_lh, schema shop, as a graph: which tables are facts, which are dimensions, and what are the subject areas?"* (`analyze_schema`)
2. *"Plan the keys and relationships for schema shop and tell me which rule made each one."* (`plan_backend`)
3. *"Check that plan against the data: are the keys unique and do the references hold?"* (`validate_plan`)
4. *"Which columns look like they should point at another table but are in no relationship?"* (`suggest_relationships`)
5. *"Write the data dictionary for schema shop."* (`data_dictionary`; `dbt_schema` when the team tests with dbt)

#### When you do not get further

When the same thing stops you twice, another way in often helps more than the same question again. Find your situation,
and send the prompt with your own names in it. None of these prompts creates anything.

| What happens | What to try | A prompt you can send |
| --- | --- | --- |
| The workspace or lakehouse is not found | Choose from the names Fabric has | *"Show the lakehouses, warehouses and databases in the workspace demo and let me choose one."* |
| The schema has no tables | See which schemas are there | *"Show the schemas in demo_lh with their number of tables, and let me choose one."* |
| You have no access | Ask the workspace's admin: Viewer to read and plan, Contributor to create | *"Write a short message to our workspace admin asking for the Viewer role in the workspace demo."* |
| The capacity is paused | Ask the capacity's administrator, or try the sample meanwhile | *"Start Krusgraph on the sample shop and show me the check."* |
| A key repeats | See which rows share the key | *"Show how many rows in orders share the same key, and propose a fix."* |
| The key is still wrong | Try one more column in the key | *"Which columns together make each row in order_items unique? Suggest another key and count it."* |
| A link points at nothing | Count those rows, then decide the link | *"Show how many rows of the link from orders to customers point at nothing, and propose a fix."* |
| You have several drafts and are not sure of them | Check against the rows | *"Check the keys and links of the schema shop in demo_lh against the rows."* |
| The check runs out of time | Take a few tables at a time | *"Check only orders and order_items in demo_lh against the rows."* |
| You do not know where you are | Let the guided path show it | *"Start Krusgraph with the schema shop in demo_lh and show me which step I am on."* |

Sometimes waiting is right: when the answer says that there were too many calls, that the capacity is starting, or that
Fabric is still preparing the tables. The same question can then be asked again in a moment, with nothing changed.

What each error means is in [First-time errors](/docs/get-started/first-time-errors).

### From question to decision

**One business question, followed from Claude to a number in Power BI and back to the rows.** The question is
*"Which customers are we losing money on?"*, the one on [Business value](/docs/why/business-value). The data is the
synthetic shop sample: seven tables (customers, categories, products, addresses, orders, order_items and audit_log)
and no real names. Each step gives its status in the words of the [tool table](/docs/reference/tools).

The honest end first. The shop records what it sells (a quantity on each order line and a list price on each product),
not what it pays for what it sells. So {{PRODUCT}} can make "how much did each customer buy?" a number you can check,
but "losing money" needs a purchase price the shop does not have, and {{PRODUCT}} does not guess one.

#### 1. Ask in Claude

[Connect](/docs/get-started/connect) {{PRODUCT}} and type `start Krusgraph`. With no Fabric data of your own, type
*Show me on the synthetic shop sample* (`start` with `sample=true`). {{PRODUCT}} does not answer the question in one
call: it first makes sure the tables behind it join the way the answer assumes. On the sample, no Fabric is read and
nothing is created.

*Status:* `start` is experimental; its five steps ran live on 26 November 2026.

#### 2. Your data: the workspace, the source and the schema

On your own data, `start` lists the workspaces you can see, then the lakehouses, warehouses and mirrored databases,
then the schemas with their table counts. On the sample this step is skipped.

*Status:* reads only. `list_workspaces` and `list_sources` are available.

#### 3. Check: the map, the rows and the totals that double

- **The map.** 7 tables, 6 with a key, 6 relationships. Each relationship comes from rule R1 (the column is named
  after the table it points at). `audit_log` has no key and is reported, not given one.
- **The rows.** The sample has 272 rows; the six tables with a key hold 232 rows: 6 of 6 keys unique, 6 of 6 relationships hold, 0 orphans.
- **The totals that double.** There are 134 order_items rows over 60 orders. `products.list_price` summed over the
  joined order lines gives 22 610.90; once per product it is 1 666.60 (about 13.6x). For the question, what a customer
  bought is quantity × list price on each line, summed per customer, not a sum of the list price column after the join.

*Status:* `plan_backend` and `validate_plan` are available. More: [How relationships are inferred](/docs/concepts/how-relationships-are-inferred),
[Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled)

#### 4. Decide: what needs a person

`orders.ship_to_id` is named after no table, so no naming rule linked it. The check counted it: 60 of 60 values are
found in `addresses.address_id` (60 rows, 15 different values), and the next candidate, `customers`, has 35 of 60. You accept or reject the link;
{{PRODUCT}} does not decide it. For this question the customer is `orders.customer_id`; `ship_to_id` is where an order
went.

*Status:* `review_plan` is available and keeps each decision with its reason as a file. More: [Keep your
review](/docs/explore-and-check/keep-your-review).

#### 5. Dry run: what would be built

The dry run names what it would build and creates nothing: `shop_pipeline` (silver and gold notebooks and a pipeline
that runs them, then the check), `shop_model` (a Power BI semantic model in Direct Lake mode, 7 tables, 6
relationships), `shop_report`, and, if you choose them, `shop_api`, `shop_ontology` and `shop_agent`.

*Status:* reads only; the dry runs create nothing.

#### 6. Create, only on your confirmation

On the sample nothing can be created: the step says so and offers to start on your own data. On your own data,
{{PRODUCT}} creates only after the dry run and a second confirmation that names each item, with your own Fabric
permissions, and it deletes nothing.

*Status:* `create_pipeline`, `create_semantic_model` and `create_report` are available, each created live on
synthetic data; `create_data_agent` is experimental. More: [One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces),
[Permissions in plain words](/docs/krusgraph-for-fabric/permissions-in-plain-words).

#### 7. The number in Power BI

`create_report` draws one page from the model's own measures and columns: row counts, a chart by month, a bar chart
by the most-referenced dimension, and a table sorted by a measure with a total row. A plain sum of a header amount
copied onto lines is never drawn, and `left_out` says why. On the shop, the numbers say what each customer bought.
None of them is a margin.

*Status:* available. The page with visuals was created in Fabric on 7 November 2026; its look has changed since then and
is checked against Microsoft's published report schemas.

#### 8. Trace it back

- **`verify_build`** reads each item back and compares it with its dry run, by rules, not by AI. It counts each card
  of the report again from the rows with one SQL statement and puts that count beside the model's own number. What it
  could not read it marks as `not checked`, never as a match.
- **`lineage`** lists what builds on a table: APIs, semantic models and views, and data agents marked as not certain.
- **The review file** from step 4 says which decisions the number rests on, each with its reason.

*Status:* `verify_build` is experimental; `lineage` is available. More: [Review, check, then create](/docs/explore-and-check/review-check-then-create).

#### 9. The decision

A person decides. With the shop as it is, you can decide on what each customer bought, on numbers whose keys and links
were counted. You cannot yet decide which customers you lose money on, because the data holds no purchase price. Add a
table with the purchase price per product to the lakehouse and run `start` again: the plan links it by the same rules, or you
confirm the link, and the check counts it like the others. That run is not shown on the sample.

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft or Anthropic. Microsoft,
Microsoft Fabric and Power BI are trademarks of the Microsoft group of companies. Claude is a trademark of Anthropic.*

### Work with Krusgraph in Claude

**You build reports in Power BI and Fabric. Say what you need in your own words, and Claude picks the job.** The
plugin in the repository (`plugin/krusgraph`) has thirteen jobs for you, each a skill: a short instruction that says which
of {{PRODUCT}}'s tools to call, in which order, and where to stop and ask you.

| You say | You get |
| --- | --- |
| *"Why is this total too high?"* | The join that repeats the amount, how many rows it adds, and how to sum it instead |
| *"Which tables belong together?"* | The columns that link them, and how many rows each link holds for |
| *"What can I answer with this data?"* | Your questions in three lists: can answer, can answer with care, data is missing |
| *"Review my Power BI model."* | Where the model and the source disagree: missing links, wrong links, id columns that are summed |
| *"What data products can we build?"* | Groups of tables, one question each can answer now, and what each one lacks |
| *"Prepare the meeting about our data."* | One page: what is known, at most five decisions, and what is not checked |
| *"Get these tables ready for a report."* | A dry run of the cleaned tables, the model and the report, and a create only after your yes |
| *"Explain this model to a new colleague."* | A short tour: the tables to know first, how they connect, what to watch out for |
| *"What changed since last time?"* | New and removed tables, columns and links since your last review file |
| *"Match our customers across two systems."* | How many are in both, in one only or used twice. Nothing is merged |
| *"Make my model ready for Copilot."* | What to fix first, drafts of topics and AI instructions, and the questions the model's owner must answer |
| *"Hand over the documentation."* | A data dictionary and a review file, with the counts and the open questions |
| *"Check before I create anything."* | Go or not yet, with the reasons, and what would be replaced |

You can ask in Swedish or German too, for example *"Varför är summan för hög?"* and *"Welche Tabellen gehören
zusammen?"*.

**What every job does.**

- It reads with your own Microsoft sign-in. You see what you may already see in Fabric.
- It shows names and counts, and row values only when you ask for them.
- It says what was counted and what was not.
- It creates nothing before a dry run and a yes from you that names the item.
- It ends with one answer and one next step.

**A worked example, on the invented shop.** No Fabric is needed for this one.

You: *"Show me on the sample shop: why is the total of list prices too high?"*

Claude calls `start(sample=true, step="check")`. The answer has this line, counted by {{PRODUCT}}:

> products.list_price summed over the joined order_items rows: 22 610.90; once per products row: 1 666.60 (about 13.6x).

Claude then says something like: *"The list price sits once per product, but the join repeats it on every order line. So
each product is counted once per line it was sold on. Sum the price per product first, or sum quantity times price on
the order lines. Next step: tell me the workspace and the tables, and I count the same thing on yours."*

**When something is in the way.** If the capacity is paused or the sign-in fails, nothing is counted, and the answer
says so and who can fix it ([First-time errors](/docs/get-started/first-time-errors)). If the check ran out of time, the
answer says how many checks are left.

**What a job may lack.** A server can leave tools out of its list. Each skill says what it does without them. Matching
customers needs a tool that is off unless the operator turns it on. Without it, the skill says that the match is not counted.
The drafts of topics for Copilot are off in the same way.

**Add it.** In Claude Code: `/plugin marketplace add Krusmaster/fabric-backend`, then
`/plugin install krusgraph@krusgraph`. In Claude on the web: zip the folder `plugin/krusgraph` and upload it under
Customize > Plugins. Then [connect](/docs/get-started/connect) {{PRODUCT}} and sign in with your work account. The plugin
is not in Anthropic's plugin directory. {{PRODUCT}} is independent and not affiliated with Anthropic or Microsoft.

### First-time errors

These are the errors a new user usually meets first. The table gives the `kind` the tool answers with and exactly
what to do. Every such answer carries a link to this section in its `hint`. An answer has three fields: `error`
(what happened, in plain words), `kind` (the code in the table) and `hint` (what fixes it). Stopped before any tool
answered, at the sign-in itself? See the box under [Connect](/docs/get-started/connect).

| `kind` | What happened | What to do, in order |
| --- | --- | --- |
| `sign_in` | The connector has no valid sign-in for this request (expired, revoked, or never completed) | In Claude: **Customize → Connectors → Yours → Reconnect** on {{PRODUCT}}, and finish the Microsoft sign-in with your work account. In another MCP client, sign in again there. If it loops, your organisation requires multi-factor authentication for new apps. Complete it when asked. |
| `mfa` | Your organisation's sign-in policy (multi-factor authentication or Conditional Access) stopped the sign-in for this app | Sign in again in your MCP client (in Claude: **Reconnect**, as for `sign_in`) and complete the extra step when Microsoft asks. Still stopped? Your Entra admin can see in the Entra sign-in logs which policy applied ([Learn](https://learn.microsoft.com/entra/identity/conditional-access/troubleshoot-conditional-access)). |
| `consent` | Your Microsoft Entra organisation has not approved the app (Entra AADSTS65001), or the tool needs a permission the app has not been granted | Send your Entra admin [the text below](#the-text-for-your-administrator); the answer carries the same text in `message_to_admin`, and the link alone in `approval_link`. It opens Microsoft's own page. After they click **Accept**, disconnect and reconnect the connector. For `create_semantic_model`, `create_ontology`, `create_data_agent`, `create_silver_notebook` and `create_drift_monitor` the answer names the missing scope (such as `Item.ReadWrite.All` or `SemanticModel.ReadWrite.All`). The operator adds that permission to the app. The dry runs work meanwhile. |
| `no_access` | You can sign in, but this workspace or item is not shared with you (HTTP 403) | Ask the workspace owner for a role on the workspace. **Viewer** is enough for everything that reads and plans. **Contributor** is needed for `create_backend`, `create_views` and the other creating tools. Then run the same request again. `list_workspaces` shows what you can see. Not your workspace to ask about? *start Krusgraph with the sample* shows the path meanwhile. |
| `capacity` | The workspace has no active Fabric capacity. The answer's `capacity_case` says which: `not_active` (the workspace is on a capacity that is paused or suspended; another capacity may well be active) or `no_capacity` (it is on none) | Two fixes, in the answer's `fixes` with who does each. **Resume that capacity**: its administrator, in the Azure portal, **Microsoft Fabric → the capacity → Resume** (this restarts its billing; [Learn](https://learn.microsoft.com/fabric/enterprise/pause-resume)). Or **assign the workspace to an active capacity**: a workspace admin who is also admin or contributor on that capacity, **Workspace settings → Workspace type → Edit** ([Learn](https://learn.microsoft.com/fabric/fundamentals/create-workspaces#reassign-a-workspace-to-a-different-capacity)), or the call to copy, `POST /v1/workspaces/{id}/assignToCapacity` with `{"capacityId": "…"}` ([Learn](https://learn.microsoft.com/rest/api/fabric/core/workspaces/assign-to-capacity)), sent by that person with their own sign-in. A trial capacity is enough. {{PRODUCT}} never resumes or assigns a capacity. Lakehouse SQL endpoints answer again a minute after the capacity is up. |
| `schema_not_found` | The schema has no tables for this sign-in | A lakehouse without "Lakehouse schemas" has everything in `dbo`. One created with schemas has them by name (`list_tables` with another schema). Tables created minutes ago are not in the SQL analytics endpoint yet. Open the endpoint in Fabric, refresh its metadata, then try again. |
| `sql_sign_in` | The SQL analytics endpoint refused the token | Reconnect the connector. If it persists, the account lacks access to the item itself. Share the lakehouse or warehouse, not only the workspace. |

#### The text for your administrator

For the kind `consent` without a `scope`: Microsoft Entra answered that nobody has approved {{PRODUCT}} for you yet. An
administrator's approval covers everyone in the organisation. Microsoft also lets people approve an app for themselves,
"only in organizations where user consent is allowed for the application and for the set of permissions the application
requires" ([Learn](https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/user-admin-consent-overview)); the
error does not say which holds in yours. Copy this into an e-mail or a chat. You send it yourself:

{{ACCESS_ADMIN_NOTE}}

The same text as an e-mail with a copy button: [/start](/start#it-email).

Other kinds (`not_found`, `timeout`, `throttled`, `bad_input`, …) are explained in the answer itself, and each has
a section on [When a call fails](/docs/reference/when-a-call-fails). Their answers use the same three fields. Two that a first session can meet: `source_not_ready` (Fabric is still provisioning the SQL
analytics endpoint of a new source; wait a minute and try again) and `unsupported` (the item is not a lakehouse,
warehouse, SQL database or mirrored database; choose one of those as the source).

**What is missing?** Before the guided path (`start`) reads any table, its answer carries a block `missing`: one row
per need (a capacity for the workspace, whether it is active, a lakehouse, warehouse or mirrored database, lakehouse
schemas, your organisation's consent), each `ok`, `missing` or `not verified`, with who fixes it, the click path, the
Learn link and, where Learn documents an API, the call to copy. When something blocks reading, the step says it first.
It only reads, with the permissions the connector already has. Whether an assigned capacity is active is `not verified`
until the first read of the tables: the connector does not ask for `Capacity.Read.All`.

Two more that a first-time user of the Krusgraph item in Fabric can meet:

| You see | What happened | What to do |
| --- | --- | --- |
| Krusgraph keeps loading in Fabric (or `ERR_SSL_VERSION_OR_CIPHER_MISMATCH` for `workload.krusgraph.com`) | A corporate web filter blocks a domain it does not know yet; the server supports TLS 1.2 and 1.3 | Ask your IT department to allow `workload.krusgraph.com` and `krusgraph.com` on port 443 (TLS 1.2 or later): [Network: hosts to allow](/it#network). Then reload the Fabric tab. |
| `schema_ambiguous` | Two schemas in the lakehouse differ only by case (`Shop` and `shop`) | Type the schema exactly as one of the names the answer lists. A schema typed in another case than the only one that exists is read under the lakehouse's spelling, and the answer says which name was used (`schema_used`). |

### Use {{PRODUCT}} in your own notebook

The other pages here ask {{PRODUCT}} in a chat. This page is for a data engineer who would rather write Python: you
import the same engine in a Fabric notebook, read a plan of your lakehouse, count it on your rows and draft from it. You
need no account with us, and no step here calls {{DOMAIN}}.

**What has been run.** The code on this page ran on 27 December 2026 on a local Spark with synthetic tables, and a test
runs it again on every change.

#### Choose the notebook

The package needs Python 3.12 or later:

| Notebook | Python | Can it install the package? |
| --- | --- | --- |
| PySpark, Fabric Runtime 2.0 (the default for new workspaces) | 3.13 | Yes |
| Python notebook without Spark, kernel 3.12 (the default) | 3.12 | Yes. It reads through SQL: see the full guide |
| PySpark, Fabric Runtime 1.3 | 3.11 | No. The installation stops |

What to do on another runtime: [Choose the notebook]({{GITHUB}}/blob/main/docs/USE-IN-A-NOTEBOOK.md#1-choose-the-notebook).

Microsoft Learn, read on 27 December 2026:
[runtimes](https://learn.microsoft.com/en-us/fabric/data-engineering/runtime) and
[Python notebooks](https://learn.microsoft.com/en-us/fabric/data-engineering/using-python-experience-on-notebook).

#### 1. Install

Attach your lakehouse to the notebook, and put this in the first cell:

```python
%pip install "fabric-backend[deploy] @ https://github.com/Krusmaster/fabric-backend/archive/<commit>.zip"
```

Replace `<commit>` with the full id of a commit from the
[list on GitHub](https://github.com/Krusmaster/fabric-backend/commits/main). The same id gives the same code each time.
The package is not on PyPI, and the download is about 265 MB. For a pipeline or for several notebooks, install it in a
Fabric environment instead; the full guide shows how.

#### 2. Read a plan

This reads the names and types of tables and columns, no rows, and creates nothing:

```python
import fabric_backend as fb

p = fb.plan_from(spark=spark, schema="shop")
print(p.summary())
```

On the synthetic shop it prints:

```text
7 tables, 6 with keys, 6 relationships
no key (query only; can reference others, cannot be referenced): audit_log
```

Leave `schema` out for a lakehouse without schemas. The keys and relationships come from names, each with its rule
([How relationships are inferred](/docs/concepts/how-relationships-are-inferred)). A name can be wrong, so correct the
plan, then count it.

#### 3. Correct it

Say what you know. Here a column that is named after no table points at the addresses:

```python
my_keys = {"order_items": ["order_id", "line_no"]}
my_links = [{"source": "orders", "source_cols": ["ship_to_id"],
             "target": "addresses", "target_cols": ["address_id"]}]

p = fb.plan_from(spark=spark, schema="shop", keys=my_keys, confirmed=my_links)
print(p.summary())
```

#### 4. Count it on your rows

```python
from fabric_backend import evidence, in_notebook

run_sql = in_notebook.spark_sql(spark)
checks = evidence.validate(p, run_sql)
print(checks["summary"])
for c in checks["keys"] + checks["relationships"]:
    print(c.get("table") or f"{c['source']} -> {c['target']}", "|", " + ".join(c["columns"]), "|", c["verdict"])
```

The first line for the synthetic shop is `6 of 6 keys unique, 7 of 7 relationships hold without orphans`. An orphan is a
row that points at something that is not there. The counts read whole tables, so on large ones they use capacity.

#### What comes next

The [full guide in the repository]({{GITHUB}}/blob/main/docs/USE-IN-A-NOTEBOOK.md) goes on with drafts of a semantic
model, silver and gold code and an ontology, files in the lakehouse, the Python notebook without Spark, creating an API
for GraphQL with a dry run first, permissions, what leaves the notebook, and what to do when something stops.

Take the [hosted connector](/docs/get-started/connect) instead when you would rather ask in a chat, are on Runtime 1.3,
or want the model, the report, the ontology and the pipeline created for you, each after a dry run. Both use the same
rules.

What the licence lets you do: [Licensing]({{GITHUB}}/blob/main/docs/LICENSING.md).

### Videos

Short films on what {{PRODUCT}} does for you. We find the links between your systems, and from that you easily create items, artifacts and data products to use in Power BI.

Every film here has captions and a transcript, and nothing loads until you press play. The films use synthetic data, and their voice and music are made with AI. {{PRODUCT}} is independent and not affiliated with Microsoft or Anthropic.

#### The Krusgraph app

<!-- figure:videos-app-film -->
The Krusgraph app, 52 seconds: Choose one or several lakehouses and schemas, see how the tables connect, decide what is unclear, and create the items you want: an API for a website, a data agent that answers questions, or tables another system reads. [Film](/static/media/krusgraph-app-film-en.mp4) · [Captions](/static/media/krusgraph-app-film-en.vtt). Fabric 2.0 is our name for intent-driven data engineering. Voice and music made with AI. Krusgraph is independent and not a Microsoft product. {{APP_FILM_LINE}}
<!-- /figure -->

{{#IF CLIENT_REGISTRATION}}#### Krusgraph in Claude

Six tutorials of about 40 seconds. Each one connects {{PRODUCT}} in Claude, types *Start Krusgraph* and shows one result. The steps in words are on [Connect](/docs/get-started/connect) and [/start](/start).

<!-- figure:videos-tutorial-keys-and-joins -->
See how your lakehouse tables connect, 43 seconds: Connect Krusgraph in Claude, start it, pick a lakehouse, and see each link with its rule, counted on the rows. [Film](/static/media/krusgraph-tutorial-keys-and-joins.mp4) · [Captions](/static/media/krusgraph-tutorial-keys-and-joins.en.vtt). Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic.
<!-- /figure -->

<!-- figure:videos-tutorial-doubled-totals -->
Catch a doubled Power BI total, 43 seconds: Start Krusgraph in Claude and let the check show where a join would repeat an amount, before a report does. [Film](/static/media/krusgraph-tutorial-doubled-totals.mp4) · [Captions](/static/media/krusgraph-tutorial-doubled-totals.en.vtt). Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic.
<!-- /figure -->

<!-- figure:videos-tutorial-model-and-report -->
A semantic model and a Power BI report, 43 seconds: From a checked plan to a semantic model and a report in one conversation: a dry run first, then your yes. [Film](/static/media/krusgraph-tutorial-model-and-report.mp4) · [Captions](/static/media/krusgraph-tutorial-model-and-report.en.vtt). Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic.
<!-- /figure -->

<!-- figure:videos-tutorial-graphql-api -->
An API for GraphQL on your lakehouse, 41 seconds: Ask for the API, read the dry run, and say yes: the API for GraphQL is created in Fabric. [Film](/static/media/krusgraph-tutorial-graphql-api.mp4) · [Captions](/static/media/krusgraph-tutorial-graphql-api.en.vtt). Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic.
<!-- /figure -->

<!-- figure:videos-tutorial-ontology -->
A Fabric IQ ontology from your lakehouse, 42 seconds: Ask for the ontology, read the dry run, and say yes; your admin turns on ontology items first. [Film](/static/media/krusgraph-tutorial-ontology.mp4) · [Captions](/static/media/krusgraph-tutorial-ontology.en.vtt). Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic.
<!-- /figure -->

<!-- figure:videos-tutorial-data-agent -->
A Fabric data agent that knows your tables, 40 seconds: A data agent with your checked plan as its instructions, created in Fabric after the dry run and your yes. [Film](/static/media/krusgraph-tutorial-data-agent.mp4) · [Captions](/static/media/krusgraph-tutorial-data-agent.en.vtt). Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic.
<!-- /figure -->{{/IF}}

#### Krusgraph for Fabric

Krusgraph for Fabric is in public preview. Two short films on the item in a Fabric workspace; more of it is on [What the Krusgraph item does](/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does).

<!-- figure:videos-workload-keys-and-links -->
Find the keys and links in Fabric, 43 seconds: In your workspace, add Krusgraph, choose a lakehouse, and let the check count every key and link. It only reads. [Film](/static/media/krusgraph-workload-keys-and-links.mp4) · [Captions](/static/media/krusgraph-workload-keys-and-links.en.vtt). Krusgraph for Fabric is in public preview. Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft.
<!-- /figure -->

<!-- figure:videos-workload-decide -->
You decide, then the dry run, 43 seconds: Accept or reject each key and link with its rule and its count; the dry run shows what would be built, and nothing is created yet. [Film](/static/media/krusgraph-workload-decide.mp4) · [Captions](/static/media/krusgraph-workload-decide.en.vtt). Krusgraph for Fabric is in public preview. Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft.
<!-- /figure -->

#### Explainers on these docs

Each explainer plays at the top of its docs page or where the page reaches its subject, with captions in the player.

- [The short version](/docs/concepts/the-short-version), 43 seconds: from your tables to a checked plan, a dry run, your yes and what was built.
- [How relationships are inferred](/docs/concepts/how-relationships-are-inferred), 44 seconds: how a named rule links two tables, and what is never guessed.
- [Review, check, then create](/docs/explore-and-check/review-check-then-create), 43 seconds: read the plan, count it against the rows, then create after a dry run.
- [After the build: verify what was built](/docs/explore-and-check/review-check-then-create), 47 seconds: verify_build reads each item back and compares it with the dry run, by rules, not by AI.
- [Keep your review](/docs/explore-and-check/keep-your-review), 48 seconds: one file with the plan, your decisions and the checks, for your own repository.
- [Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled), 42 seconds: three invoices, their lines, and the total that doubles.
- [Krusgraph for Fabric](/docs/krusgraph-for-fabric), 43 seconds: the same engine as an item in Fabric, Krusgraph.
- [Data products](/docs/concepts/data-products), 42 seconds: what a data product is, and the domains and contracts drafted from your plan.
- [How Krusgraph uses graph theory](/docs/concepts/how-krusgraph-uses-graph-theory), 40 seconds: tables as nodes, relationships as edges, and what the graph tells you.
- [Under the hood: the graph algorithms](/docs/concepts/how-krusgraph-uses-graph-theory), 49 seconds: shortest and safest join paths, roles by degree, and one active path per pair.
- [Ontologies](/docs/concepts/ontologies), 41 seconds: business names for your tables, and a Fabric IQ ontology from the same checked plan.
- [One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces), 42 seconds: five Fabric pieces from one plan, each after a dry run and your yes.
- [The data agent](/docs/build-from-a-plan/one-plan-five-fabric-pieces), 48 seconds: a Fabric data agent with the checked plan as its instructions.
- [Before a change: lineage and drift](/docs/build-from-a-plan/one-plan-five-fabric-pieces), 46 seconds: what builds on a table, and the nightly drift monitor.
- [Use with Lovable](/docs/build-from-a-plan/use-with-lovable), 41 seconds: a Lovable app on your Fabric tables, through an API for GraphQL.
- [What it accesses](/docs/hosting-and-permissions/what-it-accesses), 41 seconds: your own sign-in, counts instead of values, and no table contents stored.
- [What is an MCP server for Microsoft Fabric?](/docs/answers/what-is-an-mcp-server-for-microsoft-fabric), 42 seconds: what MCP is, and what an MCP server for Fabric does.
- [From business to builder](/docs/concepts/the-short-version), 54 seconds: keys, joins and doubled totals, for someone who knows the business but not SQL.
- [The API for GraphQL from any MCP client](/docs/build-from-a-plan/use-with-lovable), 55 seconds: create_backend, describe_backend and query_graphql from an MCP client, on OneLake.
- [Under the hood: a call from Claude](/docs/answers/what-is-an-mcp-server-for-microsoft-fabric), 55 seconds: how Claude signs you in, calls a tool and reads the answer, step by step.
- [Why a graph, and why GraphQL](/docs/concepts/how-krusgraph-uses-graph-theory), 55 seconds: REST call after call, one nested GraphQL query, and the relationships the API needs.

Also on this site: the [overview film](/docs) (45 seconds), [Why Krusgraph](/docs/why) (42 seconds), [the vision in four films](/docs/why/vision) (about 45 seconds each), [Match records across systems](/docs/explore-and-check/match-records-across-systems) (45 seconds), [Shared ontology](/docs/build-from-a-plan/shared-ontology) (34 seconds), [the SAP film](/sap) (56 seconds) and
[Krusgraph for migration](/docs/concepts/krusgraph-for-migration) (two films, 90 and 107 seconds, each with its transcript).

#### Fabric explained, on YouTube

A series of 3-minute explainers on Microsoft Fabric itself, published on YouTube, one part a day. The links open YouTube, which has its own privacy terms; nothing from YouTube loads on this page.

1. [What is Microsoft Fabric?](https://www.youtube.com/watch?v=vz2VJRxnCCg) One platform, as a map.
2. [Capacity and CUs](https://www.youtube.com/watch?v=5NfU7x3XKtU) What a capacity is, and pausing it.
3. [OneLake](https://www.youtube.com/watch?v=orAPF_QlJ4I) One data lake for the whole organization.
4. [OneLake shortcuts](https://www.youtube.com/watch?v=W0DC5wNHtds) Use data without copying it.

### Frequently asked questions

Questions a data engineer or a Fabric administrator asks before trying Krusgraph. Each answer is a few sentences taken
from the page it links to, and where the answer is "not yet", it says so. Questions about a table or a total that
looks wrong are under [Answers](/docs/answers).

#### We already have Copilot and Fabric IQ. What does Krusgraph add?

Krusgraph does the step before them: it proposes keys and relationships by named rules, counts them on your rows, and
builds Fabric items from the plan you reviewed, among them an ontology for Fabric IQ and a data agent ([Fabric IQ: the
same graph as an ontology](/docs/build-from-a-plan/fabric-iq-the-same-graph-as-an-ontology)). The ontology is a Fabric
preview and the data agent is experimental ([Known limitations](/docs/reference/known-limitations)). If you already have a
semantic model whose relationships somebody has gone through, Krusgraph adds little ([When you do not need
Krusgraph](/docs/concepts/when-you-do-not-need-krusgraph)).

#### What happens when a proposed key or relationship is wrong?

Every key and relationship names the rule that produced it, and a column that could point at two tables is reported,
never guessed ([How relationships are inferred](/docs/concepts/how-relationships-are-inferred)). Before anything is
built, `validate_plan` counts the proposals on your rows: empty values and duplicates in a key, references with no
matching row, and a total that would double in a join
([Two ways in, one plan](/docs/get-started/two-ways-in-one-plan)). After a build, `verify_build` reads each item back
and compares it with its dry run, and what it could not read it marks as `not checked`
([From question to decision](/docs/get-started/from-question-to-decision)). Krusgraph does not read the DAX of your
measures and does not look at a report, so it cannot say why a total in a report is off
([Why is the total not the sum of the rows?](/docs/answers/total-is-not-the-sum-of-the-rows)).

#### Our tables in Fabric come from SAP. Does Krusgraph know VBAK, VBAP and the tables around them?

For SAP tables Krusgraph uses its SAP pack: the keys and relationships of order-to-cash, procure-to-pay, finance and
pricing conditions, each citing a public SAP page, written for raw ECC and S/4HANA table names such as `VBAK`, `vbak` or
`sap_vbak` ([SAP on Fabric](/docs/concepts/sap-on-fabric)). Other naming is not recognised yet. A pack is a sourced
suggestion, not proof, so `validate_plan` counts its relationships on your rows like any other.

#### Which sources in Fabric does it read: a lakehouse, a warehouse, a SQL database?

Lakehouses are the tested source, read through the SQL analytics endpoint. Warehouses and Fabric SQL databases are read
the same way and are experimental, and so are mirrored databases ([Sources](/docs/concepts/sources)). Krusgraph for Fabric
needs a workspace on a Fabric capacity and does not run on Power BI Pro alone ([Add it to your
Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)).

#### Do I need an AI assistant to use Krusgraph?

No. Krusgraph for Fabric is an item in your workspace where you click through the steps in Fabric's own editor; it is
in public preview and is published to an organisation's tenant on request
([Two ways in, one plan](/docs/get-started/two-ways-in-one-plan)). The MCP server gives an AI assistant the same
rules, the same plan and the same checks in a chat ([Connect](/docs/get-started/connect)). With nothing connected,
[/check](/check) reads a list of columns or CSV or Excel exports in your browser, with no account
([Overview](/docs)).

#### What does our Entra administrator approve, and which workspace role do I need?

An administrator consents to the Entra app for the tenant. The app asks for delegated permissions only, so every call
runs as the signed-in person and Krusgraph can read and create only what that person can
([What it accesses](/docs/hosting-and-permissions/what-it-accesses)). On the workspace, Viewer is enough to read and
plan, and Contributor is needed to create ([First-time errors](/docs/get-started/first-time-errors)). Nothing is run
or scheduled unless you ask: notebooks and pipelines are created, not started
([Known limitations](/docs/reference/known-limitations)).

#### Does it change anything in my workspace, and can it delete items?

Every creating tool is a dry run until you pass `dry_run=false`; then it creates or updates only the item named in the
call, and never deletes ([What it accesses](/docs/hosting-and-permissions/what-it-accesses)). In Krusgraph for Fabric,
only **Delete from Fabric** on the data product page removes items: only items that item built, after a dry run and
the data product's name typed by you ([Known limitations](/docs/reference/known-limitations)).

#### How do we take the access away again?

Your Entra administrator revokes the admin consent or deletes the enterprise application. After either step no new
tokens are issued for the app, and a token already issued runs out within 60 to 90 minutes
([Stop using Krusgraph](/docs/hosting-and-permissions/stop-using-krusgraph)). Each person can also disconnect the
connector in their own AI client. The items Krusgraph built are ordinary Fabric items in your workspace and stay until
you delete them.

#### Does Krusgraph have an ISO 27001 certificate, a SOC 2 report or a penetration test?

No. The hosted service has no service level agreement and no certification
([Known limitations](/docs/reference/known-limitations)). [Security and data](/trust#what-is-and-is-not-in-place) lists
each one: ISO/IEC 27001 is not held, and the self-assessment that exists is not a certification; SOC 2 is not held;
a penetration test has not been done.

#### How does it treat columns that hold personal data?

A column whose name looks like personal data (a person's name, e-mail, telephone, national identity number, address or
birth date) is flagged from the name alone, never from the values. By default `sample_rows` returns those values as
`***`, `answer_query_draft` and `gold_views_draft` leave the columns out, and `show_personal_data=true` shows them
([What it accesses](/docs/hosting-and-permissions/what-it-accesses)). Because only the name is read, a column with an
unusual name is not masked ([Known limitations](/docs/reference/known-limitations)).

## Connect an AI tool

{{PRODUCT}} is a remote MCP server. An AI tool that can add a remote MCP server over HTTPS and sign in with OAuth can
use it: you add one address, sign in with your Microsoft work account, and type *start Krusgraph*. Every call then runs
with your own Fabric permissions, and nothing is created before a dry run and your yes.
{{#IF NO_CLIENT_REGISTRATION}}
**This server has no client registration switched on**, so AI tools that register themselves cannot sign in to it.
Claude can: see [Connect](/docs/get-started/connect). The pages for the other tools are on a server where it is on,
such as krusgraph.com.
{{/IF}}{{#IF CLIENT_REGISTRATION}}
The address for every tool on these pages is `{{CONNECT_URL}}`.

Pick your tool:

| Tool | Where you add {{PRODUCT}} | Page |
| --- | --- | --- |
| Claude | A custom connector | [Connect](/docs/get-started/connect) |
| ChatGPT and Codex | ChatGPT: Plugins, *Add custom MCP server*. Codex: `codex mcp add` | [Connect Krusgraph to ChatGPT and Codex](/docs/connect/chatgpt) |
| Cursor | `mcp.json` | [Connect Krusgraph to Cursor](/docs/connect/cursor) |
| GitHub Copilot in VS Code | *MCP Servers*, *Add Server* | [Connect Krusgraph to GitHub Copilot](/docs/connect/github-copilot) |
| Microsoft Copilot Studio | The agent's *Tools* page | [Krusgraph in Copilot Studio](/docs/get-started/krusgraph-in-copilot-studio) |
| Grok | grok.com/connectors | [Connect Krusgraph to Grok](/docs/connect/grok) |
| Le Chat (Mistral) | *Connectors*, *Custom MCP Connector* | [Connect Krusgraph to Le Chat](/docs/connect/le-chat) |
| Qwen Code | `qwen mcp add` | [Connect Krusgraph to Qwen Code](/docs/connect/qwen-code) |
| Lovable | *Connectors*, *Add custom*, *MCP server* | [Connect Krusgraph to Lovable](/docs/connect/lovable) |

Another MCP client that adds a remote server by URL and signs in with OAuth uses the same address:
[Other MCP clients](/docs/get-started/other-mcp-clients).

**The sign-in is the same in every tool.** The tool opens {{PRODUCT}}'s approval page in your browser. It shows the
name the tool gave itself and the address the answer goes to. Choose **Allow and sign in with Microsoft**, then sign
in with the work account you use for Fabric. The first sign-in in an organisation may need an Entra admin's consent,
given once ([for your IT admin](/start#it-admin)). {{PRODUCT}} asks for no API key, client ID or secret.

**What you need in Fabric.** Access to the workspace you want to use (**Viewer** is enough to read and plan,
**Contributor** to create), tables in a lakehouse, warehouse, SQL database or mirrored database, and a Fabric
capacity; a trial is fine. No Fabric data yet? Type *start Krusgraph with the sample* to see the path on a synthetic
shop; the sign-in above comes first. With no work account, [the guided demo](/check?example=sample&guide=1) needs no
sign-in.

**If something stops.** A tool that cannot complete a call answers with a `kind` and a `hint`:
[First-time errors](/docs/get-started/first-time-errors) has each one with what to do, and who does it.

Each page gives the steps as the tool's own documentation describes them, with the pages and the date they were read.
A tool's menus can change between versions; when a menu has moved, the tool's own page has the current name.

*{{PRODUCT}} is independent and not affiliated with, endorsed by or sponsored by any of the companies behind the
tools named on these pages. Their names are trademarks of their owners.*

### Connect Krusgraph to ChatGPT and Codex

**Use {{PRODUCT}} from ChatGPT or from Codex.** Add {{PRODUCT}} as a custom MCP server, sign in with Microsoft, and
ask in the chat.

#### Before you start

- **ChatGPT:** OpenAI's help article says custom MCP server connections are available for ChatGPT Business and
  Enterprise/Edu, on ChatGPT on the web. On Business, only admins and owners create custom apps for the workspace; on
  Enterprise/Edu, admins can let members create them.
- **Codex:** the Codex command-line tool.
- **Fabric:** access to the workspace and a capacity ([what you need](/docs/connect)).

#### Add Krusgraph in ChatGPT

1. In ChatGPT on the web, go to **Plugins**, select **+** and choose **Add custom MCP server**.
2. Give it a name, `{{PRODUCT}}`, and as the server's address enter `{{CONNECT_URL}}`.
3. As authentication, choose **OAuth**. If ChatGPT asks how to register, choose dynamic client registration. There is
   no client ID or secret to enter.
4. Read the risk warning ChatGPT shows for a custom server and confirm it.

The first time a {{PRODUCT}} tool is used, ChatGPT starts the sign-in: {{PRODUCT}}'s approval page, then Microsoft's
sign-in with your work account. Then type *start Krusgraph* in a new chat.

#### Add Krusgraph in Codex

```
codex mcp add {{PRODUCT_LOWER}} --url {{CONNECT_URL}}
codex mcp login {{PRODUCT_LOWER}}
```

`codex mcp login` opens your browser for {{PRODUCT}}'s approval page and Microsoft's sign-in. The answer goes to a
program on your own computer, so the approval page comes back at each new sign-in. Then ask Codex: *start Krusgraph*.

#### If something stops

| You see | What to do |
| --- | --- |
| Microsoft says an administrator's approval is needed | Your Entra admin approves {{PRODUCT}} once for the organisation: [for your IT admin](/start#it-admin). |
| {{PRODUCT}}'s page says the redirect address is not registered | Remove the server in ChatGPT and add it again with dynamic client registration. Still there? Tell us what the page said ({{CONTACT}}). |
| A tool answers with `kind` `consent`, `no_access` or `capacity` | See [First-time errors](/docs/get-started/first-time-errors). |

#### Sources

Read on 21 December 2026:
[Connecting custom MCP servers in ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) (OpenAI Help Center),
[Authentication](https://developers.openai.com/plugins/build/auth) (OpenAI for developers),
[Model Context Protocol](https://developers.openai.com/codex/mcp) (Codex documentation) and
[the `codex mcp` commands](https://github.com/openai/codex/blob/main/codex-rs/cli/src/mcp_cmd.rs) in Codex's source.

*{{PRODUCT}} is independent of ChatGPT and Codex and not affiliated with, endorsed by or sponsored by OpenAI. ChatGPT
and Codex are trademarks of their owner.*

### Connect Krusgraph to Cursor

**Use {{PRODUCT}} from Cursor's agent.** Add one entry to `mcp.json`, sign in with Microsoft, and ask.

#### Before you start

- **Cursor**, the desktop app.
- **Fabric:** access to the workspace and a capacity ([what you need](/docs/connect)).

#### 1. Add Krusgraph

In `~/.cursor/mcp.json` (for all your projects) or `.cursor/mcp.json` in a project, add:

```json
{"mcpServers": {"{{PRODUCT_LOWER}}": {"url": "{{CONNECT_URL}}"}}}
```

#### 2. Sign in with Microsoft

Open Cursor's MCP settings and sign in to `{{PRODUCT_LOWER}}`. Your browser opens {{PRODUCT}}'s approval page, then
Microsoft's sign-in with your work account. The answer goes to a program on your own computer, so the approval page
comes back at each new sign-in.

#### 3. Start Krusgraph

In the agent chat, type *start Krusgraph*. The first answer is the choice of a Fabric workspace.

#### If the sign-in stops on the redirect address

{{PRODUCT}} accepts only https and local (`http://localhost`, `http://127.0.0.1`) redirect addresses. Cursor
registers a `cursor://` address next to those; {{PRODUCT}} leaves that one out and keeps the others. An older Cursor
build that registers only the `cursor://` address is refused. Cursor's documentation lets you give a client ID
instead, with `http://localhost:8787/callback` as the desktop app's redirect address. Register Cursor once with that
address:

```
curl -s {{CONNECT_URL_OAUTH}}/register -H 'Content-Type: application/json' -d '{"client_name": "Cursor", "redirect_uris": ["http://localhost:8787/callback"]}'
```

and give Cursor the `client_id` from the answer:

```json
{"mcpServers": {"{{PRODUCT_LOWER}}": {"url": "{{CONNECT_URL}}", "auth": {"CLIENT_ID": "<the client_id>"}}}}
```

This needs dynamic registration on the server (on at krusgraph.com; a server you host yourself has it off unless
`KRUSGRAPH_CLIENT_REGISTRATION_DCR=1`).

#### Sources

Read on 21 December 2026: [Model Context Protocol (MCP)](https://cursor.com/docs/mcp) (Cursor documentation).

*{{PRODUCT}} is independent of Cursor and not affiliated with, endorsed by or sponsored by its owner. Cursor and its
logo are trademarks of their owner.*

### Connect Krusgraph to GitHub Copilot

**Use {{PRODUCT}} from GitHub Copilot in VS Code.** Add {{PRODUCT}} as an HTTP MCP server, sign in with Microsoft, and
ask Copilot.

#### Before you start

- **VS Code** with GitHub Copilot, and **Copilot** selected as the session target in the chat.
- **Fabric:** access to the workspace and a capacity ([what you need](/docs/connect)).

#### 1. Add Krusgraph

1. Run **Chat: Open Customizations** from the Command Palette and select **MCP Servers**. Select **Add Server**
   (**+**) in the **User** group. (Or run **MCP: Add Server**.)
2. Choose **HTTP (HTTP or Server-Sent Events)** and enter `{{CONNECT_URL}}`.
3. As the server ID, enter `{{PRODUCT_LOWER}}`.
4. Select **Global**, then **Copilot Global**, to have it in all your workspaces. To share it with a workspace
   instead, use a `.mcp.json` at the workspace root:

```json
{"mcpServers": {"{{PRODUCT_LOWER}}": {"type": "http", "url": "{{CONNECT_URL}}"}}}
```

#### 2. Sign in with Microsoft

Accept the server's trust request, then sign in when VS Code asks (or select **Authenticate** in the server's
actions). Your browser opens {{PRODUCT}}'s approval page, then Microsoft's sign-in with your work account. Each user
signs in with their own account, so every call runs with that user's own Fabric permissions.

#### 3. Start Krusgraph

In Copilot Chat, type *start Krusgraph*. Expand the tool call in the conversation to see that the answer came from
{{PRODUCT}}'s `start` tool.

Building an agent in Microsoft Copilot Studio instead? See [Krusgraph in Copilot Studio](/docs/get-started/krusgraph-in-copilot-studio).

#### Sources

Read on 21 December 2026, from VS Code's documentation (approved 15 December 2026):
[Add and use MCP servers in VS Code](https://code.visualstudio.com/docs/agent-customization/mcp-servers) and
[MCP configuration reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration).

*{{PRODUCT}} is independent of GitHub Copilot and not affiliated with, endorsed by or sponsored by GitHub or Microsoft.
GitHub Copilot and its logo are trademarks of their owner; Visual Studio Code is a trademark of its owner.*

### Connect Krusgraph to Grok

**Use {{PRODUCT}} from Grok.** Add {{PRODUCT}} as a custom connector on grok.com, sign in with Microsoft, and ask.

#### Before you start

- **Grok** on grok.com. On Grok Business and Enterprise, a team admin adds a connector in the console first; team
  members then connect their own accounts on grok.com/connectors.
- **Fabric:** access to the workspace and a capacity ([what you need](/docs/connect)).

#### 1. Add Krusgraph

1. Go to [grok.com/connectors](https://grok.com/connectors) and add a new connector.
2. Choose the custom connector (**Custom**; on Grok Business and Enterprise, **Other**).
3. Enter `{{CONNECT_URL}}` as the MCP server's address.

#### 2. Sign in with Microsoft

Complete the sign-in Grok asks for: {{PRODUCT}}'s approval page, then Microsoft's sign-in with your work account.

#### 3. Start Krusgraph

In a new chat, type *start Krusgraph*. The first answer is the choice of a Fabric workspace.

#### Sources

Read on 21 December 2026, from xAI's documentation:
[Connectors](https://docs.x.ai/grok/connectors),
[Connector Management](https://docs.x.ai/grok/connector-management) (Grok Business and Enterprise) and
[Custom MCP Server Tunneling](https://docs.x.ai/grok/connectors/custom-mcp-tunneling).

*{{PRODUCT}} is independent of Grok and not affiliated with, endorsed by or sponsored by xAI. Grok is a trademark of
its owner.*

### Connect Krusgraph to Le Chat

**Use {{PRODUCT}} from Mistral's Le Chat.** Add {{PRODUCT}} as a custom MCP connector, sign in with Microsoft, and ask.
(Mistral's product page now calls the app Mistral Vibe, formerly Le Chat; its documentation keeps the name Le Chat.)

#### Before you start

- **Le Chat** with admin rights. Mistral's help centre says adding a custom connector is for admins, and the owners
  of Free, Pro and Student accounts are admins by default.
- **Fabric:** access to the workspace and a capacity ([what you need](/docs/connect)).

#### 1. Add Krusgraph

1. Open the **Connectors** page, select **+ Add Connector** and open the **Custom MCP Connector** tab.
2. As the name, enter `{{PRODUCT_LOWER}}` (no spaces or special characters) and as the server URL `{{CONNECT_URL}}`.
3. Le Chat detects how the server signs in: OAuth 2.1 with dynamic client registration. There is no client ID or key
   to enter.

#### 2. Sign in with Microsoft

Le Chat leads you through the consent flow: {{PRODUCT}}'s approval page, then Microsoft's sign-in with your work
account.

#### 3. Start Krusgraph

In a new chat, type *start Krusgraph*. Mistral's documentation says custom connectors do not support prompt templates
or resources, so the prompt **Start Krusgraph** that other tools list does not show; the guided start is also a tool,
which typing *start Krusgraph* calls.

#### Sources

Read on 21 December 2026:
[MCP Connectors](https://docs.mistral.ai/le-chat/knowledge-integrations/connectors/mcp-connectors) (Mistral documentation),
[Configuring a custom connector](https://help.mistral.ai/en/articles/393572-configuring-a-custom-connector) (Mistral Help Center) and
[Mistral Vibe](https://mistral.ai/products/vibe/) (Mistral's product page).

*{{PRODUCT}} is independent of Le Chat and not affiliated with, endorsed by or sponsored by Mistral AI. Le Chat, Mistral
and their logo are trademarks of their owner.*

### Connect Krusgraph to Qwen Code

**Use {{PRODUCT}} from Qwen Code**, Qwen's agent for the terminal. Add {{PRODUCT}} with one command, sign in with
Microsoft, and ask.

#### Before you start

- **Qwen Code**, on a computer with a browser: the sign-in opens a browser on the same machine.
- **Fabric:** access to the workspace and a capacity ([what you need](/docs/connect)).

#### 1. Add Krusgraph

```
qwen mcp add --transport http {{PRODUCT_LOWER}} {{CONNECT_URL}}
```

Or in `settings.json`:

```json
{"mcpServers": {"{{PRODUCT_LOWER}}": {"httpUrl": "{{CONNECT_URL}}"}}}
```

#### 2. Sign in with Microsoft

Start Qwen Code. It finds that {{PRODUCT}} needs a sign-in, registers itself and opens your browser: {{PRODUCT}}'s
approval page, then Microsoft's sign-in with your work account. The answer goes to `http://localhost:7777` on your own
computer, so the approval page comes back at each new sign-in. Type `/mcp` to see the server and manage its sign-in.

Qwen Code keeps the tokens in `~/.qwen/mcp-oauth-tokens.json` in plain text by default. On a shared computer, set
`QWEN_CODE_FORCE_ENCRYPTED_FILE_STORAGE=true`, which Qwen Code's documentation gives for encrypted storage.

#### 3. Start Krusgraph

Ask Qwen Code: *start Krusgraph*. The first answer is the choice of a Fabric workspace.

#### Sources

Read on 21 December 2026, from Qwen Code's documentation:
[Connect Qwen Code to tools via MCP](https://qwenlm.github.io/qwen-code-docs/en/users/features/mcp/) and
[MCP servers with Qwen Code](https://qwenlm.github.io/qwen-code-docs/en/developers/tools/mcp-server/).

*{{PRODUCT}} is independent of Qwen Code and not affiliated with, endorsed by or sponsored by Alibaba or the Qwen team.
Qwen Code, Qwen and its logo are trademarks of their owner.*

### Connect Krusgraph to Lovable

**Use {{PRODUCT}} from Lovable's chat.** Add {{PRODUCT}} as a custom MCP server among your connectors, sign in with
Microsoft, and plan and build in Fabric from the chat.

#### Before you start

- **Lovable**: Lovable's documentation says custom MCP servers are available on all plans. If **MCP server** is
  greyed out, a workspace admin has turned off the Custom MCP setting.
- **Fabric:** access to the workspace and a capacity ([what you need](/docs/connect)).

#### 1. Add Krusgraph

1. Open **Connectors**, choose **Add custom**, then **MCP server**.
2. As the server name, enter `{{PRODUCT}}`; as the server URL, `{{CONNECT_URL}}`.
3. Keep **OAuth**, the default, and keep **Direct connection**.
4. Select **Add & authorize**.

#### 2. Sign in with Microsoft

Lovable asks you to authorize: {{PRODUCT}}'s approval page, then Microsoft's sign-in with your work account. The
connection is yours alone; Lovable's documentation says chat connections are never part of a published app.

#### 3. Start Krusgraph

In the chat, type *start Krusgraph*. To have an app read the API that {{PRODUCT}} creates, see
[Use with Lovable](/docs/build-from-a-plan/use-with-lovable).

#### Sources

Read on 21 December 2026:
[Connect a custom MCP server as a chat connector](https://docs.lovable.dev/integrations/custom-mcp) (Lovable documentation).

*{{PRODUCT}} is independent of Lovable and not affiliated with, endorsed by or sponsored by it. Lovable is a trademark
of its owner.*
{{/IF}}

## Tutorials

Step by step, from turning Krusgraph on in Microsoft Fabric to a semantic model and a report built from a checked plan.

Each tutorial has a goal, what you need, numbered steps and what you see at the end. They follow the five steps of the
Krusgraph item as the editor shows them today: **Your data**, **Check**, **Decide**, **Dry run** and **Create**. Read
them in order: the administrator's tutorial comes first, because nobody in your organisation sees the item before it is
done.

Krusgraph for Fabric is in public preview and is not listed in the Workload Hub. The first tutorial gives the steps that
apply until it is. Words in **bold** are the words on the editor's screens. Fabric's own screens can be worded
differently from these pages; when yours differ, follow what Fabric shows.

No Fabric yet? The [guided demo](/check?example=sample&guide=1) runs the same check on a synthetic shop in your browser,
with no account. In Claude instead of Fabric: [Connect](/docs/get-started/connect).

The last three tutorials go one step further, from a checked plan to an analysis:
[Forecast the coming weeks](/docs/tutorials/forecast-the-coming-weeks),
[Group your customers](/docs/tutorials/group-your-customers) and
[Who pays late, and who do we call first?](/docs/tutorials/who-pays-late).

### For administrators: turn on Krusgraph for your organisation

**Goal:** people in your organisation see **Krusgraph** under **+ New item** in a Fabric workspace, and can create a
Krusgraph item.

**For:** a Fabric administrator and a Microsoft Entra administrator. Each step is done once for the organisation.

#### What applies now

Krusgraph for Fabric is in public preview. It is not listed in the Workload Hub and has not been validated by
Microsoft. Until it is listed, we publish the workload to each organisation's tenant on request, and your administrator
turns on a tenant setting for workloads not validated by Microsoft. That is why step 1 is an email to us. A listing in
the Workload Hub is planned and not available; when it comes, steps 1 to 3 on this page will change.

#### What you need

- A Fabric administrator, for the tenant settings in steps 2 and 3.
- A Global Administrator or Privileged Role Administrator in Microsoft Entra, for the admin consent in step 4.
- A capacity administrator or contributor, for step 5.
- A workspace on a Fabric capacity. Krusgraph for Fabric does not run on Power BI Pro alone, and it is blocked where
  Private Link is on.

#### Steps

1. **Send us your tenant ID.** In the Microsoft Entra admin centre, open **Overview** and copy the **Tenant ID**. Send
   it to {{CONTACT}}. We publish the workload to your tenant, add your tenant to the organisations our server answers,
   and reply when both are done. If your organisation subscribed in Microsoft Marketplace, our server already answers
   your tenant while the subscription is active, and we have its tenant ID from the subscription: we publish the
   workload to your tenant and reply.
2. **Turn on additional workloads.** In the Fabric admin portal, open **Tenant settings**, then **Additional
   workloads**. Turn on **Users can see and work with additional workloads not validated by Microsoft**, for the whole
   organisation or for a security group of the people who will use Krusgraph. Microsoft notes that with this setting on,
   data and access tokens, including name and email, are sent to the workload's publisher. What Krusgraph keeps, and
   for how long, is on [For your IT department](/it#stored).
3. **Let the right people add workloads.** In the same place, turn on **Capacity admins and contributors can add and
   remove additional workloads** (or the preview setting for workspace admins, where your tenant has it) for the people
   who will add Krusgraph to a capacity or a workspace.
4. **Grant admin consent once.** The editor calls our engine with each person's own permissions (delegated). Open the
   consent address on [Krusgraph in Microsoft Fabric](/pilot/fabric#consent), with your tenant ID in it, and accept.
   Every call then runs as the person using the editor, with that person's own Fabric rights. Each permission, and why
   it is asked for, is on [For your IT department](/it#permissions).
5. **Add the workload.** After our reply, the workload shows in Fabric as **Krusgraph (preview)**. A person that the
   setting in step 3 covers adds it to the Fabric capacity or workspace where your team will use it, as the capacity
   settings ask.
6. **Allow two addresses, if outbound traffic is filtered.** Allow HTTPS (port 443, TLS 1.2 or later) to
   `workload.krusgraph.com` (the editor inside Fabric and its engine) and `krusgraph.com` (the docs and help pages the
   item links to). [Network hosts](/docs/krusgraph-for-fabric/network-hosts) has the details.
7. **Check that it is there.** Open a workspace on that capacity and choose **+ New item**. **Krusgraph** is in the
   list.

#### What you see at the end

**Krusgraph** under **+ New item** in a workspace on the capacity, for everyone the setting in step 2 covers. Nothing
has been read or created in Fabric yet. Hand the next tutorial, [Your first Krusgraph item](/docs/tutorials/first-item),
to the people who will use it.

#### If something does not look right

| You see | What to do |
| --- | --- |
| Krusgraph is not under **+ New item** | We have not yet replied that the workload is published to your tenant, the setting in step 2 does not cover you, or the workspace is not on a Fabric capacity. |
| "Krusgraph is not turned on for your organisation yet." | Your tenant ID is not yet on the list our server answers. Nothing was read or changed. Write to us with the tenant ID the editor shows. |
| Krusgraph keeps loading | A web filter blocks one of the two addresses in step 6. Allow them, then reload the Fabric tab. |
| A card later says a permission is missing | The consent in step 4 does not cover that permission. The card lists the steps for you; the dry run still works. |

To stop using Krusgraph later: [Stop using Krusgraph](/docs/hosting-and-permissions/stop-using-krusgraph).

### Your first Krusgraph item: from a lakehouse to a checked map

**Goal:** you create a Krusgraph item, choose a lakehouse, and see the keys and links Krusgraph proposes, each with
the rule that found it, counted against the rows.

**For:** data engineers, analytics engineers and Power BI developers.

#### What you need

- Krusgraph under **+ New item** in your workspace. If it is not there, your administrator does
  [For administrators: turn on Krusgraph for your organisation](/docs/tutorials/turn-on-krusgraph) first.
- A workspace on a Fabric capacity, with a lakehouse that has tables under **Tables**. Use test data for a first try.
- Read access to that lakehouse. The Viewer role in its workspace is enough to read and plan.

Nothing in this tutorial creates or changes anything in Fabric.

#### Steps

1. **Create the item.** In your workspace, choose **+ New item**, then **Krusgraph**, and name the item. The editor
   opens on **Your data**. The row at the top shows the five steps: **Your data**, **Check**, **Decide**, **Dry run**
   and **Create**. On a phone it is one line, such as "Step 1 of 5 · Your data · Next: Check".
2. **Choose the lakehouse.** Choose **Choose a source**, and pick your lakehouse in the window Fabric opens. The button
   then shows the lakehouse's name. A warehouse, a SQL database or a mirrored database can be chosen the same way; this
   tutorial uses a lakehouse, the source that has been tested end to end.
3. **Tick a schema.** Under **Schemas**, each schema shows its number of tables. Tick the one to plan. When only one
   schema has tables, it is already ticked.
4. **Find the keys and links.** Choose **Find keys and relationships**. Krusgraph reads the table and column names and
   proposes keys and links, each with the rule that found it. Then the check against the rows runs on its own, as you,
   and the editor moves to **Check**.
5. **Read the map.** On **Check: the map**, the tiles count the tables, keys and links. **Map** draws the tables as
   boxes and the links as lines; **List** says the same in words, for the keyboard and screen readers. Select a rule,
   such as K1 or R2, to read what it means.
6. **Read what the check counted.** For each key: values that repeat and empty values. For each link: references with
   no matching row. Counts only, never a row value. If the check has not run, choose **Check against the rows**.
7. **Go on to Decide.** Choose **Next: Decide**. The badges say how many passed, failed or were not checked. Open
   the list under them (for 13 keys and links it reads **Show the 13, one by one**) to see each key and link with its
   count, its rule and its own **Accept** and **Reject**. On SAP tables whose dictionary, customizing or process flow
   tables have landed, a section **SAP rules to decide** lists what those tables declare and the rows do not all follow,
   one sentence and one number each, with **A rule here** and **Not a rule here**. Your choice is kept in the review;
   nothing built changes, and **Accept all that passed** does not touch them.

#### What you see at the end

The map of your tables, and for each key and link one of three states: passed, failed or not checked. Nothing in Fabric
has changed. The check shows that the data agrees with the plan today; it does not show that the plan means the right
thing, which is what your decisions on **Decide** are for.

Next: [Dry run, then Create: a semantic model and a report](/docs/tutorials/dry-run-then-create).

#### If something does not look right

| You see | What to do |
| --- | --- |
| "This lakehouse has no tables the SQL analytics endpoint can see." | If you just loaded data, open the lakehouse's SQL analytics endpoint and choose **Refresh**. Files under **Files** must be loaded to **Tables** first. |
| The schema list is empty, or a schema shows no tables | Choose a schema with tables. When the list cannot be read, the editor says why. |
| **Find keys and relationships** cannot be chosen | Tick a schema first. |
| Something failed on **Decide** | Choose **Review the 2 that failed** (the number is yours). Reject what failed, or fix the data and choose **Check against the rows again**. [Fix data issues](/docs/explore-and-check/fix-data-issues) has more. |

More on what each step does: [What the Krusgraph item does](/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does).
The rules: [How relationships are inferred](/docs/concepts/how-relationships-are-inferred).

### Dry run, then Create: a semantic model and a report

**Goal:** you see exactly what Create would build, then build a Power BI semantic model and a report on it in your
workspace.

**For:** Power BI developers and data engineers.

#### What you need

- A Krusgraph item that has been through **Check** and **Decide**:
  [Your first Krusgraph item](/docs/tutorials/first-item).
- The Contributor role, or higher, in the workspace, to create items.
- Reading your tables, the check, the drafts and every dry run are free. Creating items needs a Team or Business plan
  through Microsoft Marketplace, each with a one-month free trial; see [Pricing](/pricing).
- The permissions the outputs need, from your administrator's consent: the semantic model needs
  `SemanticModel.ReadWrite.All` (or `Item.ReadWrite.All`), and the report also needs `Report.ReadWrite.All` (or
  `Item.ReadWrite.All`). [Permissions in plain words](/docs/krusgraph-for-fabric/permissions-in-plain-words) lists them
  all.

Steps 1 to 6 change nothing in Fabric.

#### Steps

1. **Accept what passed.** On **Decide**, choose **Accept all 13 that passed** (the number is yours). It accepts them and shows the dry
   run. A key or link you rejected stays rejected.
2. **Open the choices.** On **Dry run**, the summary card says how many outputs Create would make. A new item starts
   with the suggested set ticked: every output but the App. Choose **Change** on the summary card. The panel **Choose
   what to build** opens.
3. **Tick the semantic model and the report.** Keep **Semantic model** ticked. Untick **Pipeline** (its silver notebook
   and gold views are unticked with it) and **Data agent**. Open **More outputs**, keep **Report** ticked, and untick
   **API for GraphQL** and **Ontology**. The report's card says it is built on the semantic model above.
4. **Check the names.** Each output's name is your source's name with a suffix, such as `_model` and `_report`. To
   change one, choose **Show names and settings**; names take letters, digits and underscores.
5. **Run the dry run again.** Choose **Dry run again**. The panel closes, and the dry run shows one card per output:
   what it would create or update, its name and the permission it needs. The summary card says "Your choice", with
   what is left out. Nothing is written yet.
6. **Read each card.** If a card says a permission is missing, it lists the steps for your administrator; the dry run
   still works, and Create does not build that output until the permission is there. An item of the same name that this
   Krusgraph item did not build is never written over: choose another name.
7. **Create.** Choose **Create 2 items**. The semantic model is built first, then the report, each card with its own
   result and **Open in Fabric**. Create refreshes the semantic model once; if its card says it was not refreshed,
   choose **Refresh now** on the card, or refresh the model once in Fabric.
8. **Open the report.** Choose **Open in Fabric** on the report's card. It opens in a new browser tab, and the
   Krusgraph item stays open.
9. **See what was sent.** Back in the Krusgraph item, the data flow shows the source tables and what was built on them;
   select a box to see the code that was sent, such as the model's relationships and measures. **Verify what was built**
   reads each item back and compares it with the dry run, by rules.

#### What you see at the end

A semantic model and a report in your workspace, and in the Krusgraph item one card per output with its result and
**Open in Fabric**. Opening and editing the report follows your organisation's Power BI licences, as for any report in
Microsoft Fabric.

The other outputs are built the same way, by ticking them under **Change**. Two of them are experimental: creating a
data agent, and creating a new item for an API for GraphQL. Nothing Krusgraph builds is scheduled unless you tick
**Schedule**; a pipeline you tick runs once after Create unless you turn off **Run once**.

#### If something does not look right

| You see | What to do |
| --- | --- |
| **Create** stays off | The line above it says why, and its button fixes it where it can; for example, a report needs a semantic model, ticked or chosen under **Change**. |
| A card says a permission is missing | Send your administrator the steps on the card, then reload the Fabric tab. |
| Create is refused, and the message names a plan | Once plans are sold, Create needs one for your organisation. The dry run keeps working; see [Pricing](/pricing). |
| `already_exists` on a card | An item of that name exists and this Krusgraph item did not build it. Choose another name. |
| A card says "no answer yet" after Create | Fabric may still be creating it. Reopen the item in a minute and choose Create again: what was built is skipped. |

More: [What is a dry run in Krusgraph?](/docs/answers/what-is-a-dry-run-in-krusgraph) and
[Next steps with other workloads](/docs/krusgraph-for-fabric/next-steps-with-other-workloads).

### Forecast the coming weeks

**The question:** how many orders should we expect each week for the next {{CONCEPT_ANALYS_HORIZON}} weeks? And is that
number any better than saying "the same as that week last year"?

**For:** whoever plans staff, stock or cash from the order book. You need no SQL. Krusgraph writes the notebooks; you
run them in Fabric and read two numbers.

A forecast is only worth using when it beats a simple guess. So this page keeps the simple guess, the same week a year
earlier, beside the model the whole way.

#### What you need

- **An order table with one row per order and a date on each row**, and its item table, in a lakehouse. Krusgraph
  picks the date by a fixed rule: the first column that holds dates. If it picks the wrong one, you name the right one
  in the notebook's first cell (`P["date"]`).
- **A checked link between the items and the orders.** Do
  [Your first Krusgraph item](/docs/tutorials/first-item) first. The forecast rests on that link being right, and the
  last part of this page shows why.
- **Enough history.** No model is trained below {{CONCEPT_ANALYS_MIN_ORDERS}} orders or {{CONCEPT_ANALYS_MIN_WEEKS}}
  whole weeks. To compare with the same week last year you need a year before the weeks that are held out: about
  {{CONCEPT_ANALYS_YEAR_WEEKS}} weeks. With less, the simple guess is "the same as last week".

#### The steps

1. Open your Krusgraph item and go to the **Data product** step. Under **Advanced analytics** you find
   "From the feature table to predictions in gold", with three stages for **Weekly orders forecast**.
2. **Stage 1, the feature table.** Choose **Dry run**, then **Create**, then **Run now**. The notebook adds up the
   items of each order first and writes one row per order.
3. **Stage 2, the model.** **Create**, then **Run now**. The notebook counts the orders per week, puts the last
   {{CONCEPT_ANALYS_HORIZON}} weeks aside, and lets both the simple guess and the model forecast those weeks without
   seeing them. Then it compares each with what really happened.
4. **Read the two numbers** (next part). They are printed by the notebook and logged to the ML experiment in your
   workspace as `mae_baseline` and `mae_regression`.
5. **Stage 3, predictions in gold.** **Create**, then **Run now**. It writes `gold.<orders>_forecast` with one row
   per coming week: `week_start`, `forecast_orders` and, beside it, `baseline_orders`.

Each stage also has **Download (.ipynb)**, if you would rather import the notebook and run it yourself. Nothing runs
until you choose **Run now** or run it in Fabric. Krusgraph trains nothing and reads none of your numbers.

#### What the answer looks like

The example is the sales orders of Krusgraph's SAP-shaped demo: {{CONCEPT_ANALYS_F_ORDERS}} orders from
{{CONCEPT_ANALYS_F_FIRST}} to {{CONCEPT_ANALYS_F_LAST}}, which is {{CONCEPT_ANALYS_F_WEEKS}} whole weeks with about
{{CONCEPT_ANALYS_F_MEAN}} orders a week. Every number below comes from running the notebook's own code on those rows.

<!-- figure:analys-forecast -->
The {{CONCEPT_ANALYS_HORIZON}} weeks that were held out:

| Week of | Orders | Same week last year | The model |
| --- | --- | --- | --- |
{{CONCEPT_ANALYS_F_HELD}}
<!-- /figure -->

And the coming weeks, as stage 3 writes them:

| Week of | The model | Same week last year |
| --- | --- | --- |
{{CONCEPT_ANALYS_F_NEXT}}

The model is a straight trend plus a yearly wave (a linear regression on the week's number and the week of the year).
It is simple on purpose: you can see what it does.

#### Is it any better than "same as last year"?

Look at how far each was off, on average, over the weeks that were held out:

- **Same week last year:** off by {{CONCEPT_ANALYS_F_MAE_BASE}} orders a week.
- **The model:** off by {{CONCEPT_ANALYS_F_MAE_MODEL}} orders a week.

The notebook also prints the second divided by the first, `mae_regression_vs_baseline`: {{CONCEPT_ANALYS_F_RATIO}}
here. **Below 1, the model was closer. At 1 or above, it was not, and the simple guess is the one to use.**

It does not always come out below 1. The same orders cut down to their last {{CONCEPT_ANALYS_S_WEEKS}} weeks give a
model that was off by {{CONCEPT_ANALYS_S_MAE_MODEL}} orders a week against {{CONCEPT_ANALYS_S_MAE_BASE}} for "the same
as last week": {{CONCEPT_ANALYS_S_RATIO}}. With so little history the model lost.

The notebook registers the model either way and writes both columns to gold. Which one you plan from is your call,
and the two numbers are what to base it on.

#### What it cannot say

- **Why** the orders go up or down. It sees only the weeks that were.
- **What a price change, a campaign or a new customer will do.** Nothing that is not in the past weeks is in the
  forecast.
- **How sure one single week is.** {{CONCEPT_ANALYS_HORIZON}} held-out weeks are a small test; a lucky or unlucky
  stretch moves both numbers.
- **Money.** It counts orders, not their value.
- Anything about a year that is unlike the ones before it.

#### Common mistakes

**A join that repeats the orders.** This is the one that does the most damage, because nothing looks wrong. Join the
orders to their items before you count, and every order is there once per item: {{CONCEPT_ANALYS_D_ROWS}} rows instead
of {{CONCEPT_ANALYS_F_ORDERS}}, {{CONCEPT_ANALYS_D_PER}} per order. The same code then forecasts
{{CONCEPT_ANALYS_D_NEXT_TOTAL}} orders for the next {{CONCEPT_ANALYS_HORIZON}} weeks instead of
{{CONCEPT_ANALYS_F_NEXT_TOTAL}}.

<!-- figure:analys-forecast-doubled -->
Two bars drawn to scale: {{CONCEPT_ANALYS_F_NEXT_TOTAL}} orders in the next {{CONCEPT_ANALYS_HORIZON}} weeks from one
row per order, and {{CONCEPT_ANALYS_D_NEXT_TOTAL}} from the orders joined to their items first.
<!-- /figure -->

The comparison with last year does not catch it: the past is repeated just as much as the weeks held out, so the model
still looks fine ({{CONCEPT_ANALYS_D_RATIO}} on the repeated rows). That is why the relationships come first. Krusgraph's
notebooks read only the feature table, one row per order, and check it before anything else. On the repeated rows the
notebook stops:

> {{CONCEPT_ANALYS_D_STOP}}

**Half a week counted as a week.** If the data starts or ends in the middle of a week, that week holds only some
days' orders and would be read as a week of few orders. It is left out, and the notebook says so. On the example:

{{CONCEPT_ANALYS_F_LEFT_OUT}}

**One stray date.** A single order dated 1900 stretches the series over thousands of empty weeks. When more than half
of the weeks have no orders, the notebook stops and names the first and the last week, so you can find the date.

**The wrong date.** The date an order was entered, the date the customer asked for and the delivery date give three
different forecasts. Decide which question you are asking, and name that column.

**Too little history.** Below the limits the notebook trains nothing and says why, for example on the shop sample:

> {{CONCEPT_ANALYS_TOO_FEW}}

#### On SAP order tables

- Sales orders are in `VBAK` (one row per document) with their items in `VBAP`. The link between them carries the
  client: both `MANDT` and `VBELN`. [SAP tables](/sap) has the keys Krusgraph knows.
- SAP's field list for the sales document header names `ERDAT` "Date on which record was added", `KUNNR` "Sold-to
  party", `NETWR` "Net value in document currency" and `AUART` "Sales document type". On the demo Krusgraph's rule
  picks `ERDAT` as the date; the notebook prints which column it picked, so check it on your own table. A date that
  arrives as text, `20261031`, is read as a date.
- The same page describes the header data as coming from "SD orders and quotations". A quotation is not an order:
  filter on the document type (`AUART`) before you forecast, or you forecast both.
- In an AI assistant, on SAP billing documents, `analysis_plan` says whether the data carries a forecast, and
  `analysis_notebook_draft` with `A7` writes a notebook that forecasts revenue per month instead of orders per week.
  It keeps a simple guess beside the model too.

Sources: SAP Help Portal, [Extraction SD Sales: Document Header](https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/f03baf6718d2427a94ced005f298be06.html)
and [Extraction SD Sales: Document Item](https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/3a27b6962129448ebe71fd945cfa8823.html),
read 1 January 2027. Krusgraph is independent and not affiliated with SAP.

#### Measure it yourself, before and after

Krusgraph does not promise that the forecast is right for your weeks. You can find out before anyone plans from it.

**Note today.** The two numbers from the notebook: how far the model and the simple guess were off. And how you plan
today, for example from the same week last year.

**Each week, for twelve weeks.** Write down three numbers: the orders that came, what the model said, and what the
simple guess said.

**Compare in three months.** Which of the two was closer, in how many of the twelve weeks, and by how much. Plan from
the model only if it was closer on weeks that had not happened when it was made.

**Other things change it too.** A campaign. A price change. One new large customer. A holiday that fell in another
week. Twelve weeks are few, so one odd week moves the result.

Next: [Group your customers](/docs/tutorials/group-your-customers).

### Group your customers

**The question:** which of our customers buy alike? Who orders often and recently, and who is drifting away?

**For:** whoever decides which customers to call, which to thank and which to win back. You need no SQL. Krusgraph
writes the notebooks; you run them in Fabric and read one small table.

#### What you need

- **An order table with one row per order**, with a date, a customer and a value on each, in a lakehouse.
- **A checked link from the orders to a customer table**, and from the items to the orders. Do
  [Your first Krusgraph item](/docs/tutorials/first-item) first. Without the customer link the analysis is not offered.
- **Enough rows.** No groups are made below {{CONCEPT_ANALYS_MIN_ORDERS}} orders or {{CONCEPT_ANALYS_MIN_CUSTOMERS}}
  customers.

Three things are measured per customer, and nothing else: **how many days since the last order**, **how many orders**,
and **their total value**.

#### The steps

1. Open your Krusgraph item and go to the **Data product** step. Under **Advanced analytics**, find **Customer
   segments**.
2. **Stage 1, the feature table**, unless the forecast tutorial already made it: **Dry run**, **Create**, **Run now**.
   One row per order, with the items added up per order first.
3. **Stage 2, the model.** **Create**, then **Run now**. The notebook works out the three measures per customer and
   lets k-means sort the customers into groups: it places a centre for each group, gives every customer to the nearest
   centre, moves each centre to the middle of its customers, and repeats until nobody changes group.
4. **Read the table** it prints: one line per group with its number of customers and its typical recency, number of
   orders and value.
5. **Stage 3, predictions in gold.** **Create**, then **Run now**. It writes `gold.customer_segment`: one row per
   customer with `segment`, `recency_days`, `frequency` and `monetary`.

#### What the answer looks like

The example is the same SAP-shaped demo: {{CONCEPT_ANALYS_G_CUSTOMERS}} customers with {{CONCEPT_ANALYS_F_ORDERS}}
sales orders. The notebook's own code gives {{CONCEPT_ANALYS_G_K}} groups:

| Group | Customers | Days since the last order | Orders | Value |
| --- | --- | --- | --- | --- |
{{CONCEPT_ANALYS_G_TABLE}}

The last three columns are the group's typical customer (the median).

<!-- figure:analys-groups -->
In everyday words:

- **Group 1 ({{CONCEPT_ANALYS_G_BIG}}):** {{CONCEPT_ANALYS_G_BIG_N}} customers who are with you now. The typical one
  ordered {{CONCEPT_ANALYS_G_BIG_DAYS}} days ago and has {{CONCEPT_ANALYS_G_BIG_ORDERS}} orders.
- **Group 2 ({{CONCEPT_ANALYS_G_SMALL}}):** {{CONCEPT_ANALYS_G_SMALL_N}} customers who order now and then. The typical
  one ordered {{CONCEPT_ANALYS_G_SMALL_DAYS}} days ago and has {{CONCEPT_ANALYS_G_SMALL_ORDERS}} orders.
<!-- /figure -->

**The names come from the numbers.** A group is called "recent" when its typical customer ordered more recently than
the typical customer overall, "frequent" when it has more orders, "high value" when its value is higher; otherwise
"lapsed", "occasional", "low value". Group 1 is always the one with the highest average value.

**How the number of groups is chosen.** The notebook tries {{CONCEPT_ANALYS_K_RANGE}} groups and gives each try a
score for how well the groups keep apart (the silhouette: higher is better). It keeps the best; when a smaller number
is within {{CONCEPT_ANALYS_K_TIE}} of the best, the smaller wins, because fewer groups are easier to act on. Here the
scores were {{CONCEPT_ANALYS_G_SILHOUETTES}}. The same rows give the same groups every time you run it.

If you want more groups than the rule picks, say four to match four campaigns, set `P["k_range"]` to `[4]` in the
notebook's first cell. The rule finds the split that separates best, which is not always the split that is most use
to you.

#### What it cannot say

- **Why** a customer behaves as it does, or what it will do next.
- **That these are the right groups for your decision.** They are the groups that lie furthest apart on three measures.
- **Anything about a customer's size or kind.** A large customer that ordered once, long ago, lands with the small ones.
- **Who the customers are.** The table holds customer numbers, no names.

#### Common mistakes

**A join that repeats the value.** Join the orders to their items and then add up the order's own amount, and each
order's amount is counted once per item. In the example the total value becomes {{CONCEPT_ANALYS_GD_VALUE_DOUBLED}}
instead of {{CONCEPT_ANALYS_GD_VALUE}}, {{CONCEPT_ANALYS_GD_TIMES}} times too much, and not evenly: customers whose
orders have many items grow the most. **{{CONCEPT_ANALYS_GD_MOVED}} of the {{CONCEPT_ANALYS_G_CUSTOMERS}} customers
end up in another group.**

<!-- figure:analys-groups-doubled -->
After the join that repeats the value:

| Group | Customers | Value |
| --- | --- | --- |
{{CONCEPT_ANALYS_GD_TABLE}}
<!-- /figure -->

Nothing in the groups themselves shows that this happened. That is why the relationships come first: Krusgraph's
notebook reads one row per order, with the items added up per order before they are joined, and stops when an order is
there twice.

**Reading the groups as facts about people.** They describe the past orders. A customer moves group when it orders
again.

**Old data.** "Days since the last order" is counted from the last date in the data, not from today.

**Customers that do not differ.** If every customer ordered once, on the same day, for the same amount, there is
nothing to tell apart. The notebook says so and makes no groups.

#### On SAP order tables

- The customer of a sales order is `VBAK.KUNNR`, which SAP's field list calls the "Sold-to party". Krusgraph links it
  to the customer master `KNA1` by the client and the customer number, `MANDT` and `KUNNR` ([SAP tables](/sap)). A group made without the
  client mixes customers of different clients that happen to share a number.
- The value comes from the items, `VBAP.NETWR` ("Net value of order item in document currency"), added up per order.
  The header has its own `NETWR`; adding that over the item rows is the repeated value shown above.
- "In document currency" matters: if your orders are in several currencies, convert or pick one currency before you
  group by value.
- In an AI assistant, on SAP billing documents, `analysis_notebook_draft` with `A8` writes a notebook that scores
  each customer 1 to 5 on the same three measures and adds k-means beside the scores.

Sources: SAP Help Portal, [Extraction SD Sales: Document Header](https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/f03baf6718d2427a94ced005f298be06.html)
and [Extraction SD Sales: Document Item](https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/3a27b6962129448ebe71fd945cfa8823.html),
read 1 January 2027. Krusgraph is independent and not affiliated with SAP.

#### Measure it yourself, before and after

Krusgraph does not promise that grouping your customers changes what they buy. You can find out.

**Note today.** How many customers are in each group, and what you will do differently for one of them: for example,
contact the customers in the group that is drifting away.

**Compare in three months.** Run the notebooks again. Count how many of the customers you contacted have ordered
since, and how many of those you did not contact.

**Other things change it too.** Customers move between groups by themselves each time they order. The season moves
them. "Days since the last order" is counted from the last date in the data, so new data moves everyone. And new rows
can give another number of groups.

**The fair test.** Contact every second customer in the group and leave the others as before. After three months
compare the two halves.

Before this: [Forecast the coming weeks](/docs/tutorials/forecast-the-coming-weeks).
Next: [Who pays late, and who do we call first?](/docs/tutorials/who-pays-late).

### Who pays late, and who do we call first?

**The question:** which customers pay us late, and if we can only make a few calls this week, who do we call first?

**For:** whoever is responsible for getting invoices paid. You need no SQL. Krusgraph writes one notebook; you run it
in Fabric and read two lists.

A clever list is only worth using when it tells you something the obvious list does not. So this page keeps the
obvious list, the customer with the most overdue first, beside the rule the whole way.

**Behind a switch.** This notebook is off until the person who runs your Krusgraph server turns on
`{{CONCEPT_DSO_SWITCH}}`. Until then Krusgraph answers that this analysis is planned, and everything else is as before.
You ask for it in an AI assistant connected to Krusgraph; the Krusgraph item in Fabric does not offer it.

#### What you need

One of two things, in a lakehouse:

- **SAP's customer ledger:** the open items (`BSID`) and the cleared items (`BSAD`). If the customer master per
  company code (`KNB1`) and the document headers (`BKPF`) are there too, the notebook also compares terms and leaves
  out reversed invoices.
- **Or an invoice table and a payments table** from any other system. The invoices need a customer, a date, an amount
  and a due date or terms in days. The payments need a date, an amount and the invoice they are for. A customer table
  with each customer's terms in days is used when there is one.

And enough history: the notebook says how a customer usually pays only from {{CONCEPT_DSO_MIN_INVOICES}} paid invoices
in the last {{CONCEPT_DSO_HISTORY_MONTHS}} months. With fewer it says "too few to say".

#### The steps

1. In your AI assistant, ask Krusgraph which analyses your data supports (`analysis_plan`). With the switch on, the
   answer has a part called `late_payers`: which tables it found, and what is missing if something is.
2. Ask for the notebook (`analysis_notebook_draft` with `A2`). Krusgraph writes it and runs nothing.
3. Import the notebook in Fabric and look at its first cell. It names the table and column for each part: the
   customer, the invoice date, the due date, the amount. Krusgraph filled them in by name. Correct a name that is wrong.
4. Run it. It reads each table once and never joins an invoice to its payments. Then it counts, in plain Python that
   you can read in the notebook. No model is trained.
5. Read what it prints: what it left out and why, the call list, the simple list beside it, and the look back.
6. It writes two tables, {{CONCEPT_DSO_TABLES}}, in a schema of their own, for a report.

What it counts, step by step:

- **The due date** comes from the invoice's own terms: its due date, or its date plus its days.
- **Days late** for a paid invoice: the day it was paid in full, minus the due date. Early is a minus number.
- **Overdue today:** what is still open on invoices past their due date.
- **Per customer:** how much is overdue, how late it usually pays (the middle one of its invoices paid in the last
  {{CONCEPT_DSO_HISTORY_MONTHS}} months), whether that is getting worse (the last {{CONCEPT_DSO_RECENT_MONTHS}}
  months against the months before, by {{CONCEPT_DSO_WORSE_DAYS}} days or more), and how many invoices it rests on.

#### What the answer looks like

The example is an invented ledger: {{CONCEPT_DSO_CUSTOMERS}} customer numbers and {{CONCEPT_DSO_INVOICES}} invoices,
read on {{CONCEPT_DSO_AS_OF}}. {{CONCEPT_DSO_PAID}} were paid and {{CONCEPT_DSO_OPEN}} have something open. Every
number below comes from running the notebook's own code on those rows. The rows were written to show the cases on this
page, so they say nothing about your customers.

The rule, in one sentence:

> {{CONCEPT_DSO_RULE}}

"Later than usual" means overdue by more days than that customer usually pays late. A customer who always pays three
weeks late and is two weeks over is as usual. A customer who always pays on the day and is two weeks over is not.

<!-- figure:dso-call-list -->
The call list in {{CONCEPT_DSO_MAIN}}, in the order of the rule. The last column is the customer's place on the simple
list, most overdue first.

| Place | Customer | Overdue | Of which later than usual | Oldest, days over | Usually pays | Lately | Paid invoices | Place by amount |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
{{CONCEPT_DSO_LIST}}
<!-- /figure -->

Customer {{CONCEPT_DSO_FIRST}} is first on both lists: {{CONCEPT_DSO_FIRST_OVERDUE}} overdue, and
{{CONCEPT_DSO_FIRST_LATER}} of it is later than even this customer usually is ({{CONCEPT_DSO_FIRST_USUAL}} days late
as a habit). Customer {{CONCEPT_DSO_MOVED}} is where the lists part. It has {{CONCEPT_DSO_MOVED_OVERDUE}} overdue,
which puts it in place {{CONCEPT_DSO_MOVED_SIMPLE}} by amount. But it is {{CONCEPT_DSO_MOVED_DAYS}} days over and
usually pays {{CONCEPT_DSO_MOVED_USUAL}} days late, so nothing about it is unusual yet, and the rule puts it in place
{{CONCEPT_DSO_MOVED_RULE}}.

The amounts in {{CONCEPT_DSO_OTHER}} are a list of their own. Amounts in different currencies are never added.

| Place | Customer | Overdue | Of which later than usual | Oldest, days over | Usually pays | Lately | Paid invoices | Place by amount |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
{{CONCEPT_DSO_LIST_OTHER}}

Before the lists, the notebook says what it found and what it left out. On the example:

{{CONCEPT_DSO_SAID}}

#### Is the rule any better than "most overdue first"?

The notebook answers this three ways, on your own rows.

**1. Are the lists the same?** It says so plainly when they are, and then the simple list is the one to use. On the
example:

> {{CONCEPT_DSO_SAME}}
>
> {{CONCEPT_DSO_SAME_OTHER}}

**2. Looking back, which list pointed at money that stayed unpaid?** The notebook builds both lists as they would have
been {{CONCEPT_DSO_LOOK_BACK_DAYS}} days ago, from what was known then. Then it adds up how much of the first
customers' overdue money was still unpaid {{CONCEPT_DSO_WAIT_DAYS}} days later. On the example:

> {{CONCEPT_DSO_LOOK}}
>
> {{CONCEPT_DSO_LOOK_OTHER}}

So here the rule did better in one currency and no better in the other. The example was written with customers who
are late out of habit and customers who are late for once, which is the case the rule is made for. Your ledger may not
look like that. When the rule does no better on your rows, the notebook says so, and the simple list is the one to use.

**3. Can it guess when an open invoice will be paid?** The simple guess is the customer's own usual delay. The
notebook tries one other guess, from the customer's last three invoices. Both are made from older invoices and tested
on the ones paid in the last {{CONCEPT_DSO_TEST_MONTHS}} months, which neither guess has seen. The other guess is used
only if it was closer. On the example:

> {{CONCEPT_DSO_GUESS}}

#### Late, or promised longer?

A customer can look late without being late. The customer's own terms say 30 days, but the invoice says 60, because
someone promised that on the order. Paid on day 45, that invoice is on time.

The notebook measures late by the invoice's own terms. Where it also knows the customer's terms (or the order's), it
counts the invoices that gave more days. On the example, {{CONCEPT_DSO_TERMS_LONGER}} of
{{CONCEPT_DSO_TERMS_COMPARED}} invoices gave more days than the customer's terms, all for customer
{{CONCEPT_DSO_TERMS_CUSTOMER}}: {{CONCEPT_DSO_TERMS_CUSTOMER_LONGER}} of its {{CONCEPT_DSO_TERMS_CUSTOMER_INVOICES}}
invoices carry {{CONCEPT_DSO_TERMS_EXTRA}} days more. {{CONCEPT_DSO_TERMS_CUSTOMER_PROMISED}} of those were paid
after the customer's terms but inside the invoice's. They were promised longer. Counted by each invoice's own terms,
{{CONCEPT_DSO_TERMS_CUSTOMER_LATE}} of the customer's {{CONCEPT_DSO_TERMS_CUSTOMER_INVOICES}} invoices were late.

What to do with that is yours to decide: correct the terms, chase what is truly late, or agree who may promise what.

#### What it cannot say

- **Why** a customer is late. A dispute, a lost invoice, a holiday and a cash problem look the same in the rows.
- **That calling helps.** It orders the calls. It does not know what a call does.
- **Whether a customer will pay at all.** This is not a credit rating.
- **Anything about a customer with too few invoices.** Customer {{CONCEPT_DSO_FEW}} has {{CONCEPT_DSO_FEW_INVOICES}}
  paid invoices and {{CONCEPT_DSO_FEW_OVERDUE}} overdue. It is on the list, marked "too few to say", and compared
  with paying on the due date.
- **Who the customers are.** The notebook reads customer numbers, not names.

#### Common mistakes

**Joining the invoices to their payments.** An invoice paid in two parts then appears twice, and so does its amount.
On the example the {{CONCEPT_DSO_JOIN_INVOICES}} invoices in {{CONCEPT_DSO_MAIN}} become {{CONCEPT_DSO_JOIN_ROWS}}
rows, and what was invoiced reads {{CONCEPT_DSO_JOIN_SUM}} instead of {{CONCEPT_DSO_JOIN_TRUE}}. The notebook never
makes that join. It reads each table once and takes a payment off the invoice it names.

**Counting an unpaid invoice as on time.** An invoice that is not paid has no days late yet. It is left out of how
the customer usually pays, and shown as open.

**An invoice paid in parts.** {{CONCEPT_DSO_PARTS}} invoices on the example were paid in parts. Each counts as paid
on the day the last part arrived, so most of the money can be on time and the invoice still late.

**Taking loose money off what is owed.** Customer {{CONCEPT_DSO_LOOSE_CUSTOMER}} has {{CONCEPT_DSO_LOOSE_OWES}}
overdue and {{CONCEPT_DSO_LOOSE}} in a payment and a credit note that name no invoice. Subtract, and the customer
disappears from the list with an invoice still unpaid. The notebook shows the loose money beside what is owed and
leaves the sum to you.

**A cancelled invoice.** It was never owed. Counted as an invoice it looks very late, or paid on the day it was
cancelled. It is left out where the data says it was cancelled.

**A credit note for the whole invoice.** That is not a payment. The invoice is left out of how the customer pays.

**Adding currencies.** {{CONCEPT_DSO_MAIN}} and {{CONCEPT_DSO_OTHER}} are never added. Each currency gets its own list.

**Making up a due date.** {{CONCEPT_DSO_NO_TERMS}} invoices on the example have no due date and no terms. They are
counted and named, and left out of late and overdue.

**A disputed or blocked invoice.** On the example {{CONCEPT_DSO_BLOCKED}} in {{CONCEPT_DSO_MAIN}} is overdue and
disputed. It is kept out of the call list and shown beside it: a call about a disputed invoice is another call.

**One customer under two numbers.** Customers {{CONCEPT_DSO_TWICE}} have the same name. Apart they have
{{CONCEPT_DSO_TWICE_EACH}} overdue; together it would be {{CONCEPT_DSO_TWICE_SUM}}. The notebook says so and merges
nothing, because two numbers with one name can also be two companies. It compares the names without reading them.

**Too many lines.** The counting runs in the notebook's own memory. Above {{CONCEPT_DSO_MAX_LINES}} lines it stops
and says so.

#### On SAP's customer ledger

- SAP's documentation for customer line items names `BSID` as the open items and `BSAD` as the cleared items. Use
  one source for a question: the same lines are also in the journal, and adding both counts them twice
  ([SAP tables](/sap)).
- Amounts have no sign. The debit/credit indicator `SHKZG` says which side a line is on. The notebook reads a debit
  line as an invoice and a credit line as a payment or a credit note.
- SAP's field list has the baseline date for the due date calculation (`ZFBDT`), three day fields (`ZBD1T`, `ZBD2T`
  and the net payment terms period `ZBD3T`) and the due date for net payment (`NETDT`), which SAP derives from the
  others. Where your table has `NETDT` the notebook uses it. Where it does not, the notebook adds the last day field
  that is filled to the baseline date. That rule is the notebook's own: compare a few invoices with the due date your
  SAP shows before you trust it.
- An invoice is paid on its clearing date (`AUGDT`). A part payment names its invoice in `REBZG`.
- A payment block (`ZLSPR`) or a dunning block (`MANSP`) on a line is read as blocked.
- A special G/L indicator (`UMSKZ`) marks lines such as down payments. They are shown apart and are not invoices.
- The invoice's terms key is `ZTERM` on the line. The customer's is `KNB1.ZTERM`, per company code. The notebook
  compares the two, and reads the days of a key from the invoices that carry it.
- A reversed document has the number of its reversal in `BKPF.STBLG`. Without `BKPF` a reversed invoice cannot be told
  from one that was paid on that day.
- Which document types are credit notes differs between systems. You name them in the notebook's first cell.
- The sales order's own terms are not read for SAP. The comparison is with the customer's terms in `KNB1`.

Sources: SAP Help Portal, [Customer Line Items](https://help.sap.com/docs/SAP_ERP/44d76b07aa8e45899a2e83923c3d11ba/9be1febac8274fdfa3563d78bc8dc301.html),
[Accounts Receivable: Line Items](https://help.sap.com/docs/BI_CONTENT_757/a8bf810ad0e94bb4a6527e93881dab18/497b895360b93d58e10000000a174cb4.html),
[Customer Number Compounded with Company Code](https://help.sap.com/docs/SAP_ERP/72b431fb78a649da9c8b46951e64fb88/d1c33d51f7d5246ee10000000a445394.html)
and [Reversal and Reversed document in FI](https://help.sap.com/docs/SUPPORT_CONTENT/fiaccounting/3361878485.html),
read 1 January 2027. Krusgraph is independent and not affiliated with SAP.

#### Measure it yourself, before and after

Krusgraph does not promise that a call list gets you paid sooner. You can find out.

**Note today.** The notebook prints two numbers per currency, for the invoices paid in the last
{{CONCEPT_DSO_MEASURE_MONTHS}} months. On the example, in {{CONCEPT_DSO_MAIN}}:

- Paid {{CONCEPT_DSO_M_DAYS}} days late on average, counted by amount, so a large invoice counts for more.
- {{CONCEPT_DSO_M_SHARE}} of the amount was paid more than {{CONCEPT_DSO_VERY_LATE}} days late.

Write them down with the date, and write down which list you call from.

**Compare in three months.** Run the notebook again and read the same two numbers.

**Other things change them too.** The season. One large customer paying one large invoice. New terms. A price rise.
A month with fewer invoices. So a better number after three months is not proof that the calls did it, and a worse
number is not proof that they did not.

**The fair test.** Call every second customer on the list and leave the others as before. After three months compare
the two halves. They had the same season and the same terms, so what differs between them is more likely the calls.

Open amounts by age on the example, for the same note:

| Age | {{CONCEPT_DSO_MAIN}} | {{CONCEPT_DSO_OTHER}} |
| --- | --- | --- |
{{CONCEPT_DSO_AGES}}

Before this: [Group your customers](/docs/tutorials/group-your-customers).
Next: [Do our suppliers deliver when they say?](/docs/tutorials/do-suppliers-deliver-on-time).

### Do our suppliers deliver when they say?

**The question:** how many days does it take from the day we order until the goods are here, per supplier and item,
and how does that compare with the date we were promised?

**For:** whoever buys, or plans what is bought. You need no SQL. Krusgraph writes one notebook; you run it in Fabric
and read a list.

The easy way to count this flatters the supplier. It takes the first goods receipt of each order line and skips the
lines that never arrived. So this page keeps that simple count beside the fuller one the whole way, and says when the
two tell you the same thing.

**Behind a switch.** This notebook is off until the person who runs your Krusgraph server turns on
`{{CONCEPT_LT_SWITCH}}`. Until then Krusgraph answers that this analysis is planned, and everything else is as before.
You ask for it in an AI assistant connected to Krusgraph; the Krusgraph item in Fabric does not offer it.

#### What you need

SAP's purchasing tables, in a lakehouse:

- the order headers (`EKKO`): the supplier and the order date,
- the order lines (`EKPO`),
- the order history (`EKBE`): the goods receipts,
- the schedule lines (`EKET`): the promised date and quantity. Without this table the notebook counts days, and says
  that it cannot count on time or late.

And enough history: the notebook says something about a supplier only from {{CONCEPT_LT_MIN_LINES}} counted lines in
the last {{CONCEPT_LT_HISTORY_MONTHS}} months. With fewer it says "too few to say".

#### The steps

1. In your AI assistant, ask Krusgraph which analyses your data supports (`analysis_plan`). With the switch on, the
   answer has a part called `{{CONCEPT_LT_KEY}}`: which tables it found, and what is missing if something is.
2. Ask for the notebook (`analysis_notebook_draft` with `{{CONCEPT_LT_ANALYSIS}}`). Krusgraph writes it and runs nothing.
3. Import the notebook in Fabric and look at its first cell. It names the table and column for each part, and the
   choices that are yours: which date the order counts from, which date is the promise, which movement types are
   returns in your system. Krusgraph filled in the names. Correct what is wrong.
4. Run it. It reads each table once and joins nothing in SQL. Then it counts, in plain Python that you can read in the
   notebook. Nothing is forecast and no model is trained.
5. Read what it prints: what it left out and why, the list of suppliers, the simple count beside it, and the lines
   that are overdue today.
6. It writes three tables, {{CONCEPT_LT_TABLES}}, in a schema of their own, for a report.

What it counts, step by step:

- **The goods receipts that stayed.** A cancelled receipt is taken off the receipt before it. A return to the supplier
  is counted and leaves the receipt where it was: the goods did arrive that day.
- **The day of delivery** of a schedule line: the day its whole quantity had been received. Receipts fill the schedule
  lines of an order line in date order.
- **Days:** from the order date to that day.
- **On time or late:** that day against the promised date of the schedule line. A line past its promised date and not
  fully received is late, and stays in the count.
- **Per supplier, and per supplier and item:** the middle value of the days, the two values that half of the lines lie
  between, the longest, and the share of lines on time.

#### What the answer looks like

The example is an invented company, {{CONCEPT_LT_COMPANY}}: {{CONCEPT_LT_ORDERS}} purchase orders to
{{CONCEPT_LT_SUPPLIERS}} supplier numbers, {{CONCEPT_LT_SCHEDULE}} schedule lines and {{CONCEPT_LT_HISTORY}} rows of
order history, read on {{CONCEPT_LT_AS_OF}}. Every number below comes from running the notebook's own code on those
rows. The rows were written to show the cases on this page, so they say nothing about your suppliers.

The rule, in one sentence:

> {{CONCEPT_LT_RULE}}

And the simple count beside it:

> {{CONCEPT_LT_SIMPLE}}

<!-- figure:lt-on-time -->
The suppliers with {{CONCEPT_LT_MIN_LINES}} counted lines or more, the fewest on time first. Days are from the order
date until the whole quantity was there.

| Place | Supplier | Lines | On time | Overdue now | On time, share | Days, middle value | Half of the lines took | Longest | Against the promise, usually | Simple count | Place by simple count |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
{{CONCEPT_LT_LIST}}
<!-- /figure -->

Read three suppliers in that table.

- **Supplier {{CONCEPT_LT_PARTS}} sends a first part on time and the rest weeks later.** The simple count says
  {{CONCEPT_LT_PARTS_SIMPLE}} on time and {{CONCEPT_LT_PARTS_SIMPLE_DAYS}} days, place
  {{CONCEPT_LT_PARTS_SIMPLE_PLACE}}. Counted until the whole quantity was there it is {{CONCEPT_LT_PARTS_SHARE}} on
  time and {{CONCEPT_LT_PARTS_DAYS}} days, usually {{CONCEPT_LT_PARTS_LATE}} days after the promise, place
  {{CONCEPT_LT_PARTS_PLACE}}.
- **Supplier {{CONCEPT_LT_NEVER}} is good when it delivers.** {{CONCEPT_LT_NEVER_RECEIVED}} of its
  {{CONCEPT_LT_NEVER_LINES}} lines came, all on time, so the simple count says {{CONCEPT_LT_NEVER_SIMPLE}}. The other
  {{CONCEPT_LT_NEVER_OVERDUE}} never came; the oldest is {{CONCEPT_LT_NEVER_OLDEST}} days past its date. With them in
  the count it is {{CONCEPT_LT_NEVER_SHARE}}.
- **Supplier {{CONCEPT_LT_STEADY}} is late every time, and by the same amount.** Usually {{CONCEPT_LT_STEADY_LATE}}
  days after the promise, and half of its lines took between {{CONCEPT_LT_STEADY_FROM}} and {{CONCEPT_LT_STEADY_TO}}
  days. You can plan with that. Supplier {{CONCEPT_LT_WIDE}} is harder: its middle value is
  {{CONCEPT_LT_WIDE_DAYS}} days, but half of its lines took anything between {{CONCEPT_LT_WIDE_FROM}} and
  {{CONCEPT_LT_WIDE_TO}}, and the longest {{CONCEPT_LT_WIDE_LONGEST}}. The spread is what you cannot plan around.

Supplier {{CONCEPT_LT_FEW}} has {{CONCEPT_LT_FEW_LINES}} counted lines. It is shown apart, as "too few to say".

The same count per supplier and item, for the {{CONCEPT_LT_ITEM_PAIRS}} pairs with {{CONCEPT_LT_MIN_LINES}} lines or
more ({{CONCEPT_LT_ITEMS_FEW}} have fewer). The first six:

| Supplier | Item | Lines | On time | Overdue now | On time, share | Days, middle value | Half of the lines took |
| --- | --- | --- | --- | --- | --- | --- | --- |
{{CONCEPT_LT_ITEMS}}

And the lines that are past their promised date and not fully received, the oldest first. The first five of
{{CONCEPT_LT_OVERDUE}}:

| Supplier | Purchase order | Item | Promised | Days over | Ordered | Received |
| --- | --- | --- | --- | --- | --- | --- |
{{CONCEPT_LT_OPEN}}

Before the lists, the notebook says what it found and what it left out. On the example:

{{CONCEPT_LT_SAID}}

#### Is the fuller count any better than the simple one?

The notebook answers this on your own rows, two ways.

**1. Do the suppliers come in the same order?** It says so plainly when they do, and then the simple count is enough.
On the example:

> {{CONCEPT_LT_SAME}}

**2. How far apart are the two numbers?** On the example:

> {{CONCEPT_LT_FLATTER}}

The example was written with a supplier that delivers in parts and one whose orders never arrive, which are the two
cases the fuller count is made for. Your suppliers may deliver whole and always. Then the two counts agree, the
notebook says so, and the simple one is the one to use.

#### Which date is the promise?

A schedule line in SAP has a delivery date and a statistical delivery date. On the example they differ on
{{CONCEPT_LT_CHANGED}} schedule lines, all of supplier {{CONCEPT_LT_MOVED}}. Counted against the delivery date,
{{CONCEPT_LT_TWO_DELIVERY}} of {{CONCEPT_LT_TWO_LINES}} lines were on time. Counted against the statistical date,
{{CONCEPT_LT_TWO_STATISTICAL}} were.

The notebook does not know which of the two your company treats as the promise, or whether a date was moved because
the supplier asked or because you did. It counts against the delivery date unless you say otherwise in the first
cell, and it prints both numbers whenever the dates differ.

#### What it cannot say

- **Why** a delivery was late. A late order, a wrong date in the system, a strike and a slow goods receipt desk look
  the same in the rows.
- **Whether the promised date was agreed with the supplier.** It is the date on the schedule line.
- **When the goods physically arrived.** It reads the day the goods receipt was posted.
- **What will happen next time.** It counts what happened. It forecasts nothing.
- **Anything about a supplier with too few lines.**
- **Who the suppliers are.** The notebook reads supplier numbers, not names.

This is a count of delivery days. It is not a check of reorder points, and it proposes no safety stock.

#### Common mistakes

**Joining order lines, schedule lines and the order history.** An order line with three schedule lines and four
receipts comes back as twelve rows. On the example the {{CONCEPT_LT_JOIN_ITEMS}} order lines become
{{CONCEPT_LT_JOIN_ROWS}} rows, and the ordered quantity reads {{CONCEPT_LT_JOIN_SUM}} instead of
{{CONCEPT_LT_JOIN_TRUE}}. The notebook reads each table once and matches them in Python.

**Leaving out what never arrived.** {{CONCEPT_LT_OVERDUE}} schedule lines on the example are past their date and not
fully received, {{CONCEPT_LT_PARTLY}} of them partly. A count of delivered lines alone cannot see them.

**Counting from the first receipt.** {{CONCEPT_LT_SEVERAL}} order lines on the example came in more than one
delivery. The first box is not the order.

**Counting a cancelled receipt as a delivery.** {{CONCEPT_LT_CANCELLED}} receipt on the example was cancelled the day
after and received again later. The cancellation is a row of its own with the opposite sign; the first receipt is
still in the table.

**Reading invoices as receipts.** The order history holds both. {{CONCEPT_LT_NOT_RECEIPTS}} of its rows on the example
are not goods receipts.

**Expecting goods for a service.** {{CONCEPT_LT_SERVICES}} order lines on the example expect no goods receipt. They
would look as if they never arrived. They are left out, and counted.

**A line that was closed.** {{CONCEPT_LT_SHORT}} line on the example was closed with less than was ordered, and
{{CONCEPT_LT_CLOSED_EMPTY}} with nothing received. Neither is overdue for ever: the first counts from its last
receipt, the second is shown and not counted.

**A deleted order line.** {{CONCEPT_LT_DELETED}} on the example. It stays in the table and is left out of the count.

**Several schedule lines on one order line.** Each has its own date and quantity, and is counted by itself.

**Too many rows.** The counting runs in the notebook's own memory. Above {{CONCEPT_LT_MAX_LINES}} rows of one table
it stops and says so.

#### On SAP's purchasing tables

- The order date is the date of the purchasing document (`EKKO-BEDAT`). SAP's lead time extract for SAP Integrated
  Business Planning counts from `EKKO-AEDAT` to `EKBE-CPUDT`; you choose both in the first cell.
- The supplier is `EKKO-LIFNR`, the item `EKPO-MATNR` and the plant `EKPO-WERKS`.
- A schedule line (`EKET`, one per `ETENR`) has the delivery date `EINDT`, the statistical delivery date `SLFDT` and
  the quantity `MENGE`.
- In the order history (`EKBE`) the transaction type `VGABE` is 1 on a goods receipt and 2 on an invoice. The
  debit/credit indicator `SHKZG` is S on a receipt and H on a cancellation or a return. Quantities have no sign.
- Movement type (`BWART`) 101 is a goods receipt for a purchase order and 102 its cancellation. SAP names 122 and 161
  as the usual return types. Which types are returns is set per system, so you can change the list in the first cell.
- SAP's Intrastat report settles a cancellation with the movement closest in time before it, because no reference
  number ties the two together. The notebook does the same.
- The day of a receipt is the posting date `BUDAT`. The day it was entered is `CPUDT`; SAP notes that the two can
  differ.
- `EKPO-ELIKZ` is the final delivery indicator and `EKPO-WEPOS` the goods receipt indicator. A line without the goods
  receipt indicator is read as expecting no goods. Which item categories (`PSTYP`) are services differs between
  systems; you can name them in the first cell.
- These tables hold other purchasing documents than purchase orders, scheduling agreements among them. The notebook
  prints the document categories (`EKKO-BSTYP`) it finds, and you can keep only some of them.

Sources: SAP Help Portal,
[Purchasing Data (Item Level)](https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/e2487053bbe77c1ee10000000a174cb4.html),
[Allocation – Confirmation with Schedule Line](https://help.sap.com/docs/BI_CONTENT_757/45e4eda3753c458ead20c81f77c55921/b0487053bbe77c1ee10000000a174cb4.html),
[Allocation - Confirmation with Goods Receipt](https://help.sap.com/docs/BI_CONTENT_757/45e4eda3753c458ead20c81f77c55921/21497053bbe77c1ee10000000a174cb4.html),
[Lead Times via Extractors](https://help.sap.com/docs/SAP_ERP_SUPPLYCHAIN_INTEGRATION_ADDON_FOR_SAP_INTEGRATED_BUSINESS_PLANNING/ccfe175310e04be9b38087c8df73974d/5bb20fd494f54560a52c776d6af38a1c.html),
[Other Examples of Calculations and Database Fields](https://help.sap.com/docs/SCMCSRLT/26faa609c6e34914ad6b95366c11beeb/8a4b0f08730f10148a21d15a1699a805.html),
[Intrastat Arrival (MM-FT-GOV)](https://help.sap.com/docs/SUPPORT_CONTENT/sd/3362915324.html)
and [Data Volume in AVL](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/26c2d5e366bc44c1a98f2a9212a0c49d/b4775d2546c543ec843ab77a34aae63a.html),
read 2 January 2027. Krusgraph is independent and not affiliated with SAP.

#### Measure it yourself, before and after

Krusgraph does not promise that a list makes a supplier deliver on the day. You can find out.

**Note today.** The notebook prints two numbers. On the example:

- Of the {{CONCEPT_LT_M_LINES}} schedule lines promised in the last {{CONCEPT_LT_MEASURE_MONTHS}} months,
  {{CONCEPT_LT_M_SHARE}} were fully received on or before the promised date.
- {{CONCEPT_LT_M_OVERDUE}} lines are past their promised date and not fully received.

Write them down with the date, and write down which suppliers you took it up with.

**Compare in three months.** Run the notebook again and read the same two numbers.

**Other things change them too.** The season. One large order. A new supplier. A promised date that someone moved.
How quickly goods receipts are entered. So a better number after three months is not proof that the talk did it, and
a worse number is not proof that it did not.

**The fair test.** Take it up with every second supplier on the list and leave the others as before. After three
months compare the two halves.

{{CONCEPT_LT_MONDAY}}

Before this: [Who pays late, and who do we call first?](/docs/tutorials/who-pays-late).
Next: [What lies still in the warehouse?](/docs/tutorials/what-lies-still).

### What lies still in the warehouse?

**The question:** which items have stock that nobody has used for a long time, and how much is that stock valued at?

**For:** whoever answers for a warehouse, or for the money tied up in it. You need no SQL. Krusgraph writes one
notebook; you run it in Fabric and read a list.

The easy way to make this list is "no goods movement for 180 days". It misses the items that were moved from one
shelf to another, bought once more, or booked out by mistake and booked back. So this page keeps that simple list
beside the fuller one the whole way, and says when the two name the same items.

**Behind two switches.** This notebook is off until the person who runs your Krusgraph server turns on
`{{CONCEPT_ST_SWITCH}}`. It reads SAP's inventory tables, and Krusgraph knows those only with `{{CONCEPT_ST_MODULES}}`
on as well. Until then Krusgraph answers that this analysis is planned, and everything else is as before. You ask for
it in an AI assistant connected to Krusgraph; the Krusgraph item in Fabric does not offer it.

#### What you need

SAP's inventory tables, in a lakehouse:

- the goods movements: `MATDOC` from SAP S/4HANA, or `MSEG` with `MKPF` from SAP ERP,
- the stock per storage location (`MARD`),
- the valuation (`MBEW`): the price of each item. Without it the list has days and quantities, and no value.

And two things only you know:

- **Which items are meant to lie still.** A spare part kept for a breakdown should not move. You name those items in
  the first cell, and the notebook shows them apart.
- **How far back the movements go.** The notebook can only see the history it was given, and says how long that is.

#### The steps

1. In your AI assistant, ask Krusgraph which analyses your data supports (`analysis_plan`). With the switches on, the
   answer has a part called `{{CONCEPT_ST_KEY}}`: which tables it found, and what is missing if something is.
2. Ask for the notebook (`analysis_notebook_draft` with `{{CONCEPT_ST_ANALYSIS}}`). Krusgraph writes it and runs nothing.
3. Import the notebook in Fabric and look at its first cell. It names the table and column for each part, the number
   of days, the items that should lie still, and which movement types are transfers, scrapping and cancellations.
   Krusgraph filled in the names and SAP's usual movement types. Correct what is wrong for your system.
4. Run it. It reads each table once and joins nothing in SQL. Then it counts, in plain Python that you can read in the
   notebook. Nothing is forecast and no model is trained.
5. Read what it prints: every movement type it found and how it read it, what it left out and why, the list, the
   simple list beside it, and the items only one of them names.
6. It writes two tables, {{CONCEPT_ST_TABLES}}, in a schema of their own, for a report.

What it counts, step by step:

- **What each movement is.** By its movement type and its direction: a receipt, a use, a transfer, a scrapping or a
  cancellation. A type the lists do not name is read by its direction: taking from stock is use.
- **The last use** of each item in each plant. A use that was cancelled afterwards is not a use. An item that came
  from another plant brings its last use along.
- **The stock** of each item and plant: the stock columns of `MARD`, added over the storage locations.
- **The value:** the stock times the price of one unit. The price is the standard price or the moving average price,
  whichever the item is valued by, divided by its price unit.
- **The list:** items with stock and no use for {{CONCEPT_ST_STILL_DAYS}} days, per plant, the highest value first.

#### What the answer looks like

The example is an invented company, {{CONCEPT_ST_COMPANY}}: two plants, {{CONCEPT_ST_MOVES}} goods movements from
{{CONCEPT_ST_FROM}}, and {{CONCEPT_ST_ITEMS}} items and plants with stock, read on {{CONCEPT_ST_AS_OF}}. Every number
below comes from running the notebook's own code on those rows. The rows were written to show the cases on this page,
so they say nothing about your warehouse. The values have no currency: they are invented.

The rule, in one sentence:

> {{CONCEPT_ST_RULE}}

And the simple list beside it:

> {{CONCEPT_ST_SIMPLE}}

<!-- figure:st-still -->
The {{CONCEPT_ST_PLANT_STILL}} items of plant {{CONCEPT_ST_PLANT}} that lie still by the rule, the highest value first.

| Plant | Item | Stock | Value | Days since the last use | Last use | Last movement | That movement was a | On the simple list |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
{{CONCEPT_ST_LIST}}
<!-- /figure -->

Per plant. Values are added per plant only, never across plants: two plants can be valued in two currencies.

| Plant | Items with stock | Their value | Still, by the rule | Value | Share of the plant's stock value | Still, by the simple list | Value | Only the rule names | Value |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
{{CONCEPT_ST_PLANTS}}

Before the lists, the notebook says what it found and what it left out. On the example:

{{CONCEPT_ST_SAID}}

#### Is the fuller list any better than the simple one?

The notebook answers this on your own rows. It says so plainly when the two lists name the same items, and then the
simple list is enough. On the example:

> {{CONCEPT_ST_SAME}}

So {{CONCEPT_ST_HIDDEN}} of the {{CONCEPT_ST_RULE_ITEMS}} items are missing from the simple list. None of them was
used. Something else happened to them:

- **A transfer** ({{CONCEPT_ST_BY_TRANSFER}} items). Moved to the other plant, or to another storage location. The
  goods are as unused as before, in a new place.
- **A receipt** ({{CONCEPT_ST_BY_RECEIPT}} items). Somebody bought more of an item nobody uses. These are worth a
  question of their own.
- **A cancellation** ({{CONCEPT_ST_BY_REVERSAL}} items). An issue was posted by mistake and cancelled the next day.
  Two movements, and no use.
- **A scrapping** ({{CONCEPT_ST_BY_SCRAP}} items). A part was scrapped. The rest still lies there.

In plant {{CONCEPT_ST_PLANT}} these items are valued at {{CONCEPT_ST_P1_HIDDEN_VALUE}} of the
{{CONCEPT_ST_P1_STILL_VALUE}} that lies still.

The example was written to contain these cases. Your warehouse may have none of them. Then the two lists agree, the
notebook says so, and the simple one is the one to use.

#### What it cannot say

- **Why** an item lies there. A spare part, a last-time buy, a mistake and a product that stopped selling look the
  same in the rows. On the example, {{CONCEPT_ST_EXPECTED}} items are on the list of items that should lie still;
  they are shown apart.
- **What the stock should be.** This is a list to look at. It is not a check of reorder points, and it proposes no
  stock level.
- **What the goods would sell for.** The value is the stock times the price in the valuation table.
- **How long an item lay still before the history begins.** On the example the movements start on
  {{CONCEPT_ST_FROM}}, and {{CONCEPT_ST_UNEXPLAINED}} items have a stock that the movements do not add up to: the
  stock was there before. They have lain still for at least {{CONCEPT_ST_HISTORY_DAYS}} days.
- **Whether a new item will move.** {{CONCEPT_ST_NEW}} items on the example were first received less than
  {{CONCEPT_ST_NEW_DAYS}} days ago. They are shown apart as new.
- **What will be used next month.** It counts what happened. It forecasts nothing.

#### Common mistakes

**Joining stock and movements.** Stock is a level, one number per item and place. Joined to the movements it is
repeated once per movement. Item {{CONCEPT_ST_M_ITEM}} on the example has {{CONCEPT_ST_M_LINES}} movements; its
stock of {{CONCEPT_ST_M_STOCK}} reads {{CONCEPT_ST_M_JOINED}} after a join. The notebook reads each table once.

**Adding quantities without the sign.** A movement quantity is always positive; a separate column says whether it
adds or takes. The movements of item {{CONCEPT_ST_M_ITEM}} add up to {{CONCEPT_ST_M_UNSIGNED}} without the sign and
{{CONCEPT_ST_M_SIGNED}} with it.

**Forgetting the price unit.** A price can be for 100 or 1 000 units. On the example {{CONCEPT_ST_M_PER_UNIT}}
valuation rows are. Without dividing by the price unit, the stock of plant {{CONCEPT_ST_PLANT}} reads
{{CONCEPT_ST_M_VALUE_FLAT}} instead of {{CONCEPT_ST_M_VALUE}}.

**Adding the wrong quantity.** A movement has a quantity in the item's base unit and one in the unit it was entered
in, which can be a box. The issues of item {{CONCEPT_ST_M_ITEM}} are {{CONCEPT_ST_M_ENTERED}} boxes and
{{CONCEPT_ST_M_BASE}} pieces. The notebook reads the base unit.

**Calling a transfer use.** On the example {{CONCEPT_ST_MOVED_IN}} items arrived in the second plant by a transfer.
They are not new there, and they were not used in the first.

**Calling a cancelled issue use.** {{CONCEPT_ST_CANCELLED}} issues on the example were cancelled afterwards.

**Dropping an item without a price.** {{CONCEPT_ST_NO_PRICE}} item on the example has stock and no valuation row. It
is on the list with the value unknown.

**A movement type of your own.** Companies add their own movement types. The notebook prints every type it finds and
how it read it. Look at that list before you use the result.

**Too many rows.** The counting runs in the notebook's own memory. Above {{CONCEPT_ST_MAX_LINES}} rows of one table
it stops and says so. Read one plant at a time.

#### On SAP's inventory tables

- In SAP ERP a goods movement is a line of `MSEG`, and its posting date (`BUDAT`) is on the document header `MKPF`.
  In SAP S/4HANA both are in `MATDOC`.
- Not every row of `MATDOC` is a document line. `RECORD_TYPE` is `MDOC` on the lines; the notebook leaves out the rest
  and counts them.
- The quantity `MENGE` is in the item's base unit and always positive. `SHKZG` is S on a line that adds to stock and
  H on one that takes from it. `ERFMG` is the quantity in the unit of entry.
- `BWART` is the movement type. SAP's list names 101 as a goods receipt, 201, 221 and 261 as goods issues, 301 and
  311 as transfers between plants and between storage locations, 551 and 555 as scrapping, 561 as the initial entry
  of stock, and for each the type that reverses it (102, 202, 262 and so on). The lists in the first cell hold these.
- `MATDOC` marks a cancelled line (`CANCELLED`) and the line that cancels it (`REVERSAL_MOVEMENT`). `MSEG` as read here
  does not, so there a cancellation is matched to the closest earlier movement of the type it reverses.
- `MARD` holds the stock per item, plant and storage location in six columns: unrestricted (`LABST`), in quality
  inspection (`INSME`), blocked (`SPEME`), restricted (`EINME`), in transfer (`UMLME`) and blocked returns (`RETME`). The
  notebook adds all six: blocked stock lies there too.
- In SAP S/4HANA the stock in `MARD` is calculated from the material documents when the system reads the table. A copy
  of the table may hold no stock. The notebook stops and says so, and can then add up the movements instead.
- `MBEW` holds the valuation per item, valuation area (`BWKEY`) and valuation type (`BWTAR`). The price control `VPRSV`
  is S for the standard price (`STPRS`) and V for the moving average price (`VERPR`); `PEINH` is the price unit.
- The notebook takes the plant as the valuation area unless you say otherwise in the first cell, and for an item with
  several valuation types it takes the row without a valuation type. Both are its own choices to check.

Sources: SAP Help Portal,
[Stock Tables and Stock Types](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167795.html),
[New Simplified Data Model (NSDM) for Inventory Management Tables](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167285.html),
[Material Master Data Structures](https://help.sap.com/docs/SUPPORT_CONTENT/ldm/3363506132.html),
[Material Movements from Inventory Management](https://help.sap.com/docs/BI_CONTENT_757/45e4eda3753c458ead20c81f77c55921/e4497053bbe77c1ee10000000a174cb4.html),
[Material Documents](https://help.sap.com/docs/SAP_RESPONSIBLE_DESIGN_AND_PRODUCTION/01d581e7150c42f59b5234a76f5e8d2d/bb05121f825b4bc8a385c75a57fbb917.html),
[Supported Movement Types](https://help.sap.com/docs/IRPA_S4HANA/8ccf76df940e49ce9b02ade5c7a8fd34/a99a1bcb969f4939957469ea7d251e78.html),
[2LIS_03_BX (Stock Initialization)](https://help.sap.com/docs/SUPPORT_CONTENT/bwdabc/3361383111.html),
[How to see the history of the Moving Average Price](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362168392.html)
and [Material Prices](https://help.sap.com/docs/BI_CONTENT_757/d26cb97cca534166b0cd52f94e935524/c24f8853f65d3d58e10000000a174cb4.html),
read 1 and 2 January 2027. Krusgraph is independent and not affiliated with SAP.

#### Measure it yourself, before and after

Krusgraph does not promise that a list makes a warehouse smaller. You can find out.

**Note today.** The notebook prints one line per plant. On the example:

- Plant {{CONCEPT_ST_PLANT}}: {{CONCEPT_ST_PLANT_STILL}} items lie still, valued at {{CONCEPT_ST_P1_STILL_VALUE}}
  ({{CONCEPT_ST_P1_SHARE}} of the plant's stock value).
- Plant {{CONCEPT_ST_P2}}: {{CONCEPT_ST_P2_STILL}} items lie still, valued at {{CONCEPT_ST_P2_STILL_VALUE}}
  ({{CONCEPT_ST_P2_SHARE}} of the plant's stock value).

Write them down with the date, and write down which items you decided about and what you decided.

**Compare in three months.** Run the notebook again and read the same lines.

**Other things change them too.** A price that was changed. A stock count. One large receipt. The season. And the
list grows by itself: every day some item passes {{CONCEPT_ST_STILL_DAYS}} days. So a lower number after three months
is not proof that the decisions did it, and a higher number is not proof that they did not.

**The fair test.** Follow the items, not the total. In three months, read what happened to the items you decided
about, and what happened to the items on the list that nobody decided about.

{{CONCEPT_ST_MONDAY}}

Before this: [Do our suppliers deliver when they say?](/docs/tutorials/do-suppliers-deliver-on-time).
Next: [Did we pay an invoice twice?](/docs/tutorials/invoice-paid-twice).

### Did we pay an invoice twice?

**The question:** are there supplier invoices that look like the same invoice entered twice, and were both paid?

**For:** whoever answers for the supplier ledger. You need no SQL. Krusgraph writes one notebook; you run it in Fabric
and read a list of pairs.

**What you get is pairs to look at, with the reason for each. It is never a verdict.** Two invoices can have the same
amount, the same date and the same supplier and both be right. Only a person who opens the two can say.

The easy way to look for this is the exact match: the same supplier, reference and amount. It misses the invoice
whose number was typed in another way, and it fills the list with the rent. So this page keeps that simple list beside
the fuller one the whole way, and says when the two hold the same pairs.

**Behind a switch.** This notebook is off until the person who runs your Krusgraph server turns on
`{{CONCEPT_IP_SWITCH}}`. Until then Krusgraph answers that this analysis is planned, and everything else is as before.
You ask for it in an AI assistant connected to Krusgraph; the Krusgraph item in Fabric does not offer it.

#### What it reads, and what it never reads

SAP's supplier line items, in a lakehouse: the open items (`BSIK`) and the cleared items (`BSAK`). Without them it
reads the invoices entered in purchasing (`RBKP`), which do not say whether an invoice is cleared.

From each line it reads the company code, the document number, the supplier number, the reference, the invoice
date, the amount and currency, and whether the line is cleared. Nothing else.

- **No names.** Not of suppliers and not of people.
- **No bank details.** The notebook never opens the tables that hold them.
- **No texts.** Not the item text and not the header text.
- **The reference is compared and never shown.** A reference is free text. Somebody may have typed a name or an
  account number into it. The notebook says whether two references are the same, and prints and writes neither.

A pair is named by its two document numbers. You open them in your own system, with your own access.

#### The steps

1. In your AI assistant, ask Krusgraph which analyses your data supports (`analysis_plan`). With the switch on, the
   answer has a part called `{{CONCEPT_IP_KEY}}`: which tables it found, and what is missing if something is.
2. Ask for the notebook (`analysis_notebook_draft` with `{{CONCEPT_IP_ANALYSIS}}`). Krusgraph writes it and runs nothing.
3. Import the notebook in Fabric and look at its first cell. It names the table and column for each part. Two choices
   are yours: which side of the account an invoice is on, and which document types are credit memos and reversals in
   your system. The notebook prints the document types it finds, so you can see.
4. Run it. It reads each table once. Then it compares, in plain Python that you can read in the notebook. No model is
   trained and nothing is scored.
5. Read what it prints: what it left out and why, the pairs, the simple list's size beside them, and what it set apart.
6. It writes two tables, {{CONCEPT_IP_TABLES}}, in a schema of their own. Keep that schema as closed as the ledger.

What it does, step by step:

- **One document is one invoice.** The lines of a document are added. An invoice payable in three instalments has
  three lines, and is never a pair with itself.
- **Payments and down payments are left out**, and counted.
- **Invoices of the same amount and currency are compared two by two.** A pair needs one of five reasons:
  the same reference; the same reference in another company code; a reference that differs only in how it is
  written; the same amount and invoice date with another reference; the same reference, amount and date under another
  supplier number.
- **A recurring invoice is one line.** One supplier, reference and amount on {{CONCEPT_IP_RECURRING_MIN}} or more
  different days is the rent, not a list of pairs.
- **A pair one of which was taken back is set apart.** By a credit memo that names the invoice or was cleared with
  it, or by a reversal.
- **Each pair says whether both, one or none of the two is cleared.** Both cleared comes first.

#### What the answer looks like

The example is an invented company, {{CONCEPT_IP_COMPANY}}: {{CONCEPT_IP_INVOICES}} supplier invoices from
{{CONCEPT_IP_SUPPLIERS}} supplier numbers, read on {{CONCEPT_IP_AS_OF}}. Every number below comes from running the
notebook's own code on those rows. The rows were written to show the cases on this page, so they say nothing about
your ledger.

The rule, in one sentence:

> {{CONCEPT_IP_RULE}}

And the simple list beside it:

> {{CONCEPT_IP_SIMPLE}}

<!-- figure:ip-pairs -->
| What the pair is | Pairs | To look at | On the simple list |
| --- | --- | --- | --- |
{{CONCEPT_IP_REASONS}}
<!-- /figure -->

The {{CONCEPT_IP_PAIRS}} pairs to look at. Both cleared first, then the highest amount.

| | Reason | Status | Amount | Supplier | Document | Invoice date | Second supplier | Second document | Days apart |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
{{CONCEPT_IP_LIST}}

Before the list, the notebook says what it found and what it left out. On the example:

{{CONCEPT_IP_SAID}}

#### Is the fuller list any better than the simple one?

The notebook answers this on your own rows. It says so plainly when the two lists hold the same pairs, and then the
simple list is enough. On the example:

> {{CONCEPT_IP_SAME}}

Two things are different on the example.

- **The simple list is long, and most of it is the rent.** {{CONCEPT_IP_RECURRING_PAIRS}} of its
  {{CONCEPT_IP_SIMPLE_PAIRS}} pairs are {{CONCEPT_IP_RECURRING}} recurring invoices, and {{CONCEPT_IP_CREDITED}} more
  are pairs where one of the two was already taken back. A person who gets that list stops reading it.
- **It cannot see a reference that was typed in another way.** {{CONCEPT_IP_WRITTEN}} pairs differ only in how the
  reference is written, {{CONCEPT_IP_OTHER_NUMBER}} are under another supplier number, and
  {{CONCEPT_IP_SAME_DAY}} have the same amount and date with another reference or none.

The example was written to contain these cases. In your ledger the references may be typed the same way every time
and no supplier may have two numbers. Then the two lists agree, the notebook says so, and the simple one is the one
to use.

Krusgraph already counts the simple list in another place: the row check RC4 of `validate_plan` counts the same exact
match on `RBKP`. This notebook starts from that count and shows the pairs.

#### What it cannot say

- **That an invoice was paid twice.** It says that two invoices look alike and that both are cleared. Cleared usually
  means paid. It can also mean set off against something else.
- **That a pair is a mistake.** Two deliveries of the same goods on the same day give two right invoices.
- **Who did what.** The notebook reads no user name and judges nobody.
- **Whether two supplier numbers are the same supplier.** It reads no name and no address. It sees the same
  reference, amount and date under two numbers, and asks.
- **Anything about invoices that are not in these tables**, or that were paid outside the system.

#### Common mistakes

**Comparing lines and not invoices.** On the example {{CONCEPT_IP_INSTALMENTS}} invoices are payable in three equal
instalments. Compared line by line they give {{CONCEPT_IP_LINE_PAIRS}} pairs of an invoice with itself.

**Counting payments as invoices.** The cleared items hold the payments too: {{CONCEPT_IP_PAYMENTS}} lines on the
example. {{CONCEPT_IP_SPECIAL}} more lines are down payments. Both are left out and counted.

**Calling the rent a duplicate.** {{CONCEPT_IP_RECURRING}} suppliers on the example send the same amount with the
same reference every month.

**Forgetting what was already put right.** {{CONCEPT_IP_CREDITED}} pairs on the example were found before: one
invoice was reversed and entered again, and two were taken back by a credit memo. They are shown apart.

**Showing the reference.** It is free text. The notebook compares it and does not show it.

**Reading a pair as an accusation.** It is a question about two documents.

**Too many rows.** The comparing runs in the notebook's own memory. Above {{CONCEPT_IP_MAX_LINES}} rows of one table
it stops and says so. Read one company code, or from a later date.

#### On SAP's tables

- `BSIK` holds the open supplier items and `BSAK` the cleared ones. A line is keyed by company code (`BUKRS`),
  document number (`BELNR`), fiscal year (`GJAHR`) and line (`BUZEI`).
- The supplier is `LIFNR`, the reference `XBLNR`, the invoice date `BLDAT`, the amount in document currency `WRBTR`
  with `WAERS`, the debit/credit indicator `SHKZG`, the document type `BLART`, the special G/L indicator `UMSKZ`, the
  payment block `ZLSPR`, the clearing document `AUGBL`, and `REBZG` the invoice a line belongs to.
- `RBKP` holds the header of an invoice entered in purchasing: `XBLNR`, `BLDAT`, the gross amount `RMWWR`, `XRECH`
  (set on an invoice, empty on a credit memo) and `STBLG`, the document that reversed it.
- SAP has its own check when an invoice is entered. It compares supplier, currency and gross amount, and, where
  switched on, company code, reference and invoice date. It is set per supplier, it only runs when a reference is
  entered, and it gives no message when an invoice was cancelled and entered again. This notebook looks afterwards,
  at what is in the tables.
- Which side of the account an invoice is on, and which document types are credit memos, reversals and payments, the
  notebook takes from you in the first cell. It prints the lines per side and document type so that you can check.

Sources: SAP Help Portal,
[Accounts Payable: Line Items](https://help.sap.com/docs/BI_CONTENT_757/a8bf810ad0e94bb4a6527e93881dab18/53c88953d7363d58e10000000a174cb4.html),
[Invoice Verification](https://help.sap.com/docs/BI_CONTENT_757/05535c1b453c4901acc0e53ca0191744/57dad06449114814919000e27dfb255e.html)
and [Check for Duplication of Invoice Entry](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/af9ef57f504840d2b81be8667206d485/a971b6531de6b64ce10000000a174cb4.html),
read 2 January 2027. Krusgraph is independent and not affiliated with SAP.

#### Measure it yourself, before and after

Krusgraph does not promise that any pair is an invoice paid twice. You can find out.

**Note today.** The notebook prints two numbers. On the example: {{CONCEPT_IP_PAIRS}} pairs to look at, of which
both invoices are cleared in {{CONCEPT_IP_BOTH}}. Then open the pairs, and write beside each what it was: the same
invoice, or two invoices. That third number is yours, and it is the one that means something.

**Compare in three months.** Run the notebook again for the invoices dated since today, and do the same.

**Other things change them too.** More invoices. A new supplier. A new way of typing references. Whether SAP's own
check is switched on for a supplier. So fewer pairs after three months is not proof that the looking did it.

**The fair test.** Count what you found, not what the list holds: of the pairs a person looked at, how many were the
same invoice. If that is none, twice in a row, the list is not worth your time, and the simple one will do.

{{CONCEPT_IP_MONDAY}}

Before this: [What lies still in the warehouse?](/docs/tutorials/what-lies-still).

## How it works

What the parts are and how they fit together. The examples on these pages are generated by the engine from the
synthetic shop schema each time a page is rendered: the same schema the [example on /check](/check?example=sample) runs
in your browser, with no account. One sample followed step by step, with the numbers the code gives:
[A worked example](/docs/concepts/worked-example). The whole flow in one picture: [Architecture](/docs/concepts/architecture).

### The short version

<!-- figure:docs-film-the-short-version -->
In 43 seconds: from your tables to a checked plan, a dry run, your yes and what was built. [Film](/static/media/krusgraph-docs-the-short-version.mp4). Made with AI. Synthetic data.
<!-- /figure -->

{{PRODUCT}} sits between the AI client you ask in and Microsoft Fabric. It reads table and column metadata, makes one
plan of keys and relationships with the rule behind each one, counts checks against the rows as queries in Fabric, and
creates Fabric items from that plan only when you ask. Four parts, with how far each has been tested:

<!-- figure:how-it-works -->
{{CONCEPT_PARTS}}
<!-- /figure -->

**Build on the relationships you've reviewed.** Once the plan is reviewed and checked, the same plan gives:

- **Documentation of the schema:** a data dictionary in Markdown, or dbt tests, with the checks you ran.
  [What you can ask](#what-you-can-ask).
- **What an app needs:** an API for GraphQL from the plan and the setup steps an app still needs.
  [Use with Lovable](/lovable).
- **Model drafts:** a Power BI semantic model in TMDL, or a Fabric IQ ontology draft (preview), with the same keys and
  relationships. [Fabric IQ: the same graph as an ontology](#fabric-iq-the-same-graph-as-an-ontology).

<!-- figure:docs-film-from-business-to-builder -->
**From business to builder.** In 54 seconds: keys, joins and doubled totals, for someone who knows the business but not SQL. [Film](/static/media/krusgraph-docs-from-business-to-builder.mp4). Made with AI. Synthetic data.
<!-- /figure -->

### Architecture

{{PRODUCT}} is one engine with three ways in. It reads your tables where they are, and what it builds is created in
your own Fabric workspace.

<!-- figure:architecture -->
{{CONCEPT_ARCHITECTURE}}
<!-- /figure -->

#### How it runs

The same three ways in, with the address each one reaches, who signs in, and what a tool call leaves behind.

<!-- figure:hosted-architecture -->
- **Where you ask.** An AI client with an MCP client, where you ask in a chat and it calls the tools. {{PRODUCT}} for
  Fabric, the {{PRODUCT}} item in your workspace with its editor inside Fabric. The {{PRODUCT}} app, the guided chat
  in your browser.
- **{{PRODUCT}}, hosted in Azure, Sweden Central.** `/mcp` is the MCP server; a creating tool answers with a dry run
  first. `/mcp/read` is the [read-only address](/docs/get-started/read-only-address-for-agents-you-build-yourself): no
  creating tools, no row values. `workload.krusgraph.com` is the editor in Fabric's frame and the engine it calls.
  `krusgraph.com` is where the {{PRODUCT}} app is: a dry run first, then a person confirms the names. Behind them is
  one engine, which proposes keys and links by fixed, named rules (no AI model) and counts them against your rows with
  counting queries.
- **Your Microsoft Fabric.** The engine reaches it as you: the SQL endpoint for names, types and counting queries, and
  Fabric's REST APIs to create the items you asked for, after your yes. Your tables stay where they are, in a
  lakehouse, a warehouse or a SQL database. The Fabric item icons in the sketch are Microsoft's, shown unchanged
  beside the names Lakehouse, Warehouse and SQL database.
- **Microsoft Entra ID.** You sign in with your Microsoft work account. The permissions are delegated only, so every
  call runs as you, with your own Fabric rights. An administrator approves the app once and can revoke it.
- **Not kept.** No table contents are stored. Sample rows and query results pass through to your MCP client while a call
  runs and are not kept. Names and counts are kept for a short time by the item in Fabric and the guided path:
  [what, and how long](/privacy#background-operations-and-the-guided-path).
- **The usage record.** Each tool call leaves one record: the tool's name, the outcome, the duration, whether it was a
  dry run and, at most, a salted hash of the tenant id. No user id, no IP address, no workspace, table or column
  names, no queries or results.
<!-- /figure -->

What a sign-in keeps, and for how long, is on [What it accesses](/docs/hosting-and-permissions/what-it-accesses) and
on the [privacy page](/privacy).

#### What the app reads and builds

The same flow for the {{PRODUCT}} app, item by item: the sources it reads in your Fabric workspace, what it does in
between, and the Fabric items it creates after your yes. Each Fabric item is shown with its own icon and name.

<!-- figure:fabric-diagram -->
{{CONCEPT_FABRIC_DIAGRAM}}
<!-- /figure -->

#### Which APIs it calls in Fabric

{{PRODUCT}} calls four APIs in your Fabric, each as the signed-in person and each with its own delegated permission.

- **Fabric REST API:** lists workspaces and items, reads definitions, creates and updates items after your yes.
- **SQL analytics endpoint:** table and column names, counting queries, sample rows you ask for, views after your yes.
- **Power BI REST API:** how a semantic model's refresh ended, and DAX figures to check a report.
- **OneLake:** files under `Files/krusgraph` in a lakehouse. The {{PRODUCT}} item asks for this permission; the hosted
  server does not.

A create is sent only after your yes to its dry run. If Fabric gives no answer, {{PRODUCT}} does not send it again; it
asks you to look for the item first. Each call, when it runs and what switches it on:
[The APIs Krusgraph calls in Fabric]({{GITHUB}}/blob/main/docs/ARCHITECTURE.md#the-apis-krusgraph-calls-in-fabric).

**Go deeper.**

- [What it accesses](/docs/hosting-and-permissions/what-it-accesses): each delegated permission, and the data path of a request.
- [Two ways in, one plan](/docs/get-started/two-ways-in-one-plan): the item in Fabric and the MCP server, side by side.
- [Sources](/docs/concepts/sources): which kinds of tables can be read, and how far each has been tested.
- [Tool reference](/docs/reference): each tool, what it reads, returns or changes, and its test status.
- [ARCHITECTURE.md on GitHub]({{GITHUB}}/blob/main/docs/ARCHITECTURE.md): the code-level view, with the engine's modules and the platform adapters.

### How relationships are inferred

<!-- figure:docs-film-how-relationships-are-inferred -->
In 44 seconds: how a named rule links two tables, and what is never guessed. [Film](/static/media/krusgraph-docs-how-relationships-are-inferred.mp4). Made with AI. Synthetic data.
<!-- /figure -->

A lakehouse has no declared keys, so names are all there is — and every result says which rule produced it,
so you can overrule it. Declared keys and foreign keys (warehouses) always win. A column that could point at
two tables is reported, never guessed; a column no rule matches is left unlinked and you can pass it as
`confirmed`. The [example on /check](/check?example=sample) shows the rules on a synthetic schema, and
[A worked example](/docs/concepts/worked-example) follows that schema from its tables to a dry run. The rules, in the engine's own words:

{{RULES_TABLE}}

Names are matched literally first. When nothing matches, a small documented **synonym table** is tried: abbreviations
(`cust`, `prod`, `ord`, `emp`, `dept`, `acct`, …), Swedish and German business words in singular and plural (`kund`/`kunder`,
`artikel`/`artiklar`, `leverantör`, `kunde`/`kunden`, `bestellung`, `rechnung`, `mitarbeiter`, …), after transliteration of
`å ä ö ü ß`; a leading `dim_`, `dimension_`, `fact_` or `tbl_` is not part of a table's name, nor a leading word that every
table name of the schema shares (`bronze_`, `src_`, `saleslt_`; listed under `name_prefix` and on each relationship it
affects), a date table is keyed by its `Date` column of a date type, and `_sk`/`_bk` count as key suffixes. Every
match that rests on the table is listed under `synonyms` in `plan_backend` and on the relationship's `note`, and counts as
the weakest rule (R4), so the plan never hides that it translated a name. Measured on eleven schemas; the
five public schemas that need no synonyms are unchanged to the number.

**Krusgraph's own silver tables.** The silver step writes one text column per composite key and per composite link,
named after the columns it joins (`MANDT` + `KUNNR` -> `MANDT_KUNNR_key`). A plan made on those silver tables reads
them back: a table whose key (from the pack or a name rule) has its combined column takes that column as its key, and a
link whose source has the combined column of its source columns becomes a one-column link to the target's combined key,
with the same rule, also where the pack maps different names (`LIKP.MANDT_KUNAG_key` -> `KNA1.MANDT_KUNNR_key`). The
link's note names the columns it combines. A `_key` column that matches no key or link of the plan stays unlinked, and
`validate_plan` counts these links on the rows like any other.

More on how they interact, with examples: https://github.com/Krusmaster/fabric-backend#how-the-relationships-are-inferred

A table that holds the pairs of two other tables (rule K4, a junction) is a bridge:
[When does a many-to-many relationship need a bridge table?](/docs/answers/bridge-table-many-to-many)

The rules as formulas, with the code and a worked example: [keys by name](/docs/concepts/mathematics#keys-by-name-rules-k0-to-k5),
[relationships by name](/docs/concepts/mathematics#relationships-by-name-rules-r0-to-r4) and
[the SAP pack lookup](/docs/concepts/mathematics#the-sap-pack-lookup).

### How {{PRODUCT}} uses graph theory

<!-- figure:docs-film-graph-theory -->
In 40 seconds: tables as nodes, relationships as edges, and what the graph tells you. [Film](/static/media/krusgraph-docs-graph-theory.mp4). Made with AI. Synthetic data.
<!-- /figure -->

The plan is a graph: tables are nodes, relationships are edges from the many side to the one side, and every edge
carries a certainty from its rule (declared or confirmed 1.0; checked against the data 0.9; R1 0.8; R2 0.6; R3 to
R6 0.5; between two schemas X3 0.9 and X4 0.7). `fabric_backend/graphs.py` is plain Python and deterministic: the same plan always gives the same answer.
What each method does for you, in plain terms:

- **Roles** (`analyze_schema`): a table that points at several others and nothing points at is a fact table; one that
  is pointed at and points at little is a dimension; a table whose key is just two references (a junction) is a bridge.
  The numbers that decided each role are in the answer, so you can disagree.
- **Centrality**: in/out degree says what a table refers to and what refers to it; betweenness says how often a
  table sits on the route between two others; PageRank on the directed graph says where the references end up
  (shared dimensions score high). The top ten is where to start reading an unknown schema.
- **Subject areas**: label propagation on the undirected graph groups tables that are more connected to each other
  than to the rest; each area is named after its most central table. A first cut at the domains in a lakehouse.
- **Ambiguity**: every relationship beyond a spanning forest closes a cycle, and any two tables on a cycle can be
  reached two ways. That is exactly what makes filter paths ambiguous in a Power BI model, so the answer lists the
  cycles and the pairs, and the maximum spanning forest (highest certainty first) says which relationships can be active
  at once; `semantic_model_draft` uses it for active/inactive.
- **Paths** (`join_path`): the shortest path counts hops; the safest path (Dijkstra on cost = 1/certainty) prefers
  declared and R1 links. When they differ the answer says why.
- **Link prediction** (`suggest_relationships`): a column with a reference suffix and the type of another table's
  key, in no relationship yet, is a candidate; a name that resembles the target, or a target the table already
  reaches in two hops, ranks it higher; then the data decides — the share of its values that exist in the target key.
  Nothing is applied; you pass the suggestion you accept as `confirmed`.

Unit-tested on the synthetic shop schema and the public benchmark schemas; `analyze_schema` and `suggest_relationships`
were run against the demo workspace (synthetic shop data) on 26 October 2026: the one column outside every relationship, `orders.ship_to_id`, came back with
every value present in `addresses.address_id` (15 distinct values) and well below that for the other candidates. On
27 October 2026, after the ranking was fixed, `addresses.address_id` came first before the data check (3.94 against
1.5 or less) and held for every value after it (inclusion 1.0). The [guided demo](/check?example=sample&guide=1) walks through this column on the
synthetic sample: the suggestion, its data check and the decision that stays yours.

<!-- figure:docs-film-graph-algorithms -->
**Under the hood: the algorithms.** In 49 seconds: shortest and safest join paths, roles by degree, and one active path per pair. [Film](/static/media/krusgraph-docs-graph-algorithms.mp4). Made with AI. Synthetic data.
<!-- /figure -->

<!-- figure:docs-film-why-a-graph -->
**Why a graph, and why GraphQL.** In 55 seconds: REST call after call, one nested GraphQL query, and the relationships the API needs. [Film](/static/media/krusgraph-docs-why-a-graph.mp4). Made with AI. Synthetic data.
<!-- /figure -->

The formulas behind each of these methods, the code that computes them and a worked example on the shop sample:
[The mathematics behind the rules and checks](/docs/concepts/mathematics).

### The mathematics behind the rules and checks

What each rule and check computes, written as mathematics, then as the code and SQL that compute it, then as the
step of {{PRODUCT}} that uses the result. The same text is in the repository as
[ALGORITHMS.md](https://github.com/Krusmaster/fabric-backend/blob/main/fabric_backend/page_templates/ALGORITHMS.md).

{{ALGORITHMS}}

### A worked example: from seven tables to a checked plan

One sample followed from its tables to a dry run, with the answers the code gives at each step and what is left for a
person to decide. The sample is the synthetic shop that the [guided demo](/check?example=sample&guide=1) and the
`start` tool's sample use: seven tables with invented shop names and no declared keys. The rules themselves are on
[How relationships are inferred](/docs/concepts/how-relationships-are-inferred), and the formulas behind the checks on
[The mathematics behind the rules and checks](/docs/concepts/mathematics).

#### How the numbers on this page were made

Every figure below is an answer of the code in the repository, run on the rows that `fabric_backend/seed.py` generates
(the same rows every run). The plan from the names is `plan()` on the schema alone. The answers of `plan_backend`,
`validate_plan` and `create_semantic_model` are those tools' own code with the sign-in and the source lookup replaced and
the SQL run on the sample's rows in an in-memory SQLite database. A source of your own gives other numbers.
`tests/test_case1_worked_example.py` recomputes each figure, table row and quoted answer on this page, so a change of the
rules or of the sample fails that test until the page is corrected.

#### The seven tables

| Table | Columns | Rows |
| --- | --- | --- |
| `customers` | `customer_id, name, country` | 10 |
| `categories` | `id, name` | 3 |
| `products` | `product_id, name, category_id, list_price` | 8 |
| `addresses` | `address_id, customer_id, city` | 17 |
| `orders` | `order_id, customer_id, order_date, ship_to_id` | 60 |
| `order_items` | `order_id, line_no, product_id, quantity` | 134 |
| `audit_log` | `event, customer_id, happened_at` | 40 |

That is 23 columns and 272 rows in all. No table declares a primary key or a foreign key, so the names are what the
plan starts from.

#### The plan from the names

`plan_backend` reads the table and column names and answers with one line per key and per relationship, each with the
id of the rule that produced it. On the names alone the summary reads:

> 7 tables, 6 with keys, 6 relationships

| Table | Key | Rule |
| --- | --- | --- |
| `customers` | `customer_id` | K2 |
| `categories` | `id` | K2 |
| `products` | `product_id` | K2 |
| `addresses` | `address_id` | K2 |
| `orders` | `order_id` | K2 |
| `order_items` | `order_id` + `line_no` | K5 |
| `audit_log` | no key | K3 |

Five keys come from rule K2 (a column named `id` or after its table) and one from K5: `order_items` has no column
that names a key, so its key is the reference to the header table plus the line number. `audit_log` has neither, so it
gets no key (K3). It can still be queried and can point at other tables; nothing can point at it.

| Column | Points at | Rule |
| --- | --- | --- |
| `products.category_id` | `categories.id` | R1 |
| `addresses.customer_id` | `customers.customer_id` | R1 |
| `orders.customer_id` | `customers.customer_id` | R1 |
| `order_items.order_id` | `orders.order_id` | R1 |
| `order_items.product_id` | `products.product_id` | R1 |
| `audit_log.customer_id` | `customers.customer_id` | R1 |

All six relationships come from rule R1: the column is named after the table it points at, and that table has a
single key.

**What a person decides here.** Whether each line is right. The rule id says why the line is there, and a line you
disagree with can be overruled: `keys` sets a table's key (the rule then reads K1, given by the caller) and
`confirmed` sets a relationship. Nothing has been counted yet, so at this point every line is a candidate.

#### The column no naming rule places

One column that looks like a reference is in no relationship above: `orders.ship_to_id`. No table is called `ship_to`,
and no key is called `ship_to_id`. The plan from the names says so and leaves the column unlinked:

`orders.ship_to_id`: no rule matched: not named after another table, and not another table's key name

It is not linked by a guess, because a whole number fits more than one key. Counted on the sample's rows, the values
of `orders.ship_to_id` are found in two keys:

| Candidate key | Values found | Distinct values of the column |
| --- | --- | --- |
| `addresses.address_id` | 60 of 60 | 15 |
| `customers.customer_id` | 35 of 60 | 15 |

Small whole numbers overlap, so a count alone would also have found more than half of the values among the
customers. What separates the two is the name and the count, taken as one: `ship_to` is a role word for an address, and
every value is an address. That is rule R5, and it runs when the plan has a connection to the rows. `plan_backend` on
the sample's rows then answers:

> 7 tables, 6 with keys, 7 relationships

> R5 counted 1 code or role column(s) in the rows: 1 counting query(ies), at most 200 distinct values of a column each

and the seventh relationship carries what was counted as its note:

> R5 (role column), counted in the rows: 15 of 15 value(s) of orders.ship_to_id are in addresses.address_id, same type family (number)

The note counts different values, 15 of 15; the table above counts rows, 60 of 60. Both are the same finding.

> 7 tables: 6 with a counted key, 0 with a key by name only, 1 without a key; 7 links proposed, 1 counted, 1 hold; 0 columns that look like references are unlinked.

<!-- figure:worked-example-tables -->
The seven tables as boxes, with the row count of each. A key column carries the id of its rule: K2 on five tables, K5
on the two key columns of `order_items`, and no key on `audit_log` (K3). A solid arrow runs from each column that
refers to another table to the key it points at, by rule R1: `products.category_id` to `categories`,
`order_items.product_id` to `products`, `order_items.order_id` to `orders`, and `customer_id` on `orders`, `addresses`
and `audit_log` to `customers`. One dashed arrow, by rule R5, runs from `orders.ship_to_id` to `addresses`.
<!-- /figure -->

Had a value been missing from `addresses`, or had two tables qualified, R5 would have listed the link under
`proposed` with the reason and applied nothing.

**What a person decides here.** What the column means. The count shows that every `ship_to_id` is an existing
address. It does not show that the address is where the order was shipped. On the sample, the guided path asks this
as a question in its Decide step, with Accept and Reject:

> Does orders.ship_to_id point at addresses? orders.ship_to_id is not named after any table, so no naming rule linked it.

#### What an ambiguous column looks like

The shop has no ambiguous column: `ambiguous` is an empty list in both answers above. To show the report, take the same
schema with one more table, `producers` keyed by `producer_id`, and one more column, `order_items.prod_id`. The
abbreviation `prod` answers to both `products` and `producers`, and the plan reports the column instead of choosing:

`{"table": "order_items", "column": "prod_id", "candidates": ["products", "producers"], "rule": "R4"}`

> 1 ambiguous columns not applied — see plan.ambiguous

The plan keeps its six relationships, and none of them uses `prod_id`. A person who knows which table is meant passes
that relationship as `confirmed`.

#### The check against the rows

`validate_plan` counts each key and each relationship of the plan against the rows. On the sample that is 13 counts,
and the answer's summary reads:

> Keys: 6 of 6 hold. Links: 7 of 7 hold. The plan also asks 1 open question.

<!-- figure:worked-example-names-then-rows -->
Three steps, top to bottom. First `plan_backend` reads the names and proposes keys and links, each with the id of its
rule; with a connection to the rows it also counts the role column (R5). Then `validate_plan` counts each key and each
link of the plan against the rows. Last, a person decides: the plan's open question is the table without a key, and
the counts show that the data agrees with the plan today, not what a link means.
<!-- /figure -->

| Key of | Rows | Distinct key values | Rows with a NULL in the key |
| --- | --- | --- | --- |
| `customers` | 10 | 10 | 0 |
| `categories` | 3 | 3 | 0 |
| `products` | 8 | 8 | 0 |
| `addresses` | 17 | 17 | 0 |
| `orders` | 60 | 60 | 0 |
| `order_items` | 134 | 134 | 0 |

A key holds when it has as many distinct values as the table has rows and no NULL: 232 rows in the six tables with a
key, and no duplicate.

| Relationship | Rule | Rows with a value | Rows with no matching key (orphans) |
| --- | --- | --- | --- |
| `products.category_id` → `categories` | R1 | 8 | 0 |
| `addresses.customer_id` → `customers` | R1 | 17 | 0 |
| `orders.customer_id` → `customers` | R1 | 60 | 0 |
| `order_items.order_id` → `orders` | R1 | 134 | 0 |
| `order_items.product_id` → `products` | R1 | 134 | 0 |
| `audit_log.customer_id` → `customers` | R1 | 40 | 0 |
| `orders.ship_to_id` → `addresses` | R5 | 60 | 0 |

The open question is `audit_log`, the table without a key: no count can answer what identifies one of its rows. The
answer ends with what the counts do and do not say:

> Counts over the whole tables at the moment of the call. They show the data agrees with the plan today; they do not prove the meaning, and new rows can change them.

**What a person decides here.** Whether `audit_log` needs a key at all (a log that is only counted and filtered does
not), and what to do about a key or relationship that fails. On the sample none fails. On a source of your own a
failing line comes with its counts, and the choice is between correcting the data, correcting the plan with `keys`
or `confirmed`, and leaving the line out.

#### The total that would double

The same answer names one amount that a join would repeat. `products.list_price` is a number on `products`, and
`order_items` points at `products`: 16.75 `order_items` rows for each `products` row on average, between 13 and 27.
A sum of the list price over the joined rows counts each product once per order line. The `start` tool's sample
shows the two sums:

> products.list_price summed over the joined order_items rows: 22 610.90; once per products row: 1 666.60 (about 13.6x).

<!-- figure:worked-example-doubled-total -->
Two bars drawn to scale, with the two sums quoted above: the list price summed once per `products` row, a short bar,
and the same column summed over the joined `order_items` rows, a bar as wide as the sketch. Under them, what to do
instead: sum the list price on `products`, one row per product, and join the result, or sum an amount that sits on
`order_items`.
<!-- /figure -->

and `validate_plan` says what to do instead:

> Aggregate list_price on products (one row per products) and join the result, or sum a order_items amount; never SUM(products.list_price) over order_items rows.

The same holds between any header and its lines. For the orders and their lines the sample's proof line reads:

> 134 order_items rows over 60 orders rows: an amount on orders summed over order_items would count each orders row 2.2× on average. Sum order_items per orders row first.

**What a person decides here.** At which level each amount is summed in the reports that will be built. The check
finds where a number sits and how many rows repeat it. Whether a report sums it over the lines is not in the plan.

#### The dry run of one creating tool

Every creating tool answers with a dry run unless it is called with `dry_run=false`. `create_semantic_model` with the
name `shop_model` on the sample answers that it would send one request (a POST) that creates one semantic model item
named `shop_model`, with 14 definition files, 8 of them table files. Nothing was sent. Its summary:

| In the model | The dry run says |
| --- | --- |
| Tables | 7, and a date table named `Calendar` |
| Relationships, active | 6 |
| Relationships, inactive | 1 |
| Measures | 5: Rows in orders, Rows in order_items, Total quantity, Rows in audit_log, Order amount |
| Tables without a key | 1: `audit_log` |
| Storage mode | directLake (SQL analytics endpoint) |
| Date table range | 2026-01-01 to 2026-12-31 (the data's years, 2026-09-01 to 2026-10-31) |

The inactive relationship is `orders.ship_to_id` → `addresses`. The dry run gives the reason:

> it would close a cycle with orders - customers - addresses; the active path has certainty 0.8, this link 0.5

`products.list_price`, the amount from the step before, gets no default sum in the model. The order amount is a
measure of its own, `SUMX('order_items', 'order_items'[quantity] * RELATED('products'[list_price]))`, and the dry run
states what that price is:

> The price comes from products.list_price, one row per products, as it stands at query time: a list price, not necessarily the price paid, and a later change of it changes the history. Check against an invoiced amount if there is one.

Two things in the draft were read from the rows, and the answer lists them:

> Dates: 2026-09-01 to 2026-10-31 in orders.order_date; the calendar spans those whole years.

> order_items.quantity: whole numbers only, so its sum is formatted as a whole number.

`audit_log.happened_at` is not related to the date table, because it is a date with a time of day. Creating the item
needs the permission the answer names, `SemanticModel.ReadWrite.All or Item.ReadWrite.All`; the dry run does not.

**What a person decides here.** The name of the item, which of two paths between the same tables is the active one,
whether a list price is the right price for an order amount, and then whether to create the item at all. The item is
created when the tool is called again with `dry_run=false`.

#### What a person decides

| Step | The code answers | A person decides |
| --- | --- | --- |
| **The plan from the names** | Each key and relationship with the id of the rule behind it, and the tables without a key. | Whether each line is right; a key or relationship you know replaces the rule's. |
| **The column no naming rule places** | The column as unlinked, or with rows the count behind rule R5; an ambiguous column with its candidates. | What the column means, and for an ambiguous column which table it points at. |
| **The check against the rows** | For each key the rows, distinct values and NULLs; for each relationship the rows with no matching key. | What to do about a line that fails, and whether a table without a key needs one. |
| **The total that would double** | Which amount sits on a header table, and how many line rows repeat it. | At which level each amount is summed in the reports. |
| **The dry run** | What the tool would create, by name, and what it would leave inactive or out. | The names, the active path, and whether to create. |

#### Try it yourself

- **In the browser, with no account.** [The guided demo](/check?example=sample&guide=1) runs the same sample.
- **In an AI assistant.** After [Connect](/docs/get-started/connect), type *start Krusgraph with the sample*. The
  sample path reads nothing in Fabric and creates nothing.
- **From the repository.** The plan from the names, in Python:

```python
from fabric_backend import seed
from fabric_backend.infer import plan

p = plan(seed.schema("shop"))
print(p.summary())
for table, (columns, rule) in p.keys.items():
    print(table, columns, rule)
for r in p.relationships:
    print(r.source, r.source_cols, "->", r.target, r.target_cols, r.rule)
```

Next: [Review, check, then create](/docs/explore-and-check/review-check-then-create) is the same order of work on a
source of your own. [A worked example on SAP tables](/docs/concepts/sap-worked-example) follows a synthetic SAP-shaped
sample through the same steps.

### Ontologies

<!-- figure:docs-film-ontologies -->
In 41 seconds: business names for your tables, and a Fabric IQ ontology from the same checked plan. [Film](/static/media/krusgraph-docs-ontologies.mp4). Made with AI. Synthetic data.
<!-- /figure -->

An ontology gives your tables and relationships business names. Each table becomes an **entity type** with
properties and a **key**, and each relationship becomes a **relationship type** between two entity types, with a
binding to the table and columns it comes from. In Fabric this is Fabric IQ's ontology item (preview); the ontology agent
and data agents use it as context.

**A key is one property, a string or an integer.** A table whose key is one such column gets it as the entity type's
key. A composite key (two columns or more) cannot be one property, so a person chooses: pick one of its columns, or add
a column that combines them. {{PRODUCT}} does not choose for you: the entity type is drafted without a key, and the
draft's summary says why. On the shop schema that is {{CONCEPT_COMPOSITE}}.

What the engine drafts from the shop schema: {{CONCEPT_ONTOLOGY_COUNTS}}.

<!-- figure:ontology -->
{{CONCEPT_ENTITIES}}

Relationship types, each from a relationship in the plan:

{{CONCEPT_REL_TYPES}}
<!-- /figure -->

{{CONCEPT_ONTOLOGY_STATUS}} The [example on /check](/check?example=sample#check-evidence) offers the same ontology as an
RDF/XML file to download for Microsoft's Ontology Playground ({{CONCEPT_RDFXML_STATUS}}). How the draft maps to the
ontology item, and why {{PRODUCT}} comes before it, is in [Fabric IQ: the same graph as an ontology](#fabric-iq-the-same-graph-as-an-ontology).

### Data products

<!-- figure:docs-film-data-products -->
In 42 seconds: what a data product is, and the domains and contracts drafted from your plan. [Film](/static/media/krusgraph-docs-data-products.mp4). Made with AI. Synthetic data.
<!-- /figure -->

A **data product** is a domain's tables offered to the rest of the organisation: it has an **owner**, an
**interface** (the keys other domains use) and a **contract** that says what they can rely on. A **domain** is a group
of tables that belong together; in Fabric, a domain is set up by a Fabric administrator, and workspaces are assigned
to it.

**{{PRODUCT}} proposes; you decide.** `domain_draft` groups the plan's tables by how strongly their keys and
relationships tie them together, keeps a header with its lines, names each group and writes one contract per domain in
the Open Data Contract Standard (ODCS) v3.2.0. It creates nothing: your administrator creates the Fabric domain, and
you decide who owns each data product. A table without a key is left unassigned, because a contract cannot promise its
rows are unique.

What the engine proposes for the shop schema: {{CONCEPT_DOMAIN_NAMES}}, with one interface between them.

<!-- figure:domains -->
{{CONCEPT_DOMAINS}}
<!-- /figure -->

The start of the contract for the domain that uses the interface, cut from the draft the engine wrote:

```yaml
{{CONCEPT_ODCS}}
```

Status: {{CONCEPT_DOMAIN_STATUS}}. The domain proposals and their contracts are drafts to review, and nothing in
Fabric is created from them. On [/check](/check?example=sample) the example shows the same domains on its map under
**Proposed domains**.

#### Which data products can your tables give?

A catalog of classic data products says what one row is, what makes it unique, and what is easy to add up wrongly.
{{PRODUCT}} matches your tables to it by their names, keys and links, and counts the rows. Some of the products, and
systems whose tables hold what they need:

| Data product | It answers | Systems whose tables give it |
| --- | --- | --- |
| Sales order | What is the order intake per customer and month? | SAP, Salesforce, Dynamics 365, Infor M3, Oracle E-Business Suite, Odoo, WooCommerce, Dolibarr |
| Customer invoice | What is the revenue per customer and month? | SAP, Dynamics 365, Fortnox, Peppol invoices, Odoo, Stripe, Dolibarr |
| Open receivables | Which invoices are not fully paid, and how much is left? | SAP, Dynamics 365, Odoo; or worked out from invoices and payments |
| Payment and bank transaction | Which payments are not matched to an invoice? | Fortnox, Dolibarr; bank files and Stripe, with the invoices from another system |
| Ledger and account balance | What was the balance per account at the end of the period? | Ledger: SAP, Dynamics 365, Odoo; both: SIE files |
| Case | Which customers open the most cases? | Salesforce, Dynamics 365, Zendesk, ServiceNow |

The tables have to be in Fabric already: {{PRODUCT}} reads them there and connects to none of these systems. The
table names come from {{PRODUCT}}'s packs and source cards.

When the operator of the server has turned suggestions on (`KRUSGRAPH_PRODUCT_SUGGESTIONS`, off by default), each product comes
with what can be done about it. On a small invented company the answer had these two lines:

> Sales order: can be built now, from Auftraege and Auftragspositionen. Counted: every key is unique, and every row of
> Auftragspositionen finds its header. Not in the plan yet, for a person to confirm: 3 of its keys and links.

> Customer invoice: can be built with a gap, from Rechnungen. Gap: no table with its lines was found; Rechnungen: the key
> RechnungsNr is not unique: 3 rows with a key, 2 different.

Fixed rules decide, not an AI model, and nothing is created: the next call is a draft, or the keys a person has to confirm
first. Who owns the product is for you to appoint. The whole catalog and the table per system are in
[DATA-PRODUCT-CATALOG.md](https://github.com/Krusmaster/fabric-backend/blob/main/docs/DATA-PRODUCT-CATALOG.md).

More: [Domain-driven design for data](/docs/concepts/domain-driven-design-for-data), where such a proposal is right and
wrong, and [Data mesh on Microsoft Fabric](/docs/concepts/data-mesh-on-microsoft-fabric), who owns what between the domains.
[Intent-driven design](/docs/concepts/intent-driven-design) starts from the question a product should answer.

### Domain-driven design for data

Domain-driven design is a way to cut a large system into parts that each have one model and one set of words. It was
written for software. This page says what its main ideas mean in tables, what {{PRODUCT}} proposes from a schema, and
where that proposal is wrong or cannot know. A schema shows how tables are coupled through keys. It does not show how
people work, or what they mean by a word.

#### The ideas, in tables

The words in quotation marks are Microsoft Learn's, read on 28 December 2026
([domain analysis](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/domain-analysis),
[tactical DDD](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/tactical-ddd)). The third column is our
reading for data: Learn writes about services, and describes an aggregate as a boundary for transactions.

| Idea | What it is | In tables |
| --- | --- | --- |
| Bounded context | "The boundary within a domain where a specific domain model applies" | A group of tables in which every name has one meaning, and one team can say what it is |
| Shared (ubiquitous) language | "A shared vocabulary" that developers and domain experts make "within each bounded context" | Table and column names. The same word may mean two things in two contexts, and then the contexts need to say so |
| Aggregate | "A consistency boundary around one or more entities", with exactly one of them as the root | A header with its lines: the lines have no life without the header, and their key starts with the header's key |
| Reference by identity | "Reference other aggregates by identity only" | A key column: `order_lines` holds a `product_id`, not the product's name |
| Context map | "Documents the relationships between bounded contexts" | The list of key columns that cross from one group to another, and which side owns each key |

#### An example, run

**Synthetic data.** Alpha AB is made up: thirteen tables for orders, invoices, stock and shipments, with no declared
keys. `domain_draft`'s code gives this for them. The list is written by the engine when the page is made.

<!-- figure:ddd-map -->
{{CONCEPT_DDD_DRAFT}}
<!-- /figure -->

Read it as a context map. There are two proposed contexts and two links between them, and the links go in opposite
directions: an order line needs a product, and a shipment needs an order. Neither side is only a supplier to the other.

**The aggregates.** A table whose key holds its reference to another table is kept with that table, so a header and its
lines never land in two domains:

{{CONCEPT_DDD_AGGREGATES}}

#### Where the proposal is right, wrong, or cannot know

- **Right: headers and lines.** Orders, invoices and shipments each stay with their lines. That follows from the keys,
  and it is what most people would draw.
- **Cannot know: whose table `stock_levels` is.** Its key is a warehouse and a product, so it is a table between two
  others, not the lines of one, and no rule says which it belongs with. Here both are in the same domain, so it goes
  there. With the two in different domains the draft leaves it out, says why, and asks you under `questions`.
- **Wrong for many companies: invoices beside orders.** Invoices point at orders and at customers, so by keys they
  belong there. If finance answers for invoices and payments, the boundary goes between them, and no key says that.
- **Wrong name: products.** Four of the five tables in that domain are about warehouses and shipments. The name is the
  table the others point at most, not what the group does. People at Alpha AB would say logistics.
- **Cannot know: words.** `quantity` is in `order_lines`, where it is what was ordered, and in `shipment_lines`, where
  it is what was sent. `amount` is in `invoice_lines`, where it is billed, and in `payments`, where it is paid, and
  those two sit in the same proposed domain. `name` is in three tables. The draft does not list such words and does not
  warn about them.
- **Cannot know: a link no name shows.** `returns.document_no` holds an order number. No naming rule reads it that way,
  so `returns` is left unassigned instead of guessed.
- **Left out on purpose: `status_log`.** It has no key, so a contract cannot promise that its rows are unique.

**The proposal depends on names.** Take the draft with `returns` linked, as in step 1 below: still two domains. Rename
`products.product_id` to `sku`, change nothing else, and the same code finds no key in `products`. The two domains
become three, invoices leave orders for a domain of their own, and
`products` and `stock_levels` are unassigned. A small change in one table moved a boundary somewhere else, and
real schemas often have less regular names than this one. Use the
draft to start a discussion about the boundaries, and keep the boundaries people agree on written down.

#### How a person changes it

1. **Confirm a link.** Pass `returns.document_no` → `orders.order_id` in `confirmed`, and `returns` joins the orders
   domain. On the made-up rows all 5 returns find their order. A link that is wrong is fixed the same way: a confirmed
   link replaces what the rules would have said about that column.
2. **Rename.** The names are proposals. Use the words the people in the domain use.
3. **Give your own cut.** Pass `domains` to `domain_draft`: each domain's name and its tables. They are kept as you
   gave them, with one contract each. The answer lists tables you left out or named twice and names that are no table,
   and it counts the links that cross between your domains. A domain can be a single table, which the draft never
   proposes. The same example with a person's four domains is on
   [Data mesh on Microsoft Fabric](/docs/concepts/data-mesh-on-microsoft-fabric#a-worked-example-with-counts).
4. **Write the words down.** For each word used in two contexts, one sentence per context. The ontology is one place for
   them ([Ontologies](/docs/concepts/ontologies)).

#### Sources

Read on 28 December 2026: Microsoft Learn,
[Use domain analysis to model microservices](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/domain-analysis)
(dated 23 February 2026) and
[Use tactical DDD to design microservices](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/tactical-ddd)
(dated 25 February 2026). How the split is made, step by step:
[DOMAINS.md]({{GITHUB}}/blob/main/docs/DOMAINS.md).

Next: [Data products](/docs/concepts/data-products), what each domain offers the others, and
[Intent-driven design](/docs/concepts/intent-driven-design), which starts from the question instead of the tables.

### Data mesh on Microsoft Fabric

A data mesh is a way to organise who answers for data: the teams that know it own it, and the rest of the organisation
uses it as a product. It is mostly about people. This page goes through its four principles, says what Fabric has for
each, what {{PRODUCT}} drafts, and what stays with you.

Microsoft Learn is careful about what Fabric does: "Currently, Microsoft Fabric's data mesh architecture primarily
supports organizing data into domains and enabling data consumers to be able to filter and find content by domain", and
some governance "can be delegated to domain-level control"
([Fabric domains](https://learn.microsoft.com/en-us/fabric/governance/domains), read on 28 December 2026).

#### The four principles

The names of the principles are from
[AWS Prescriptive Guidance](https://docs.aws.amazon.com/prescriptive-guidance/latest/strategy-data-mesh/introduction.html).
What the table says about Fabric follows Microsoft Learn, read on 28 December 2026.

| Principle | In Fabric | What {{PRODUCT}} drafts | What stays with people |
| --- | --- | --- | --- |
| **Domain ownership** | A domain groups workspaces, and a subdomain groups them further. A Fabric administrator creates domains and names their admins | Which tables belong together, with the reason for each | Creating the domain, and naming who owns it |
| **Data as a product** | A workspace holds the items. The OneLake catalog lets people pick a domain and filter on endorsement | A contract per domain: columns, keys, links and the checks for them. With an owner you name, a catalog entry | What the product promises, to whom, and how fresh it is |
| **Self-service platform** | One OneLake for every workspace. A shortcut shows another domain's table without a copy | The same plan, checks and drafts for each domain, by fixed rules | Which workspaces and capacities each team gets |
| **Federated governance** | Some tenant settings can be overridden per domain, such as who reviews items and the default sensitivity label | The rules a contract can check, and a drift monitor that reports changed keys and columns | The policy: which rules everyone follows, and what happens when one is broken |

Five details from Learn that change how you plan:

- **A domain gives no access.** "Domain assignment doesn't affect item visibility or accessibility"
  ([Fabric domains](https://learn.microsoft.com/en-us/fabric/governance/domains)). Roles and item permissions do that.
- **A workspace is the unit.** Workspaces are assigned to domains, and every item in the workspace follows. Tables of two
  domains in one lakehouse cannot be in two Fabric domains.
- **Endorsement has three badges.** Anyone who can write to an item can mark it as ready to share. The other two are
  given only by people a Fabric administrator names, and the review of quality can be delegated to a domain
  ([Endorsement](https://learn.microsoft.com/en-us/fabric/governance/endorsement-overview)).
- **A shortcut reads as the person who asks.** That person needs permission on the target table. Some engines pass the
  item owner's identity instead. "If you move, rename, or delete a target path, the shortcut can break"
  ([OneLake shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts)).
- **Fabric does not hold the link for you.** A primary or foreign key in a Fabric warehouse is declared as "NOT ENFORCED"
  ([Table constraints](https://learn.microsoft.com/en-us/fabric/data-warehouse/table-constraints)). A link between two
  domains is true only as long as somebody counts it.

#### Who owns the relationship between two domains

Each side owns its half, and somebody has to own the agreement. This is our advice, not a rule from Fabric or from Learn:

- **The domain that owns the key** promises that the key is unique, that it keeps its name and meaning, and that a row
  others refer to is marked as withdrawn, not deleted.
- **The domain that holds the reference** promises to use the key as it is given, and to count the rows that find
  nothing. The rule for that is in its contract.
- **The agreement** names one person on each side and what happens when the count is not zero. The two teams write it.
  In domain-driven design this is the Customer-Supplier pattern, where "the teams negotiate the contract between them"
  ([domain analysis](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/domain-analysis)).

#### A worked example, with counts

**Synthetic data.** Alpha AB is the made-up company from
[Domain-driven design for data](/docs/concepts/domain-driven-design-for-data): thirteen tables, for which the draft
proposes two domains and two links between them. Suppose the people there cut it their own way, into four. The cut is
theirs, given to `domain_draft` as `domains`; the links and the counts below are the engine's, from made-up rows.

<!-- figure:mesh-cut -->
{{CONCEPT_MESH_CUT}}
<!-- /figure -->

{{CONCEPT_MESH_CROSSING}}

Three things to read from it:

1. **A finer cut has more agreements.** Two domains had 2 links between them. Four domains have 6, between four pairs of
   teams. Each is something to agree on and to count.
2. **The owner of the key sees nothing wrong.** The catalogue has deleted product 11. Its own key is unique in all 10
   rows, so its own contract holds. The 5 rows that find nothing are in logistics: 3 shipment lines and 2 stock levels.
   Only a count across the boundary shows it, and only an agreement says who puts it right.
3. **The draft hid it.** In the proposed two domains, products and shipments sit together, so those links are not listed
   as an interface. The count was the same; the question of who answers for it was not asked.

The check in the contract the engine wrote for the shipment lines, with the last count:

```yaml
{{CONCEPT_MESH_RULE}}
```

Nothing runs this rule by itself. The query names both tables in one schema, so if the two domains keep their tables in
different lakehouses, logistics needs the catalogue's table in its own first, for example as a shortcut.

**A count does not change the draft.** With the rows counted, the proposal has the same domains, names and contract ids
as before; the counts are added to each rule. A changed or renamed column can still move a boundary. Decide the names
once, and pass the agreed cut in `domains` when you draft again.

#### What {{PRODUCT}} does not do

- It does not create a Fabric domain or assign a workspace. That takes a Fabric administrator.
- It does not appoint an owner, or guess one. A name you give is written in the draft.
- It does not enforce a contract. `validate_plan` counts when you ask, and the drift monitor reports what changed. A
  broken rule stops nothing.
- It does not decide policy, and sets no badge, label or permission.
- `domain_draft` reads one schema at a time, so a link to a table in another lakehouse is not in its map. Whether the
  same customer is in two systems is a separate count
  ([Match records across systems](/docs/explore-and-check/match-records-across-systems)).

#### When a mesh is not worth it

A mesh means more meetings: each link between two domains is an agreement someone keeps. AWS says that it "adds complexities
to architecture", and that it may suit organisations with "decoupled business units that operate autonomously"
([Data Analytics Lens](https://docs.aws.amazon.com/wellarchitected/latest/analytics-lens/data-mesh.html)). Our advice is
to leave it when:

- **One small team does all of it.** The people who own the key and the people who use it are the same people. Agree on
  names, count the links, and stop there.
- **There is one source system.** One system has one data model. Splitting it makes boundaries that the system does
  not have.
- **Nobody will own a domain.** A domain without an owner is a folder.

The parts are useful without the rest: shared words, a header kept with its lines, a contract for the two or three
tables others read, and a count of the links between them.

#### Sources

Read on 28 December 2026. Microsoft Learn:
[Fabric domains](https://learn.microsoft.com/en-us/fabric/governance/domains) (dated 30 November 2026),
[Domain analysis](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/domain-analysis) (23 February 2026),
[Best practices for planning and creating domains](https://learn.microsoft.com/en-us/fabric/governance/domains-best-practices)
(15 October 2024), [Create Domain](https://learn.microsoft.com/en-us/rest/api/fabric/admin/domains/create-domain) in the
REST API, [Endorsement](https://learn.microsoft.com/en-us/fabric/governance/endorsement-overview) (11 July 2024),
[OneLake catalog, Explore](https://learn.microsoft.com/en-us/fabric/governance/onelake-catalog-explore) (8 October 2026),
[OneLake shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts) (5 November 2026),
[Workspaces](https://learn.microsoft.com/en-us/fabric/fundamentals/workspaces) (9 November 2026),
[Delegate tenant settings](https://learn.microsoft.com/en-us/fabric/admin/delegate-settings) (16 November 2023) and
[Table constraints](https://learn.microsoft.com/en-us/fabric/data-warehouse/table-constraints) (8 September 2026).
AWS: [Prescriptive Guidance on data mesh](https://docs.aws.amazon.com/prescriptive-guidance/latest/strategy-data-mesh/introduction.html)
and the [Data Analytics Lens](https://docs.aws.amazon.com/wellarchitected/latest/analytics-lens/data-mesh.html).

Next: [Data products](/docs/concepts/data-products), with a contract to read, and
[Intent-driven design](/docs/concepts/intent-driven-design), which decides which product to make first.

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft or Amazon. Microsoft, Microsoft
Fabric and OneLake are trademarks of the Microsoft group of companies. AWS is a trademark of Amazon.com, Inc. or its
affiliates.*

### How they connect

Everything comes from the same reviewed plan: {{CONCEPT_PLAN_COUNTS}} on the shop schema, each with the rule behind
it, counted against the rows and corrected by you through `keys` and `confirmed`. The API for GraphQL, the Power BI
semantic model, the ontology and the data products are each written from that plan, so they agree on how the tables
relate: change the plan once, and each is written again from it.

<!-- figure:connect -->
{{CONCEPT_FLOW}}
<!-- /figure -->

One relationship, {{CONCEPT_INTERFACE}}, in each of them:

{{CONCEPT_TRACE}}

A table without a key stays out wherever a key is needed: {{CONCEPT_UNASSIGNED}} has no entity key in the ontology and
no domain among the data products. What each piece is, and how far creating it has been tested, is in
[One plan, five Fabric pieces](#one-plan-five-fabric-pieces).

### Where it runs

Two choices shape an agent for a task: where it runs, and how capable an agent the task needs. Where it runs should
follow where your data access is: files on a laptop, a database in-house, your own Azure tenant or your Fabric through
the hosted service. {{PRODUCT}} is the same engine in four places, and each place can do a different part of a task.

<!-- figure:where -->
{{CONCEPT_WHERE}}
<!-- /figure -->

{{CONCEPT_WHERE_NOTES}}

### Krusgraph as a tree

A picture of how the parts fit, as the founder draws it. The roots are the sources, the trunk is the checked plan, the
branches and leaves are what is built and used, and the sunlight is what the business asks for.

<!-- figure:krusgraph-tree -->
- **Sunlight: the requirements.** What the business wants to know, in plain words. A tree grows toward the light, and
  the requirements decide which branches are worth building. `requirements_draft` matches a list of requests to the
  checked plan ([Intent-driven design](/docs/concepts/intent-driven-design)).
- **Leaves and branches: what is built and used.** Reports on a semantic model. Questions and answers through a data
  agent, Copilot or an assistant connected over MCP. An API for GraphQL for apps. An ontology. Notebooks, one of them
  a Data Science notebook that writes a feature table for machine learning. Each is created from the plan after a dry
  run and your yes ([One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)).
- **Trunk: the checked plan.** The keys, the links and your decisions about them, counted against your rows. Every
  leaf stands on it, so a report and an assistant's answer rest on the same keys and links
  ([Review, check, then create](/docs/explore-and-check/review-check-then-create)).
- **Roots: the sources.** A lakehouse, a warehouse, a SQL database, a mirrored database (SAP tables among them),
  Dataverse tables landed by Link to Microsoft Fabric, and files once they are loaded as tables
  ([Sources](/docs/concepts/sources)).
<!-- /figure -->

#### What the picture says

- **One trunk.** Everything that is built comes from one plan. Change the plan once, and each item is written again
  from it ([How they connect](/docs/concepts/how-they-connect)).
- **The roots reach into Fabric, not into your systems.** {{PRODUCT}} reads tables once they have landed in Fabric,
  with the signed-in person's own permissions. It does not connect to a source system and moves no rows.
- **The sunlight decides what is worth building.** The plan and the check work without a list of requirements. What
  the requirements add is the reason for each item: which tables a question needs, what is missing, and which report
  or view answers it. Without a question there is nothing to build toward.

#### How it grows

{{PRODUCT}} grows with each source you add and each decision you accept. Three things make the tree larger, and none of
them happens by itself:

1. **You add a source.** Another schema, another lakehouse or another system's tables: the plan covers more tables,
   and the links between the old and the new ones are proposed and counted
   ([the guide in the repository]({{GITHUB}}/blob/main/docs/MULTI-SOURCE.md)).
2. **You accept a decision.** Each key or link you accept, reject or add is kept with the data product, in the
   {{PRODUCT}} item or in the review file, and applies again the next time the plan is read
   ([Keep your review](/docs/explore-and-check/keep-your-review)).
3. **A release adds rules or a pack.** New rules and new knowledge packs, such as the SAP pack, arrive in releases, each
   listed in [What's new](/docs/reference/what-s-new) and in the changelog.

{{PRODUCT}} does not learn from your data, and it uses no AI model to infer keys, links or business rules. The same
tables and the same decisions give the same plan.

#### Where the picture stops

A drawing has no status column. The kinds of sources and items in it have been tested to different depths: a lakehouse is
the most tested source, a mirrored database is experimental, Dataverse tables and SAP tables have been tested on synthetic
data only, and a data agent is experimental. The [tool reference](/docs/reference/tools) and [Known
limitations](/docs/reference/known-limitations) say where each one stands.

### Sources

A lakehouse with schemas, read through its SQL analytics endpoint. **Experimental:** warehouses and Fabric SQL databases, read the same way through their SQL endpoint
and covered by unit tests; warehouses also give declared keys and foreign keys (rules K0 and R0). **Experimental:** the
mirrored and Snowflake item types below. Tables a lakehouse holds as OneLake shortcuts (to another lakehouse, a
warehouse, ADLS or S3) are listed by its SQL analytics endpoint like its own tables, so they are planned with it.

{{PRODUCT}} reads sources through Fabric, so data that lives elsewhere takes one of two routes:

1. **Bring it into Fabric.** A *Snowflake database* item, a *Mirrored database* (Snowflake, Azure SQL, Cosmos DB, SAP via
   Datasphere, …), a *Mirrored Azure Databricks catalog* or a *Mirrored catalog* (preview) is a source like a lakehouse:
   `list_sources` shows it, `plan_backend` plans it and `create_backend` builds the API over its SQL analytics endpoint.
   The item is set up once in the Fabric portal; {{PRODUCT}} reads the endpoint id from the item, as Microsoft's REST
   specification documents it for each of these item types. Experimental.
2. **Plan it where it is.** The engine reads `INFORMATION_SCHEMA`, which Snowflake and Databricks (Unity Catalog)
   expose like the Fabric SQL endpoint does. The open-source library, the CLI and the local `fabric-backend-mcp` server
   give you the graph, the rules, the diagram and the Rayfin entities straight from those systems (the local server
   with an adapter for each, `KRUSGRAPH_PLATFORM=snowflake` or `KRUSGRAPH_PLATFORM=databricks`,
   [below](#databricks-draft-only)); the API for GraphQL item is a Fabric object, so that last step needs route 1.

Which key rules can apply depends on how the tables are read:

- **Mirrored into Fabric (route 1).** No declared keys arrive with the mirrored tables, so rules K0 (declared primary
  key) and R0 (declared foreign key) find nothing. Keys and relationships come from names and from counts in the rows
  ([Tables mirrored from Snowflake or Azure Databricks](/docs/concepts/mirrored-snowflake-databricks)).
- **Snowflake, the local server's adapter (route 2).** It connects to Snowflake itself and reads the declared primary and
  foreign keys, which Snowflake records but does not enforce on standard tables. Snowflake's `INFORMATION_SCHEMA` has no
  `KEY_COLUMN_USAGE` view, so the key columns come from `SHOW PRIMARY KEYS` and `SHOW IMPORTED KEYS`; a declared key
  becomes K0 or R0, and `validate_plan` says whether it holds. When those commands are refused, keys and links come from
  names. Draft only.
- **Snowflake, the library on a connection of your own (route 2).** `fabric_backend.plan_from(execute=...)` reads
  `INFORMATION_SCHEMA` only. Without a `KEY_COLUMN_USAGE` view it finds no declared keys, so keys come from names (K2, K4
  or K5) and are shown as such.
- **Databricks (route 2).** Unity Catalog's `information_schema` has the informational primary and foreign keys, read by
  the library and by the local server's adapter as declared keys (K0, R0). Draft only.

The item types, routes and `sqlEndpointProperties` follow Microsoft's published REST specification; these source types are
experimental. What mirroring brings along from Snowflake or Azure Databricks, what it leaves out, and what that means for
the plan: [Tables mirrored from Snowflake or Azure Databricks](/docs/concepts/mirrored-snowflake-databricks).

Nordic ERP systems (Business Central, Dynamics 365 Finance and Supply Chain Management, Fortnox, Visma.net, Monitor): how
each one lands in Fabric, what Krusgraph recognises in it, what is built and what is only designed, and the steps from
landed tables to a dry run and create are in [the Nordic pack guide in the
repository](https://github.com/Krusmaster/fabric-backend/blob/main/docs/NORDIC-PACK.md). Of these, only Business Central
has a pack today.

### Tables mirrored from Snowflake or Azure Databricks

{{PRODUCT}} reads Microsoft Fabric. A Snowflake database or an Azure Databricks Unity Catalog catalog that is mirrored
into Fabric is a source like a lakehouse ([Sources](/docs/concepts/sources)): its tables are read through the item's
SQL analytics endpoint. This page says what Microsoft documents that mirroring brings into Fabric, what its lists leave
out, and what that means for a plan.

What this page says about mirroring follows Microsoft Learn, read on 26 December 2026. Reading a mirrored item is
experimental in {{PRODUCT}}. {{PRODUCT}} is independent and not affiliated with Snowflake or Databricks.

#### What comes along

| Source | What Microsoft Learn lists | Page |
| --- | --- | --- |
| Snowflake | Managed tables, Iceberg tables (through a storage connection), views and materialized views. Mirroring manages "the replication of managed table and view data into OneLake and conversion to Parquet". External, transient, temporary and dynamic tables are listed as not supported | [Mirroring Snowflake](https://learn.microsoft.com/en-us/fabric/mirroring/snowflake), [limitations](https://learn.microsoft.com/en-us/fabric/mirroring/snowflake-limitations) |
| Azure Databricks | "Only the Azure Databricks catalog structure is mirrored to Fabric and the underlying catalog data is accessed through shortcuts." The metadata that is kept in step: schemas, tables, materialized views and streaming tables | [Mirroring Azure Databricks Unity Catalog](https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks) |

Both give the mirrored item a SQL analytics endpoint in Fabric. That endpoint is what {{PRODUCT}} reads: the tables,
their columns and types, and the rows.

#### What does not

- **Declared primary and foreign keys.** Both platforms let you declare them. On Snowflake's standard tables a primary key
  and a foreign key are "Optional, not enforced" ([Snowflake:
  constraints](https://docs.snowflake.com/en/sql-reference/constraints-overview)); on Databricks they "are informational
  only and aren't enforced" ([Databricks: constraints](https://docs.databricks.com/aws/en/tables/constraints)). None of
  the Learn pages above names primary keys, foreign keys or constraints among what is mirrored, and the Azure Databricks
  tutorial has you "configure the relationships between tables" by hand in the semantic model
  ([tutorial](https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks-tutorial)). Our reading is that declared
  keys do not come along. That is a reading of what the lists leave out, not a sentence on Learn.
- **Snowflake semantic views.** A semantic view is a schema-level object that holds business metrics, entities and
  their relationships
  ([Snowflake: semantic views](https://docs.snowflake.com/en/user-guide/views-semantic/overview)). Learn's list of
  Snowflake object types for mirroring does not have it.
- **Databricks views and metric views.** Learn says of a mirrored catalog: "Views and metric views don't appear."
  ([Mirroring Azure Databricks Unity Catalog](https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks)).
  Views are also in the list of table types that are not supported, with tables with RLS/CLM policies, Lakehouse
  federated tables and Delta Sharing tables
  ([limitations](https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks-limitations)). A metric view is
  where Unity Catalog keeps measure definitions
  ([Databricks: metric views](https://docs.databricks.com/aws/en/uc-semantics/metric-views)).

So the tables arrive, and the model somebody built on them in Snowflake or Databricks stays there.

#### What that means for rules K0 and R0

K0 is "declared primary key" and R0 is "declared foreign key"
([How relationships are inferred](/docs/concepts/how-relationships-are-inferred)). With no declared keys on the Fabric
side of a mirrored source, K0 and R0 find nothing there. The plan is made by the other rules:

- a key comes from a name (K2, K4 or K5), or from a count in the rows where the row profile is on (K6);
- a relationship comes from a name (R1, R2, R3 or R4), or from a count in the rows (R5 or R6);
- a column that could point at two tables is reported as ambiguous, and a column no rule matches is left unlinked.

Every line of the plan names its rule, so the plan never shows a key by name as a declared one. A key that was
declared in Snowflake or in Unity Catalog is not marked as declared in a plan read from the mirrored copy: if its
name follows a rule, the plan gives it that name rule.

#### Confirm relationships with validate_plan

A key or a relationship from a name is a candidate until it is counted. `validate_plan` counts each key of the plan
(empty values and duplicates) and each relationship (references with no matching row) on the rows, through the
mirrored item's SQL analytics endpoint in Fabric. {{PRODUCT}} sends no query to Snowflake or Databricks.

An example on the synthetic shop sample, which is not a mirrored source. `orders.ship_to_id` is named after no table,
so no name rule links it. A declared foreign key would have said where it points; without one, the rows are counted:

| Candidate key | Values of `orders.ship_to_id` found |
| --- | --- |
| `addresses.address_id` | 60 of 60 |
| `customers.customer_id` | 35 of 60 |

Small whole numbers overlap, so more than half of the values are also customer numbers. Only `addresses` holds all
60 of 60, and 35 of 60 is not a relationship. The count shows that every `ship_to_id` is an existing address; it does
not show what the column means. A person accepts or rejects the link, and an accepted link is passed as `confirmed`
and counted by `validate_plan` like any other
([A worked example](/docs/concepts/worked-example#the-column-no-naming-rule-places)).

#### Status

Listing a mirrored item, planning it and reading its endpoint are experimental. Reading Snowflake or Databricks where the data is, with the local server, is Draft only and described in the repository
([Snowflake]({{GITHUB}}/blob/main/docs/SNOWFLAKE.md), [Databricks]({{GITHUB}}/blob/main/docs/DATABRICKS.md)); there a
declared key is read as K0 or R0.

### In a move to Microsoft Fabric

A move to Fabric copies the tables. It does not tell Fabric how they connect. {{PRODUCT}} starts once the tables have
landed in OneLake, whatever moved them, and works out the connections before anything is built on them.

#### What it does after the tables land

- **A plan by fixed rules.** `plan_backend` proposes the keys and the relationships, each with the rule that produced
  it ([How relationships are inferred](/docs/concepts/how-relationships-are-inferred)). A column that could mean more
  than one thing is reported, not guessed.
- **Counted on the rows.** `validate_plan` counts each key and each relationship on the landed rows and lists what
  does not hold: references with no matching row, key values that repeat, and amounts on a header that would be
  summed once per line, so the total doubles ([Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled)).
- **A person decides.** You accept or reject each key and link, and you can give keys the names do not show
  ([Review, check, then create](/docs/explore-and-check/review-check-then-create)).
- **Built from the reviewed plan.** The semantic model, the report, the silver and gold notebooks, the pipeline, the
  gold views and the ontology, each after a dry run and your yes
  ([One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)).
- **Hand-over and upkeep.** `data_dictionary` writes the tables and columns as a document to hand over; `lineage` says
  what builds on a source's tables; the drift monitor (`drift_monitor_draft`, `create_drift_monitor`) is a notebook and
  a pipeline that compare the plan with the last one, meant to run each night. Each tool's status is in the [tool reference](/docs/reference/tools).

#### What it does not do

- It moves no rows. Mirroring, a Copy job or a shortcut does that, set up by a person in Fabric.
- It does not convert code, reports or pipelines from the old system: stored procedures, jobs, dashboards and load
  flows are not translated.
- It does not compare the landed tables with the source system.

Two early tracks are the exceptions, each with its own limits:

- **Snowflake and Azure Databricks.** `plan_migration` reads the metadata a customer exports from the source (tables,
  columns, views and declared keys, as files), plans each object's target in Fabric, checks each view's SQL against
  Fabric's T-SQL by fixed rules, and puts row counts and totals from both sides next to each other. It connects to nothing
  on the source and creates nothing in Fabric. It is in the local server and the CLI only, not on the hosted server or in
  Krusgraph for Fabric. The steps are in [the guide in the
  repository]({{GITHUB}}/blob/main/docs/MIGRATE-DATABRICKS-SNOWFLAKE.md)).
- **Qlik to Power BI.** Three drafts, below.

#### The semantic layer you already have

A semantic layer in Snowflake, Databricks or dbt says which tables there are, what identifies a row, how the tables link
and how a number is calculated. That is meaning, not data, and it is a file. {{PRODUCT}} can read it, count its links on the
rows that landed in Fabric, and draft a semantic model from what holds.

<!-- figure:migration-layer-flow -->
1. **The meaning is a file.** A Snowflake semantic view, a Databricks metric view, dbt's `semantic_manifest.json`, or any of
   them as an [Apache Ossie (incubating)](https://ossie.apache.org/) file. If you have the platform's own file, give that one.
2. **The rows travel another way.** Mirroring or a copy job, set up by a person. {{PRODUCT}} moves no rows.
3. **Each link is counted** on the landed rows. A semantic layer says that a link is there; the count says whether it holds.
4. **What holds goes to a semantic model draft,** with the metrics that can be written in DAX by a fixed rule.
5. **The rest is listed with the reason,** and nothing is created in Fabric.
<!-- /figure -->

What follows, and what does not:

| In the old platform | In Fabric |
| --- | --- |
| A dataset or logical table | matched to the landed table by name; one that matches none is named |
| A key | counted: unique and never empty, or not |
| A link on one column | in the draft if every value finds its row; otherwise listed with the count |
| A link on several columns | counted; a semantic model takes one column on each side, so it is listed, and the silver step can write one combined key |
| Sum, average, count, distinct count, minimum or maximum of one column | a measure in DAX, if the column's type allows it |
| A count of a TRUE/FALSE column | a measure with [COUNTA](https://learn.microsoft.com/en-us/dax/counta-function-dax), since [COUNT](https://learn.microsoft.com/en-us/dax/count-function-dax) does not take that type |
| A ratio, a running total, a median, a metric with a filter | listed with its expression, for a person to write |
| A measure over a joined table in a metric view | listed: in a model it would read other rows |
| A metric on a column that looks like personal data | listed with its DAX, for a person to decide |
| Descriptions, synonyms, tags | not used; the answer says how many there were |
| Rows, permissions, pipelines, code, reports | not in the file, so each is a job of its own |

An example: a made-up shop, with this in its Ossie file.

```yaml
{{CONCEPT_MIGLAYER_FILE}}
```

The answer: *{{CONCEPT_MIGLAYER_SAYS}}*

{{CONCEPT_MIGLAYER_RESULT}}

The first measure, as it stands in the draft:

```
{{CONCEPT_MIGLAYER_TMDL}}
```

An operator turns this on with `KRUSGRAPH_MIGRATION_SEMANTIC` (off by default). The file goes in with the export of the
source's tables and columns; how to get each file, and what each part of it becomes, is in [the guide in the
repository]({{GITHUB}}/blob/main/docs/MIGRATE-DATABRICKS-SNOWFLAKE.md). More about the format: [Ossie and
Krusgraph](/docs/build-from-a-plan/ossie-and-krusgraph).

With `KRUSGRAPH_MIGRATION_METRICS` too (off by default), ratios, filters and products also become measures,
`create_semantic_model` takes the file in `metrics`, dry run first, and `migration_compare` gives the queries that compare
each measure with its source.

#### From Qlik to Power BI (early)

Three tools read text you give them: a Qlik load script, Qlik expressions, and KPI values exported from a Qlik app.
They work by fixed rules, with no AI model, and connect to nothing on the Qlik side.

- `qlik_plan` reads a load script as tables, keys and associations: each synthetic key, circular references and a
  proposed star schema. It gives the keys and links as a plan for the tools above. With a workspace and a source
  named, the keys and links are counted in the landed tables.
- `qlik_measures_draft` writes Qlik expressions as DAX where a rule carries them over. Each one is labelled
  translated, suggested (with when the number may differ from Qlik) or not translated (with the reason).
- `qlik_reconcile_draft` writes one T-SQL statement per KPI that puts the value exported from the Qlik app next to
  the same KPI computed on the migrated tables. It runs nothing, and a difference is listed as open.

All three create nothing. What each one reads and returns, with its status, is in the [tool
reference](/docs/reference/tools); the design is in [the Qlik guide in the
repository]({{GITHUB}}/blob/main/docs/QLIK-MIGRATION-PRODUCT.md).

*Qlik is a trademark of QlikTech International AB; Krusgraph is not affiliated with it. Snowflake, Databricks and dbt are
trademarks of their owners; Krusgraph is not affiliated with them. Apache, Apache Ossie and Ossie are either registered
trademarks or trademarks of the Apache Software Foundation in the United States and/or other countries. Krusgraph is
independent of the Apache Software Foundation, which does not endorse it.*

### Krusgraph for migration

How a migration project, such as a move to a new ERP system, can use {{PRODUCT}} to check that the migrated data
connects: two short films with transcripts, then the steps in words.

The films use drawn slides and made-up figures; no customer data is shown.

<!-- figure:migration-film-explained -->
Film: [Krusgraph, explained simply](/static/media/krusgraph-migration-explained.mp4), 90 seconds ·
[Captions](/static/media/krusgraph-migration-explained.en.vtt). Made with AI: drawn slides and an AI-generated voice.
<!-- /figure -->

<!-- figure:migration-film-erp-project -->
Film: [How an ERP project can use Krusgraph](/static/media/krusgraph-migration-erp-project.mp4), 107 seconds ·
[Captions](/static/media/krusgraph-migration-erp-project.en.vtt). Made with AI: drawn slides and an AI-generated voice.
The figures in the film are made up.
<!-- /figure -->

#### How a migration project can use it

After a migration, the data sits in many tables: customers, orders, order lines, items, suppliers and invoices. Every
order line should point to an order that exists, and every order to a customer that exists. Once the tables are in
OneLake, {{PRODUCT}} can help a project see whether they do.

- **Read the tables in OneLake.** {{PRODUCT}} reads the tables where they have landed. It moves no rows and does not
  connect to the old or the new system.
- **Propose keys and links by fixed rules.** `plan_backend` proposes each key and each link with the rule that produced
  it ([How relationships are inferred](/docs/concepts/how-relationships-are-inferred)). A column that could mean more
  than one thing is reported, not guessed.
- **Count each proposal against the rows.** `validate_plan` counts each key and link on the landed rows, for example
  how many order lines point to an order that exists.
- **Show what does not match.** References with no matching row, keys that are not unique, and links that would count
  a total twice are listed, so a tester has something concrete to look into
  ([Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled)).
- **A person decides.** Anything unclear is shown to a person, who accepts or rejects each key and link
  ([Review, check, then create](/docs/explore-and-check/review-check-then-create)).
- **Re-run the checks after each load and compare.** After a new load or test round, run the checks again and compare
  the counts with the previous run. `review_plan` writes the plan, the decisions and the checks as a file, so the
  project can keep one per round ([Keep your review](/docs/explore-and-check/keep-your-review)).
- **Show the join path with SQL.** `join_path` shows, step by step, how two tables connect, for example an invoice to
  its customer, with the SQL query.
- **A Fabric data agent testers can ask.** From the checked plan, `create_data_agent` can build a Fabric data agent
  that testers ask in plain language, such as "Which orders have no customer?" Creating a data agent is experimental
  in {{PRODUCT}} ([One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)).
- **A dry run before any build.** Each creating tool first answers with a dry run of what it would create, and nothing
  is built until a person says yes.
- **Your own sign-in and permissions.** Everything runs with the person's own Microsoft sign-in, so a tester sees only
  what they are allowed to see ([What it accesses](/docs/hosting-and-permissions/what-it-accesses)).

#### What it does not do

- It does not move or convert data, code, reports or load flows. Fabric's own tools, set up by a person, land the
  tables ([In a move to Microsoft Fabric](/docs/concepts/in-a-move-to-microsoft-fabric)).
- It does not decide for the project: the counts show where to look, and a person decides what is right.

#### Get started

[Get started](/docs/get-started) shows the ways in, and [Connect](/docs/get-started/connect) adds {{PRODUCT}} to
your AI assistant. Without Fabric data of your own, [/start](/start) shows the steps on a synthetic sample shop.

*{{PRODUCT}} is open source (MIT), independent and not affiliated with Microsoft. Microsoft, Microsoft Fabric, OneLake
and Power BI are trademarks of the Microsoft group of companies.*

### From SAP ECC to SAP S/4HANA: what happens to your reports

A company that moves from SAP ERP (often called SAP ECC) to SAP S/4HANA usually has both systems copied to Microsoft
Fabric for a while: the old system's tables in one schema, the new system's in another. The reports were built on the
old tables. This page is about that stretch of time.

{{PRODUCT}} does not move the SAP system. The SAP project does that, with SAP's own tools. {{PRODUCT}} reads the tables
that have landed in Fabric, the old and the new, and helps people see three things: which table and column became
which, what the reports and the links between tables must become, and whether the old and the new side hold the same
counts and totals. It never says that a move is right or finished. That is for people to say.

<!-- figure:sap-move-map -->
Five rows of the mapping: `KONV` is renamed `PRCD_ELEMENTS`; `MKPF` and `MSEG` are merged into `MATDOC`; `VBUK` is
split into columns of `VBAK`, `LIKP` and `VBRK`; `BSEG` has changed meaning beside `ACDOCA`; index tables such as
`BSIS` are views in the new system.
<!-- /figure -->

#### The ways a company moves, and what they mean for the reports

SAP describes three ways from SAP ERP to SAP S/4HANA
([Transition Paths](https://help.sap.com/docs/SAP_S4HANA_CLOUD_PE/b89b8b9026e1456bb2a1df7c0d59c937/adcc648d808345fba3e5801815025e48.html),
SAP Help Portal, read on 2 January 2027):

- **A new implementation.** A new system is set up and chosen data is loaded into it. History often stays behind, so a
  year can be in the old schema only, on purpose.
- **A system conversion.** The existing system is converted, with its data. The tables change under the reports at one
  point in time.
- **A selective data transition.** Chosen parts, such as some company codes or some years, are carried over.

In all three, a report built on a table the move changes has to be looked at again, and the people who own the
numbers want to see old and new side by side before they let go of the old.

#### What changed: old table to new table

With `KRUSGRAPH_SAP_MOVE` on (off by default), `sap_pack_draft` called with both schemas, as `schema="ecc+s4"` with the
old one first, adds a part named `sap_move`: each row of the mapping below that applies to your two schemas, with the
tables it found on each side, and what the row means for your plan and your reports.

Every row is what a section of SAP's own list states: {{CONCEPT_SAPMOVE_SOURCE}}. The list is long and this mapping
holds {{PRODUCT}}'s reading of eleven of its sections; what no section read states is not in it. Each row has one of
seven kinds:

{{CONCEPT_SAPMOVE_KINDS}}

{{CONCEPT_SAPMOVE_MAPPING}}

The same answer lists:

- **Links to rework:** links of the old plan that end in a table the move changed, with what the table became.
- **Filters to look at:** a filter on the document category, which is one character in the old system and four in the
  new one.
- **Tables of the same name:** columns that are on one side only, types that differ, and keys that differ.
- **Custom tables and fields:** a table whose name starts with Z or Y, and a column that starts with ZZ or YY, is the
  company's own. No public page says what it became, so each is listed as needing a person. SAP writes that a customer
  field appended to `VBUK`, `VBUP` or `KONV` must be added to the new structure by the customer; the answer says
  whether a field of the same name is found on the new side.

`lineage` on the old schema adds the items, such as semantic models and reports, that read a table the move changes,
each with what the table became.

#### Do old and new agree?

`validate_plan` with the same two schemas adds a comparison. It runs one counting statement per table and side, and
reads no row values beyond the group names: company code, fiscal year, currency, unit.

| What is compared | Old side | New side |
| --- | --- | --- |
| Documents | rows of `BKPF` per company code and year | the same |
| Ledger lines | `BSEG`: the amount has no sign, so a credit line is taken as minus | `ACDOCA`: the amount carries its sign; each ledger is compared on its own |
| Material documents | `MSEG`, per year and unit of measure | `MATDOC`, document lines only |
| Pricing conditions | rows and documents of `KONV` | rows and documents of `PRCD_ELEMENTS` |
| Tables of the same name | rows, and an amount per currency where the table has one | the same |

Amounts of two currencies are never added, and neither are quantities of two units. Each group gets one of five states:
equal, differs by rounding size (the same number of rows and at most a cent per row apart), differs, only in old, only
in new.

The answer also says what may differ for a good reason:

- rows that were archived or left in the old system on purpose;
- rounding, when amounts were converted or stored with another length;
- the cut-over day: what was posted in the old system after its last copy, or in the new one after it went live;
- a second ledger: the new system holds a row per ledger, so one ledger is compared, never the sum of all;
- the copy to Fabric itself: a table that landed later or was filtered on the way.

And it lists what a person must decide: which ledger the old one is compared with, whether a year that is only in the
old schema was meant to stay there, and what to do about each group that differs.

Equal counts and totals do not show that a move is right or finished. A value can change and another change back, and
what was left behind on purpose is a decision, not a number.

#### An example: an invented company before and after

The rows are made up: two company codes, one in Swedish kronor and one in euro, with planted differences. Run it
yourself with `python -m fabric_backend.sap_move_demo`. What the mapping says on the two schemas:

{{CONCEPT_SAPMOVE_FOUND}}

The ledger lines, one ledger of the new system against the old:

{{CONCEPT_SAPMOVE_COMPARE}}

{{CONCEPT_SAPMOVE_SUMMARY}}

Company code 1000 in 2024 was left in the old system. The two documents of 2027 were posted after the new system went
live. In company code 2000, one document of 2026 did not arrive, and two of 2025 are a cent apart per line. The
comparison shows each of these; it does not know which of them was meant.

Four things in the same example that make a plain sum mislead:

{{CONCEPT_SAPMOVE_TRAPS}}

#### The tables from SAP BW

SAP BW is a data warehouse, not the system where the business is run, so it is not converted the way SAP ERP is. SAP
describes SAP BW/4HANA as a new product with its own conversion paths
([Conversion from SAP BW to SAP BW/4HANA](https://help.sap.com/docs/SUPPORT_CONTENT/bwdabc/3361382369.html)), and
SAP Datasphere has a part, SAP BW bridge, that offers SAP BW functions inside it for companies that come from SAP BW
([SAP Datasphere, SAP BW bridge](https://help.sap.com/docs/SAP_BW_BRIDGE/107a6e8a38b74ede94c833ca3b7b6f51/f2a4eb578452482fbbcb9078a8e51551.html)).
A company can also copy the tables of its SAP BW to Microsoft Fabric and build its reports there. Microsoft describes
the ways to copy them in
[SAP data integration](https://learn.microsoft.com/en-us/azure/sap/workloads/extract-sap-data) and
[Mirroring for SAP](https://learn.microsoft.com/en-us/fabric/mirroring/sap) (both read on 2 January 2027).

Whichever way is chosen, {{PRODUCT}} only meets the tables once they are in Fabric. With the same switch on,
`sap_pack_draft` recognises them by the names SAP BW gives its tables, and adds a part named `sap_bw`:

{{CONCEPT_SAPMOVE_BW_NAMES}}

`/BI0/` holds SAP's own objects and `/BIC/` the company's. A landed name often loses its slashes, so `/BIC/AORDERS2`
and `BIC_AORDERS2` are read alike. For each object the answer says which tables belong together and names the traps
that the tables present make possible:

{{CONCEPT_SAPMOVE_BW_TRAPS}}

`validate_plan` counts, for a change log that has a record mode column, how many rows are after images, before images,
reverse images and deletions. The names say which tables belong together, but not which columns carry the pointers, so
no link is put in the plan from a name alone: the general rules propose the keys and links, and the counts decide.

#### What it does not do

- It does not move, convert or load anything, and it connects to neither SAP system. It reads what is in Fabric, with
  your own sign-in.
- It does not rewrite reports or measures. It says which ones read a changed table, and what the table became.
- It does not know what a custom table or field became. It lists them for a person.
- It does not say that a move is right or finished.

What to turn on and what each answer holds is in [the tool reference](/docs/reference/tools) under `sap_pack_draft`,
`validate_plan` and `lineage`; the other SAP pages start at [SAP on Fabric](/docs/concepts/sap-on-fabric).

*SAP, SAP ERP, SAP S/4HANA, SAP BW, SAP BW/4HANA and SAP Datasphere are trademarks or registered trademarks of SAP SE or
its affiliates. {{PRODUCT}} is independent and not affiliated with SAP or with Microsoft. Microsoft, Microsoft Fabric
and OneLake are trademarks of the Microsoft group of companies.*

### SAP on Fabric

<!-- figure:sap-film -->
Film: [the SAP joining problem](/sap#sap-film), from SAP tables to a report, on a synthetic SAP-shaped example (AI-generated voice). More on [the SAP page](/sap).
<!-- /figure -->

SAP tables do not follow general naming rules: `VBAP.VBELN` is the order an item belongs to, `LIPS.VBELN` a delivery,
`VBRP.VBELN` an invoice, and every key starts with the client `MANDT`. For these tables Krusgraph uses its SAP pack:
declarative files with the keys and the order-to-cash relationships of `KNA1`, `KNVV`, `MARA`, `MAKT`, `TVKO`, `VBAK`,
`VBAP`, `VBEP`, `VBPA`, `LIKP`, `LIPS`, `VBRK`, `VBRP`, `VBFA`, and the procure-to-pay relationships of `LFA1`, `EBAN`,
`EKKO`, `EKPO`, `EKET`, `EKBE`, `RBKP`, `RSEG`, and the finance relationships of `BKPF`, `BSEG`, `ACDOCA`, `SKA1`, `SKB1`,
`BSID`, `BSIK`, `CSKS`, the pricing conditions `KONV`/`PRCD_ELEMENTS`, and the business partner `BUT000` with its links to
customers and suppliers, each citing a public SAP page, written for raw ECC and S/4HANA table names (`VBAK`, `vbak`,
`sap_vbak`). Other naming is not recognised yet. Every relationship it adds carries the rule `SAP pack`; `sap_pack_draft`
shows what it recognises and what is missing ([every table, key and link of the pack](#what-the-sap-pack-recognises) is
listed below), and `validate_plan` checks it against the rows, because a pack is a sourced suggestion, not proof.

A synthetic example (no data from any SAP system):

```
plan_backend(workspace="demo", source="sap_lh", schema="sap")
  sap_vbap.mandt+vbeln          -> sap_vbak.mandt+vbeln          SAP pack   (item to its order)
  sap_vbep.mandt+vbeln+posnr    -> sap_vbap.mandt+vbeln+posnr    SAP pack   (schedule line to its item)
  sap_lips.mandt+vgbel+vgpos    -> sap_vbap.mandt+vbeln+posnr    SAP pack   (delivery item to the order item)
  sap_vbrk.mandt+kunrg          -> sap_kna1.mandt+kunnr          SAP pack   (payer, not the sold-to party)
  sap_vbfa                      listed, not applied: many-to-many document flow
validate_plan(...) -> amount_levels: sap_vbak.netwr is repeated on every sap_vbap row in a join of the two
```

On the synthetic SAP schema of the tests, the name rules alone find none of the 117 relationships. Given every key, they
find most of them but also 26 joins that read a document number as another kind of document (a delivery number as an
order, an invoice number as an accounting document); the pack applies none of those. The schema is generated from the
pack, so this shows what the pack adds over the name rules, not that the pack is right about SAP
([measurement](https://github.com/Krusmaster/fabric-backend/blob/main/docs/INFERENCE.md)). Contents, sources and how to
contribute: [the SAP pack in the repository](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP.md).

**Does Krusgraph work on customised SAP tables (Z tables)?** Partly. A Z table gets no key from the pack; you add it in
the review. Next to standard tables its standard fields are linked by the general name rule R3, and the rows decide which
of those links hold. A Z table that carries `MANDT` and `VBELN` is linked by the general name rule R3 to every table keyed
by those fields, and `validate_plan` counts the rows: on our synthetic sample the link to the sales order header held, and
the links to the delivery and billing headers matched no row, so you reject them in the review. A Z table gets no key from
its name: you give it in the review, for example `MANDT` + `VBELN`. A link through a custom-named column (`ZZ_KUNDE_NR`
holding customer numbers) is shown only if the row check finds it, and on SAP tables it does not, because every SAP key
starts with `MANDT` and the row checks look at single-column keys: you add it in the review. The SAP pack covers standard
tables only. Tested on synthetic, SAP-shaped data ([the sample and what was
measured](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAMPLE-SAP.md)).

Where the business rules of an SAP system live, layer by layer, and which of them Krusgraph checks today:
[SAP business rules: where they live and what Krusgraph checks](/docs/concepts/sap-business-rules).

#### What the SAP pack recognises

{{SAP_PACK_TABLE}}

The pack followed step by step on a synthetic sample, with the counts the code gives:
[A worked example on SAP tables](/docs/concepts/sap-worked-example).

SAP data brought into Fabric by Microsoft's Business Process Solutions: what each product does, and where they could
fit together, is on [Business Process Solutions and Krusgraph](/docs/concepts/business-process-solutions-and-krusgraph).

### SAP business rules: where they live and what Krusgraph checks

The business rules of an SAP system are not in one place. Some are declared in the system's own dictionary, some are
settings, some are program code, and some are in nobody's system at all. {{PRODUCT}} sees one part of this: the tables
that have landed in Fabric, and what their rows show. This page says which part that is, what is designed but not
built, and what {{PRODUCT}} does not do.

What is built is tested on synthetic, SAP-shaped tables ([the sample and what was
measured]({{GITHUB}}/blob/main/docs/SAMPLE-SAP.md)). [A worked example on SAP tables](/docs/concepts/sap-worked-example)
follows one such sample from its tables to a checked plan.

#### Seven places a rule can live

| Layer | Where it lives in SAP | {{PRODUCT}} today | Status |
| --- | --- | --- | --- |
| 1. Data Dictionary | The system's own description of every table: fields and keys (`DD03L`), foreign keys with their check tables (`DD08L`), field texts in several languages (`DD04T`), domains with fixed values. Customer tables (Z tables) are described there too | When `DD03L` (and optionally `DD08L`, `DD05S`, `DD02L`) has landed next to the business tables, reads the declared keys and foreign keys as candidates, counted against the rows. With `DD04T`, `DD07L` and `DD07T`, field texts become descriptions marked as declared, and a domain's fixed values are counted against the rows | Keys, foreign keys, field texts and fixed values built, tested on synthetic data |
| 2. Customizing | Settings held in tables: sales document types (`TVAK`), item categories (`TVAP`), company codes (`T001`), sales organisations (`TVKO`), copy control, pricing, account determination | The SAP pack knows the keys and links of some organisation and code tables (`T001`, `TVKO` among them). When `TVAK`, `TVAP` and their text tables have landed, order types and item categories get their texts, codes with no entry are counted, one setting is counted as a rule against the process flow, and an invoice's company code is compared with its sales organisation's | Four tables built (`TVAK`, `TVAP`, `TVKO` and the text tables), tested on synthetic data. Copy control, pricing and account determination are not read |
| 3. Status and release | Object status (`JEST`, `TJ30`) and the release strategies of purchasing, a part of who may approve what | Nothing | Not designed |
| 4. Transaction data across the process | Order (`VBAK`, `VBAP`) to delivery (`LIKP`, `LIPS`) to invoice (`VBRK`, `VBRP`) to accounting (`BKPF`, `ACDOCA`), tied by the document flow `VBFA` | The SAP pack's keys with `MANDT` and its links, counted against the rows when you run the check, and the flow from step to step: order item, delivery, invoice, accounting document | Built, tested on synthetic data, the flow from step to step included. Its link to an amount is not drawn: no amount is summed through the flow |
| 5. ABAP code | User exits, BAdIs and customer programs (Z programs) | Nothing | {{PRODUCT}} does not read code |
| 6. SAP BW | KPI definitions, calculated key figures, hierarchies, analysis authorisations | Nothing | {{PRODUCT}} does not parse BW |
| 7. What people know | Nowhere in the system | Shows only as rows that do not follow a written rule; the check counts them | A person explains them |

The value is in the gaps between three things: what the system **declares**, what the rows **show**, and what the
reports **say**. {{PRODUCT}} counts the middle one.

#### What works today

- **Keys and links from the SAP pack, counted.** For standard tables of order to cash, procure to pay, finance and pricing,
  the pack gives each key with the client `MANDT` and each link with the public source it
  rests on. `validate_plan` counts them against the rows: key values that repeat, references with no matching row
  ([SAP on Fabric](/docs/concepts/sap-on-fabric)).
- **The total that doubles.** A header amount such as `VBAK.NETWR` summed over item rows is reported before a report is
  built on it.
- **The document flow as filtered links.** `VBFA` ties any document to any other, so the pack carries its links with a
  filter on the document category and does not apply them as plain relationships. The category values are as documented
  for SAP ECC; compare them with yours on SAP S/4HANA.
- **The Data Dictionary as declared candidates.** When the dictionary tables have been mirrored into the same
  schema as the business tables, `plan_backend` reads them over the same connection, with your own permissions: the
  key fields of each table (`DD03L`, active version only) and its foreign keys with their check tables and field pairs
  (`DD08L`, `DD05S`). They come into the plan with the rule `SAP DDIC`, marked as declared by the SAP Data Dictionary,
  not counted, and `validate_plan` counts them like any other key and link. This is what helps customer tables (Z
  tables): the pack does not know them, and the dictionary does. Where the dictionary and the SAP pack say the same,
  the pack's entry stays and both are shown; where they differ, the dictionary's goes into the plan and both are
  shown. Keys and links you give still win. `sap_pack_draft` lists what was read under `ddic`:
  - the declared cardinality next to the counted one, for example a foreign key declared as one or more orders per
    customer where the count finds customers with no order;
  - check tables the dictionary names that have not landed, with the number of rows that have a value in the field
    (for the missing data in `requirements_draft`);
  - fields the dictionary names that have not landed, rows it skips (inactive versions, include rows) and foreign keys
    it could not apply, each with the reason.

  Without `DD03L` the plan is the one you got before. Tested on the synthetic demo's dictionary rows ([the
  sample]({{GITHUB}}/tree/main/examples/sap_demo36/rules)).
- **The process flow, counted from step to step.** When `VBAP` and the document flow `VBFA` have landed,
  `validate_plan` adds `sap_flow`:
  - a staircase per client: order items with a delivery item, delivery items with an invoice item, and invoices with an
    accounting document (`VBRK` to `BKPF`, by the SAP pack's link). Without `BKPF`, that step is not counted and the
    answer says so;
  - the rows with no next step, by age band from their creation date. The bands are for reading; what counts as late
    is yours to define;
  - pairs that the document flow and the reference fields (`LIPS.VGBEL`, `VBRP.VGBEL`) record differently;
  - delivered quantity against ordered, only where the units are the same;
  - document categories that no list of the SAP pack knows, listed and not interpreted;
  - credits and cancellations, counted on their own and kept out of the staircase.

  `VBFA` is many to many, so every step counts whether a next document exists; no amount is summed through the flow.
  `gold_views_draft` adds a view with one row per order item and these flags, a model drafted on the gold views gets
  counting measures on it (open order items; delivered, not invoiced; invoiced, not posted), and `requirements_draft`
  answers open order items and delivered, not invoiced. The document categories are the SAP pack's, as documented for SAP
  ECC; you confirm which ones are a delivery and an invoice at your company. Tested on the synthetic demo.
- **Business words and a few customizing tables, declared, then counted.** When the text and customizing tables have
  landed next to the business tables, the plan reads them over the same connection and `validate_plan` shows what was
  read under `sap_terms`:
  - a field's data element text (`DD04T`, in English unless you choose another language) becomes the column's
    description in `semantic_model_draft`, `ontology_draft` and `data_dictionary`, marked as declared and not counted.
    What is counted is the coverage: how many landed fields have a text in each language. A name that does not stand
    in a landed text table is never written;
  - a field whose domain has fixed values (`DD07L`, with their texts in `DD07T`) is counted against the rows: the
    values outside them, with their rows. Without `DD07L`, the fixed values are those `DD07T` gives a text. Only single
    values are read, not intervals;
  - order types (`VBAK.AUART` against `TVAK` and `TVAKT`) and item categories (`VBAP.PSTYV` against `TVAP` and
    `TVAPT`) get their texts. Rows whose code has no entry are counted, a code without a text is shown as its code,
    codes no row uses are listed as information (an extract can be a sample), and codes starting with Z or Y are
    marked as your own;
  - one setting counted as a rule against the process flow: items of a category that is not relevant for billing
    (`TVAP.FKREL` blank) have no invoice. The answer gives the number of items that follow it and the number that do
    not;
  - an invoice's company code against the one its sales organisation has in `TVKO`.

  Each count also goes into the data contract (`data_contract`) as a quality rule with its counted value. Tested on the
  synthetic demo's text and customizing rows.
- **The findings as decisions in the review file.** `review_plan` lists what the steps above found as `findings`:
  one sentence in plain words each, with its number and two choices. Accepted: this is a rule here, and the rows that
  do not follow it are to be looked at. Rejected: not a rule here, and the rows are as they should be. Every finding
  starts as proposed, nothing is accepted on its own, and your choice is kept in the file and carried to the next one
  like the decisions on keys and links. A finding you rejected is written into the data contract as "not a rule here",
  with your reason, instead of as a rule. Only findings with a number to decide on are listed: a rule that held for
  every row is not.
- **The findings on the Decide screen of Krusgraph for Fabric.** In the workload, Decide shows the same findings in
  their own section, **SAP rules to decide**, after the links: one card each with its sentence, its number, the rule
  and where it was counted, and two choices, **A rule here** and **Not a rule here**, with **Undo**. **Check against
  the rows** also counts the process flow, so its findings are there too. Your choice is kept in the item's review and
  carried to the next one, like your decisions on keys and links. It changes nothing that is built, and **Accept all
  that passed** never touches a finding. A source without these SAP tables sees Decide as before.
- **Rules from code and BW as a file, counted.** Someone who can read the SAP system, such as your own SAP team, writes
  down terms, KPI definitions and rules in a JSON file. {{PRODUCT}} marks every entry as declared by a rules file and:
  - counts each rule against the rows, in one of three closed forms (always, never, follows), and reports back what
    held, what did not, with the number of rows, and what could not be counted, with the reason;
  - turns a KPI into a measure in `semantic_model_draft` once its check has passed: its table and column have landed, and
    it does not sum an amount over rows of a lower level (an order's net value over its items, say);
  - shows a term as the column's description, marked as declared.

  Each counted rule goes into the data contract and into the review file's findings. Today the file is read through
  the open-source library (`fabric_backend/declared_rules.py`, or the rules file argument of its plan function), not
  through the hosted tools.
- **Requests matched to the plan.** `requirements_draft` matches requests for SAP order to cash to the checked plan and
  names the table or field that is missing ([Intent-driven design](/docs/concepts/intent-driven-design)).
- **Declared metadata, counted, then accepted by a person.** This is how {{PRODUCT}} already treats two other kinds of
  metadata that come with the data: a CSN file from SAP Datasphere
  ([the guide in the repository]({{GITHUB}}/blob/main/docs/SAP-CSN.md)) and a Dataverse `$metadata` file
  ([the guide in the repository]({{GITHUB}}/blob/main/docs/DYNAMICS365.md)). Each key and link is marked as declared,
  not counted, until the check has counted it against the rows, and you accept or reject it. A declaration says what
  is meant; the count says what is in the tables that landed.

#### Designed, not built

The Data Dictionary, a few customizing tables, the process flow, the review of their findings, those findings on the
Decide screen of Krusgraph for Fabric and a rules file are built (above). What is left follows the same pattern:
declared, counted, accepted by a person. None of it is built, and no date is set.

1. **A rules file through the hosted tools.** Today only the open-source library reads it.

What the built steps need from you: the dictionary and customizing tables mirrored into Fabric next to the business
tables. Most extracts hold business tables only. Whether your mirroring or extraction tool can land those tables, and
whether your agreement with SAP allows it, is between you, the tool and SAP; {{PRODUCT}} reads what is in Fabric and
gives no licensing advice.

#### What Krusgraph does not do

- **It does not read ABAP code.** Rules in user exits, BAdIs and customer programs are visible to {{PRODUCT}} only as
  their effect on the rows.
- **It does not parse SAP BW.** Queries, calculated key figures, hierarchies and analysis authorisations are not read.
- **It does not connect to an SAP system.** It reads tables once they are in Fabric.
- **It does not infer business rules with an AI model.** Keys and links come from fixed rules and packs; a rule that is
  counted is one that somebody declared.
- **It does not say who may approve what.** Release strategies and authorisations are not read, and nothing
  {{PRODUCT}} drafts is a statement about access in SAP.

**Rules from code and BW come in as a file: built, with a provisional format.** Someone who can read the SAP system
writes the rules down, and {{PRODUCT}} counts them (above). The file format is not decided. Version 0 is a first
shape, made before a real example was seen, and it will change once one has been
([the reader and its format]({{GITHUB}}/blob/main/fabric_backend/declared_rules.py)).

#### Status

- The SAP pack, the check and `requirements_draft` for order to cash: built; tested on synthetic, SAP-shaped data.
- Reading a CSN file and a Dataverse `$metadata` file as declared candidates: built; tested on synthetic samples.
- The Data Dictionary's keys and foreign keys as declared candidates: built; tested on synthetic dictionary rows.
- The process flow counted from step to step, its gold view, measures and two requests: built; tested on the synthetic demo.
- Field texts, fixed values (from `DD07L`, or from `DD07T` when `DD07L` has not landed), order types, item categories, the
  billing relevance rule and the company code check: built; tested on the synthetic demo.
- The findings as decisions in the review file, and rules from a file (provisional format version 0, read through the
  open-source library): built; tested on the synthetic demo.
- The findings on the workload's Decide screen: built; tested on the synthetic demo.
- A rules file through the hosted tools: designed, not built.
- Reading ABAP code and parsing SAP BW: not planned.
- The SAP names read come from two places: SAP's public help pages (11 December 2026), and the standard data dictionary of
  SAP ECC and SAP S/4HANA (13 December 2026). If your mirrored tables name a field differently, the answer says which
  column was not found and the rule reads nothing.
- The dictionary step: the table names `DD02L`, `DD03L`, `DD05S` and `DD08L`, and the fields `TABNAME`, `FIELDNAME`,
  `AS4LOCAL` and `POSITION` of `DD03L`, and `TABNAME`, `FIELDNAME`, `AS4LOCAL`, `PRIMPOS`, `FORTABLE` and `FORKEY` of
  `DD05S`, were found on SAP's help pages. **From SAP's standard data dictionary**: `DD03L.KEYFLAG`; the fields of `DD08L`
  read here (`TABNAME`, `FIELDNAME`, `AS4LOCAL`, `CHECKTABLE`, `CARDLEFT`, `CARD`); and `DD05S.CHECKTABLE` and
  `CHECKFIELD`. Nothing is built on `JEST` and `TJ30`.
- The process flow reads names found on SAP's help pages on 11 December 2026: the `VBFA` fields, `LIPS.VGBEL`, `VGPOS` and
  `VRKME`, `VBRP.VGBEL` and `VGPOS`, `LIKP.ERDAT`, `VBAP.ERDAT` and `VRKME`, and the billing document categories it treats
  as credits and cancellations. **From SAP's standard data dictionary**: `VBAP.KWMENG` (the order quantity in the sales
  unit), and `VBRK.BELNR` and `VBRK.GJAHR`, the number and fiscal year of the accounting document the invoice posted to.
  The invoice itself is `VBRK.VBELN`; the link to the accounting document is `MANDT`, `BUKRS`, `BELNR` and `GJAHR` on both
  `VBRK` and `BKPF`. `VBRP.AUBEL` and `AUPOS` are not compared: they are not among the fields of `VBRP` on those pages.
- The texts and customizing step reads names found on SAP's help pages on 11 December 2026: `DD04T.DDLANGUAGE` and
  `DDTEXT`; `DD07T.DOMNAME`, `DDLANGUAGE`, `DOMVALUE_L` and `DDTEXT`; `DD03L.DOMNAME`; `TVAK.AUART`, `TVAKT.AUART` and
  `BEZEI`, `TVAPT.PSTYV` and `VTEXT`, `TVAP.FKREL` (a blank means not relevant for billing), and `TVKO.BUKRS` and
  `VBRK.BUKRS`. **From SAP's standard data dictionary**: `DD03L.ROLLNAME` and `DD04T.ROLLNAME`, `DD07L.DOMNAME` and
  `DOMVALUE_L`, the language field `SPRAS` of `TVAKT` and `TVAPT`, `TVAP.PSTYV`, and `TVKO.VKORG` and `VBRK.VKORG` (on
  which the SAP pack already links an invoice to its sales organisation).

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by SAP or Microsoft. SAP, ABAP, SAP BW,
SAP S/4HANA and SAP Datasphere are trademarks or registered trademarks of SAP SE in Germany and other countries.
Microsoft, Microsoft Fabric and Dataverse are trademarks of the Microsoft group of companies.*

### A worked example on SAP tables: from seventeen tables to a checked plan

**Synthetic data.** The SAP counterpart of [A worked example](/docs/concepts/worked-example): one sample followed from
its tables to a checked plan, with the answers the code gives at each step and what is left for a person to decide.
The sample is {{PRODUCT}}'s own synthetic SAP-shaped tables: seventeen tables with the names and columns of SAP's
sales tables (`VBAK`, `VBAP`, `KNA1`, `MARA` and others) and rows that are all made up. No row comes from an SAP system
or from a company's data. What the SAP pack is and what it covers is on [SAP on Fabric](/docs/concepts/sap-on-fabric);
where an SAP system's business rules live is on
[SAP business rules: where they live and what Krusgraph checks](/docs/concepts/sap-business-rules).

#### How the numbers on this page were made

Every figure below is an answer of the code in the repository, run on the rows that `fabric_backend/sap_demo.py` holds
(the same rows every run). The plan from the names is `plan()` on the schema alone. The answers of `plan_backend`,
`sap_pack_draft` and `validate_plan` are those tools' own code with the sign-in and the source lookup replaced and the SQL
run on the sample's rows in an in-memory SQLite database. The two sums at the end are the SQL shown, run on the same rows.
A source of your own gives other numbers. The sample's rows were written from the pack, so the run shows how the tools
answer on SAP-shaped tables. It does not show that the pack is right about SAP. `tests/test_case2_sap_worked_example.py`
recomputes each figure, table row and quoted answer on this page, so a change of the pack, the rules or the sample fails
that test until the page is corrected.

#### The seventeen tables

The tables are named in lower case with a leading `sap_`, one way an extract can land them.

| Table | Columns | Rows |
| --- | --- | --- |
| `sap_t001` | `MANDT, BUKRS, KTOPL, WAERS, ADRNR` | 2 |
| `sap_tvko` | `MANDT, VKORG, BUKRS, WAERS` | 2 |
| `sap_kna1` | `MANDT, KUNNR, NAME1, STRAS, PSTLZ, ORT01, LAND1, TELF1, ADRNR` | 4 |
| `sap_mara` | `MANDT, MATNR, MTART, MEINS` | 4 |
| `sap_makt` | `MANDT, MATNR, SPRAS, MAKTX` | 6 |
| `sap_vbak` | `MANDT, VBELN, AUART, VBTYP, KUNNR, VKORG, NETWR, WAERK, ERDAT, AEDAT, KNUMV` | 3 |
| `sap_vbap` | `MANDT, VBELN, POSNR, MATNR, NETWR, WAERK, KWMENG, VRKME, ERDAT` | 6 |
| `sap_vbep` | `MANDT, VBELN, POSNR, ETENR, EDATU, WMENG, VRKME` | 5 |
| `sap_likp` | `MANDT, VBELN, LFART, KUNNR, KUNAG, VKORG, ERDAT` | 1 |
| `sap_lips` | `MANDT, VBELN, POSNR, MATNR, VGBEL, VGPOS, LFIMG, VRKME` | 2 |
| `sap_vbrk` | `MANDT, VBELN, FKART, KUNAG, KUNRG, VKORG, BUKRS, NETWR, MWSBK, WAERK, FKDAT, KNUMV` | 1 |
| `sap_vbrp` | `MANDT, VBELN, POSNR, MATNR, AUBEL, AUPOS, VGBEL, VGPOS, NETWR, FKIMG, VRKME` | 2 |
| `sap_vbfa` | `MANDT, VBELV, POSNV, VBELN, POSNN, VBTYP_N, VBTYP_V, RFMNG` | 4 |
| `sap_vbpa` | `MANDT, VBELN, POSNR, PARVW, KUNNR, PARNR, ADRNR` | 5 |
| `sap_knvk` | `MANDT, PARNR, KUNNR, LIFNR, NAMEV, NAME1, TELF1, PAFKT` | 1 |
| `sap_adrc` | `CLIENT, ADDRNUMBER, DATE_FROM, NATION, DATE_TO, NAME1, STREET, POST_CODE1, CITY1, COUNTRY` | 7 |
| `sap_adr6` | `CLIENT, ADDRNUMBER, PERSNUMBER, DATE_FROM, CONSNUMBER, SMTP_ADDR, FLGDEFAULT` | 2 |

That is 131 columns and 57 rows in all. No table declares a primary key or a foreign key. The sample holds two
clients: client `100` with two orders, and client `200` with one order that has the same number as an order of client
`100`.

#### What the name rules find on their own

The general name rules look for a column named `id` or after its table, and for a column named after the table it
points at. SAP's names follow neither pattern: no column of `sap_vbak` is called `vbak_id`, and `KUNNR` does not
contain the name `kna1`. With the SAP pack switched off, the plan from the names reads:

> 17 tables, 0 with keys, 0 relationships

Nothing is guessed from the column names here. On these tables every key and every relationship of the plan comes
from the pack, or from a person.

#### The plan with the SAP pack

The SAP pack is a list, kept in the repository, of SAP tables with their keys and the relationships between them. A
table is recognised by its name, here with the leading `sap_`. `plan_backend` on the sample's rows answers:

> 17 tables, 17 with keys, 24 relationships

> counted in this call: 17 key(s), 17 unique

> 17 table(s) recognised by the sap pack: keys and relationships from its public sources (rule "SAP pack"), to be checked with validate_plan — see plan.pack

| Table | Key | Rule |
| --- | --- | --- |
| `sap_t001` | `MANDT` + `BUKRS` | SAP pack |
| `sap_tvko` | `MANDT` + `VKORG` | SAP pack |
| `sap_kna1` | `MANDT` + `KUNNR` | SAP pack |
| `sap_mara` | `MANDT` + `MATNR` | SAP pack |
| `sap_makt` | `MANDT` + `MATNR` + `SPRAS` | SAP pack |
| `sap_vbak` | `MANDT` + `VBELN` | SAP pack |
| `sap_vbap` | `MANDT` + `VBELN` + `POSNR` | SAP pack |
| `sap_vbep` | `MANDT` + `VBELN` + `POSNR` + `ETENR` | SAP pack |
| `sap_likp` | `MANDT` + `VBELN` | SAP pack |
| `sap_lips` | `MANDT` + `VBELN` + `POSNR` | SAP pack |
| `sap_vbrk` | `MANDT` + `VBELN` | SAP pack |
| `sap_vbrp` | `MANDT` + `VBELN` + `POSNR` | SAP pack |
| `sap_vbfa` | `MANDT` + `VBELV` + `POSNV` + `VBELN` + `POSNN` + `VBTYP_N` | SAP pack |
| `sap_vbpa` | `MANDT` + `VBELN` + `POSNR` + `PARVW` | SAP pack |
| `sap_knvk` | `MANDT` + `PARNR` | SAP pack |
| `sap_adrc` | `CLIENT` + `ADDRNUMBER` + `DATE_FROM` + `NATION` | SAP pack |
| `sap_adr6` | `CLIENT` + `ADDRNUMBER` + `PERSNUMBER` + `DATE_FROM` + `CONSNUMBER` | SAP pack |

Three things in these keys are SAP's own and worth reading slowly.

- **`MANDT` is in every key.** `MANDT` is the client: one SAP database can hold several clients, each with its own
  orders and customers. The address tables call the same column `CLIENT`. A document number is unique within a
  client and not across clients, so the pack puts the client first in each key and in each relationship.
- **`VBELN` is a document number, and the table says which document.** In `sap_vbak` it is a sales order, in
  `sap_likp` a delivery and in `sap_vbrk` a billing document. The column name alone does not say which.
- **`POSNR` is the item number within a document.** An item is identified by client, document and item:
  `MANDT` + `VBELN` + `POSNR`. A schedule line adds `ETENR`.

The 24 relationships, each with the rule `SAP pack`:

| Columns | Point at | Rule |
| --- | --- | --- |
| `sap_vbap.MANDT+VBELN` | `sap_vbak.MANDT+VBELN` | SAP pack |
| `sap_vbep.MANDT+VBELN+POSNR` | `sap_vbap.MANDT+VBELN+POSNR` | SAP pack |
| `sap_vbak.MANDT+KUNNR` | `sap_kna1.MANDT+KUNNR` | SAP pack |
| `sap_vbak.MANDT+VKORG` | `sap_tvko.MANDT+VKORG` | SAP pack |
| `sap_vbap.MANDT+MATNR` | `sap_mara.MANDT+MATNR` | SAP pack |
| `sap_makt.MANDT+MATNR` | `sap_mara.MANDT+MATNR` | SAP pack |
| `sap_tvko.MANDT+BUKRS` | `sap_t001.MANDT+BUKRS` | SAP pack |
| `sap_lips.MANDT+VBELN` | `sap_likp.MANDT+VBELN` | SAP pack |
| `sap_lips.MANDT+VGBEL+VGPOS` | `sap_vbap.MANDT+VBELN+POSNR` | SAP pack |
| `sap_lips.MANDT+MATNR` | `sap_mara.MANDT+MATNR` | SAP pack |
| `sap_likp.MANDT+KUNNR` | `sap_kna1.MANDT+KUNNR` | SAP pack |
| `sap_likp.MANDT+KUNAG` | `sap_kna1.MANDT+KUNNR` | SAP pack |
| `sap_vbrp.MANDT+VBELN` | `sap_vbrk.MANDT+VBELN` | SAP pack |
| `sap_vbrp.MANDT+AUBEL+AUPOS` | `sap_vbap.MANDT+VBELN+POSNR` | SAP pack |
| `sap_vbrp.MANDT+VGBEL+VGPOS` | `sap_lips.MANDT+VBELN+POSNR` | SAP pack |
| `sap_vbrp.MANDT+MATNR` | `sap_mara.MANDT+MATNR` | SAP pack |
| `sap_vbrk.MANDT+KUNAG` | `sap_kna1.MANDT+KUNNR` | SAP pack |
| `sap_vbrk.MANDT+KUNRG` | `sap_kna1.MANDT+KUNNR` | SAP pack |
| `sap_vbrk.MANDT+VKORG` | `sap_tvko.MANDT+VKORG` | SAP pack |
| `sap_vbpa.MANDT+KUNNR` | `sap_kna1.MANDT+KUNNR` | SAP pack |
| `sap_vbrk.MANDT+BUKRS` | `sap_t001.MANDT+BUKRS` | SAP pack |
| `sap_likp.MANDT+VKORG` | `sap_tvko.MANDT+VKORG` | SAP pack |
| `sap_knvk.MANDT+KUNNR` | `sap_kna1.MANDT+KUNNR` | SAP pack |
| `sap_vbpa.MANDT+PARNR` | `sap_knvk.MANDT+PARNR` | SAP pack |

A delivery item does not point at its order item through `VBELN`, which on `sap_lips` is the delivery's own number.
It points through `VGBEL` and `VGPOS`, and a billing item through `AUBEL` and `AUPOS`. The plan carries the pack's
note on such a line:

> sap pack (order_to_cash): VGBEL/VGPOS name the reference document; for deliveries created from sales orders that is the order item. Deliveries without an order reference leave them empty.; source: SAP Help Portal

`sap_pack_draft` shows the same plan from the pack's side, and how far the pack's knowledge goes:

> 17 SAP table(s) recognised, 34 pack relationship(s) apply, 6 listed but not applied, 27 pack table(s) missing that would complete them

> documented in public sources, not verified against data; validate_plan with the same keys/confirmed verifies it

The 34 are the 24 above and 10 that hold only for some rows or on some date, which the pack states as a condition:
three from a table's address number to the address row valid on the day of the call, one from an e-mail address to
its address, and six from the document flow `sap_vbfa` to the item or header its row names. The 6 that are listed
and not applied are all from `sap_vbpa`, which holds the sold-to, ship-to and payer rows of orders, deliveries and
billing documents in one table. A row of it finds a sales order only when it is an order's row, so the draft marks
each of the 6 as conditional and leaves it out of the plan until a person confirms that the rows are of that kind.

**What a person decides here.** Whether each line fits the system the tables came from. The pack's lines come from
public documentation, not from your system, and each line names its source. A key or relationship you know replaces
the pack's: `keys` sets a table's key and `confirmed` sets a relationship.

#### What the pack does not recognise

**A table of your own.** SAP reserves names that start with `Z` for a company's own tables. The pack lists standard
tables and knows none of them. Take the same schema with one invented table added, `sap_zsd_order_ext` with the
columns `MANDT`, `VBELN` and `ZZ_PRIO`. The plan from the names then reads:

> 18 tables, 17 with keys, 27 relationships

> no key (query only; can reference others, cannot be referenced): sap_zsd_order_ext

The table gets no key (rule K3). The three new relationships are not from the pack. They come from the general rule
R3, which links a table to each table whose whole key appears among its columns:

| Columns | Point at | Rule |
| --- | --- | --- |
| `sap_zsd_order_ext.MANDT+VBELN` | `sap_vbak.MANDT+VBELN` | R3 |
| `sap_zsd_order_ext.MANDT+VBELN` | `sap_likp.MANDT+VBELN` | R3 |
| `sap_zsd_order_ext.MANDT+VBELN` | `sap_vbrk.MANDT+VBELN` | R3 |

So on SAP tables the rule column says where a line comes from: `SAP pack` is a line the pack lists with a public
source, and R3 is a line inferred from the column names. The name rule cannot tell an order number from a delivery
number, so it proposes all three and the rows decide which of them hold.

**A table that has not landed.** `sap_knvk.LIFNR` is a supplier number, and the supplier table `LFA1` is not in the
sample. The plan reports the column as unlinked and links it to nothing. `LFA1` is one of the 27 tables the draft
lists as missing.

**Your system's settings and code.** Which order types count as revenue, which document categories are a delivery at
your company, and what a program does when a document is posted are not in the pack and not in the rows.
[SAP business rules](/docs/concepts/sap-business-rules) lists what is checked and what is not.

**What a person decides here.** The key of each table of your own, and which of the R3 lines to keep after the check.

#### The check against the rows

`validate_plan` counts each key and each relationship against the rows. On the sample that is 51 counts, and the
answer's summary reads:

> Keys: 17 of 17 hold. Links: 32 of 34 hold, 1 fails, 1 has no rows to check (24 in the plan, 10 the SAP pack lists with a condition).

Every key has as many distinct values as its table has rows and no NULL. That includes `sap_vbak`, where order
`0000000001` exists in client `100` and in client `200`: the two rows differ in `MANDT`, so the key holds. The
relationship that fails, and the 10 with a condition:

| Relationship | Rows with a value | Rows with no matching key (orphans) |
| --- | --- | --- |
| `sap_vbap.MANDT+VBELN` → `sap_vbak` | 6 | 1 |
| `sap_kna1.MANDT+ADRNR` → `sap_adrc` | 3 | 0 |
| `sap_t001.MANDT+ADRNR` → `sap_adrc` | 1 | 0 |
| `sap_vbpa.MANDT+ADRNR` → `sap_adrc` | 1 | 0 |
| `sap_adr6.CLIENT+ADDRNUMBER+DATE_FROM` → `sap_adrc` | 2 | 0 |
| `sap_vbfa.MANDT+VBELV+POSNV` → `sap_vbap` | 4 | 0 |
| `sap_vbfa.MANDT+VBELN+POSNN` → `sap_lips` | 2 | 0 |
| `sap_vbfa.MANDT+VBELN+POSNN` → `sap_vbrp` | 2 | 0 |
| `sap_vbfa.MANDT+VBELN` → `sap_vbak` | 0 | 0 |
| `sap_vbfa.MANDT+VBELN` → `sap_likp` | 2 | 0 |
| `sap_vbfa.MANDT+VBELN` → `sap_vbrk` | 2 | 0 |

The first line is the one that fails, and the answer gives its verdict:

> 1 of 6 rows (16.7%) point at nothing

The sample has one item of order `0000000009`, and no such order exists. The other 23 relationships of the plan have
no orphan. `sap_vbfa.MANDT+VBELN` → `sap_vbak` has no row to check, because no flow row of the sample names a sales
document as its subsequent document: that line is neither confirmed nor refuted. The answer ends with what the counts
do and do not say:

> Counts over the whole tables at the moment of the call. They show the data agrees with the plan today; they do not prove the meaning, and new rows can change them.

**What a person decides here.** What an orphan means. An item without its order can be an extract that took the two
tables at different moments, a filter on one of them, or an error in the data. The count shows that the row is
there. It does not say why.

#### The client in every join

The pack's own text on the client:

> Every client-specific table starts its key with the client (MANDT). One database can hold several clients, so a join on VBELN alone can pair an order of one client with an item of another. The pack's keys and relationships always carry MANDT; when an extract has dropped the column, the pack drops it on both sides and says so.

The sample shows it. Joined on client and order number, the three orders meet 5 item rows:

```sql
SELECT COUNT(*) AS item_rows
FROM sap.sap_vbak AS h
JOIN sap.sap_vbap AS i ON i.MANDT = h.MANDT AND i.VBELN = h.VBELN
```

Joined on the order number alone, the same query returns 9 rows, because order `0000000001` of client `100` also
meets the item of client `200`, and the other way round:

```sql
SELECT COUNT(*) AS item_rows
FROM sap.sap_vbak AS h
JOIN sap.sap_vbap AS i ON i.VBELN = h.VBELN
```

#### The total that would double

`sap_vbak.NETWR` is the net value of a whole order, and `sap_vbap.NETWR` that of one item. `validate_plan` names the
header amount as one that a join would repeat: 1.67 `sap_vbap` rows for each `sap_vbak` row on average, between 1 and 3.
The pack's text:

> VBAK.NETWR is the net value of the whole document, VBAP.NETWR that of one item. Summing VBAK.NETWR over a join with VBAP counts each order once per item (Krusgraph's 'the total that doubles' check, amounts.py); summing VBAP.NETWR over a join with VBEP counts each item once per schedule line. Sum each amount on its own table.

Summed on the header table, one row per order, the net value of the three orders is 750.00:

```sql
SELECT SUM(NETWR) AS net_value
FROM sap.sap_vbak
```

Summed over the join with the items, the same column gives 1950.00, which is 2.6 times as much. Order `0000000001`
has three items, so its 600.00 is counted three times; the other two orders have one item each:

```sql
SELECT SUM(h.NETWR) AS net_value
FROM sap.sap_vbak AS h
JOIN sap.sap_vbap AS i ON i.MANDT = h.MANDT AND i.VBELN = h.VBELN
```

Without `MANDT` in the join the sum is 2700.00, the two errors on top of each other. `validate_plan` says what to do
instead:

> Aggregate NETWR on sap_vbak (one row per sap_vbak) and join the result, or sum a sap_vbap amount; never SUM(sap_vbak.NETWR) over sap_vbap rows.

The item amounts have a trap of their own. `sap_vbap.NETWR` summed on the item table is 790.00, not 750.00: the
difference is the 40.00 of the item whose order does not exist. The amounts of the sample are in one currency. On a
source of your own the column `WAERK` names each document's currency, and amounts in different currencies do not add
up.

**What a person decides here.** At which level each amount is summed, and whether rows that point at nothing belong
in a total.

#### What a person decides

| Step | The code answers | A person decides |
| --- | --- | --- |
| **The name rules on their own** | That the general rules find no key and no relationship in SAP's column names. | Nothing yet: the plan needs the pack, or the keys from a person. |
| **The plan with the SAP pack** | Each key with the client in it, and each relationship with the rule that produced it and its source. | Whether each line fits the system the tables came from; a key or relationship you know replaces the pack's. |
| **What the pack does not recognise** | A table of your own without a key, and its links by the general rule R3; a column whose table has not landed, as unlinked. | The key of each table of your own, and which inferred lines to keep. |
| **The check against the rows** | For each key the rows, distinct values and NULLs; for each relationship the rows with no matching key. | What an orphan means, and what to do about a line with no rows to check. |
| **The total that would double** | Which amount sits on a header table, and how many item rows repeat it. | At which level each amount is summed, and whether orphan rows belong in a total. |

#### Try it yourself

From the repository, the plan and the check's SQL on the same rows, with no Fabric and no SAP system:

```python
from fabric_backend import sap_demo
from fabric_backend.infer import plan

schema, execute = sap_demo.sqlite()
p = plan(schema)
print(p.summary())
for table, (columns, rule) in p.keys.items():
    print(table, columns, rule)
for r in p.relationships:
    print(r.source, r.source_cols, "->", r.target, r.target_cols, r.rule)
print(execute("SELECT SUM(NETWR) AS net_value FROM sap.sap_vbak"))
```

On tables of your own in Fabric, `sap_pack_draft` answers what the pack recognises and what is missing, and
`validate_plan` counts the plan against the rows. Neither changes anything.

Next: [A worked example](/docs/concepts/worked-example) follows the shop sample through the same steps and on to a
dry run, and [Review, check, then create](/docs/explore-and-check/review-check-then-create) is the same order of work
on a source of your own.

### Business Process Solutions and Krusgraph

**Using Business Process Solutions in Microsoft Fabric and want to go further?** Krusgraph works out how your tables
and systems connect, counts every key and link against your rows, and builds the Fabric items you approve.

<!-- figure:bps-offer -->
Limited-time offer

**Already using Business Process Solutions? Use Krusgraph for Fabric free for your first 90 days.**

[Email {{CONTACT}}](mailto:{{CONTACT}}) and say you use Business Process Solutions.

The 90 days start when the workload runs in your tenant ([the status below](#status) says where that stands). What
applies after the 90 days is agreed with you before they end.
<!-- /figure -->

Krusgraph comes in two forms: the Krusgraph MCP server, which you use from your AI assistant, and Krusgraph for Fabric, a
workload you use inside your Fabric workspace. Both work alongside what you already have.
[Get started with the MCP server](/docs/get-started/connect) · [Krusgraph for Fabric](/docs/krusgraph-for-fabric)

<!-- figure:bps-explained-film -->
Film: [Business Process Solutions explained](/static/media/krusgraph-business-process-solutions-explained.mp4), about three
minutes, described from Microsoft Learn with drawn screens. Made with AI.
<!-- /figure -->

Microsoft's Business Process Solutions and Krusgraph both work with SAP data in Fabric, and they do different jobs.
Below: what each does, how they could fit together, where they overlap, and what is tested.

#### What Business Process Solutions is

Business Process Solutions (BPS) is Microsoft's product, delivered as a Microsoft Fabric workload. It provides prebuilt
data models, extraction and transformation processes, and business templates (dashboards, reports and AI agents) for
finance, sales and procurement. It brings data from SAP S/4HANA, SAP ECC and Salesforce into Fabric, moves it through
bronze, silver and gold layers in OneLake, and ships data models with semantic models and Power BI reports, including
hierarchies and currency conversion.

Described from Microsoft Learn, read on 3 December 2026, which is the reference for the product:
[Introduction to Business Process Solutions](https://learn.microsoft.com/en-us/azure/sap/business-process-solutions/about-business-process-solutions),
[Data models in Business Process Solutions](https://learn.microsoft.com/en-us/azure/sap/business-process-solutions/data-models-business-process-solutions),
[Deploy the workload item](https://learn.microsoft.com/en-us/azure/sap/business-process-solutions/deploy-workload-item)
and the [Business Process Solutions FAQ](https://learn.microsoft.com/en-us/azure/sap/business-process-solutions/faq).

#### What Krusgraph does on SAP tables in Fabric

Krusgraph reads the tables in a lakehouse, warehouse or mirrored database and works out how they relate, using fixed
rules. For SAP tables it uses its SAP pack: a list of known SAP keys and links, each citing a public SAP source
([SAP on Fabric](/docs/concepts/sap-on-fabric)). Then:

- **It counts every key and link against the rows.** A key that is not unique, or a link with rows that match nothing,
  shows with its count ([Review, check, then create](/docs/explore-and-check/review-check-then-create)).
- **It flags what would go wrong in a report:** links that do not hold, and totals that would count twice when a header
  is joined to its lines ([Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled)).
- **It shows each decision.** Every proposed key and link carries the rule that produced it and its count, and you
  accept or reject it. A column whose meaning is unclear is reported, not guessed.
- **It builds the items you approve:** a semantic model, a Power BI report, a Fabric IQ ontology, views, and more,
  each after a dry run ([One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)).

#### The gap Krusgraph fills

Business Process Solutions covers its standard areas, finance, sales and procurement, with data models, semantic models
and reports ready to use. Then there is everything else: the custom table someone added to SAP years ago, the CRM, the
Excel list of agreed delivery dates that one person keeps up to date.

That is where the gap is. Before anything is built on those tables, someone has to work out how they connect to the SAP
data and check that the links actually hold in the rows. That is the step Krusgraph does.

What you get from using both:

- **The standard content where it exists.** For finance, sales and procurement, start with what Business Process
  Solutions ships.
- **A checked plan for everything you add.** Keys and links proposed by rule and counted on your rows, each decision
  shown and yours to accept or reject.
- **One plan, several Fabric items.** A semantic model, a report, an ontology, views and more, built from the plan you
  approved, each after a dry run.

#### The business flow

Who does what when a question spans the standard content and everything around it.

<!-- figure:bps-business-flow -->
Four lanes: the business, Business Process Solutions, Krusgraph on OneLake and Microsoft Fabric. Seven steps:

1. **Need.** Margin per customer, including what the standard content does not hold, such as the delivery dates that
   were agreed with each customer.
2. **Standard content.** Business Process Solutions lands SAP finance, sales and procurement in Fabric, with data
   models, semantic models and reports. For its standard areas, start with what it ships.
3. **What is outside it.** The business names the rest: a custom SAP table, the CRM, an Excel list someone keeps.
4. **Check against the data.** Krusgraph proposes the keys and links between the standard tables and the rest by rule
   and counts them on the rows, for example three CRM accounts that match no SAP customer.
5. **Decision.** The owner reads the dry run and says yes to each link, or no.
6. **Build.** A semantic model, a report and an ontology for what was added, next to the standard content.
7. **Answers.** The standard reports and the added view side by side, each number traced to its tables.

Business Process Solutions is Microsoft's product, as Microsoft Learn describes it.
<!-- /figure -->

#### How they could fit together

Business Process Solutions brings SAP data into Fabric and ships standard data models, semantic models and Power BI
reports. For its standard areas, start with what it ships.

<!-- figure:bps-flow -->
1. SAP systems, the source: SAP S/4HANA and SAP ECC.
2. Business Process Solutions in Fabric, Microsoft's product as Microsoft Learn describes it: extraction and
   transformation into bronze, silver and gold layers in OneLake; data models, and for its standard areas semantic
   models and Power BI reports.
3. The tables it lands in Fabric: in the gold layer, business-ready models, star schemas of facts and dimensions.
4. Krusgraph reads those tables with the user's own permissions, proposes keys and links by rule (the SAP pack), counts
   them on the rows, shows a dry run and creates only after a yes.
5. What Krusgraph builds, for what you add beyond the standard areas: a semantic model, a report, a data agent, an
   ontology, an API for GraphQL, notebooks and a pipeline. For its standard areas, start with what it ships.
<!-- /figure -->

On the tables that have landed in Fabric, Krusgraph can add:

- **Checks against the rows:** keys and links counted, and totals that would count twice, before something new is built
  on those tables.
- **An ontology:** a Fabric IQ ontology built from the plan you approved
  ([Fabric IQ: the same graph as an ontology](/docs/build-from-a-plan/fabric-iq-the-same-graph-as-an-ontology)).
- **Customer-specific tables:** your own tables and views next to the standard content, with keys and links proposed
  by rule and counted.
- **Links to other systems:** tables from your other systems, such as Dynamics 365 or Salesforce, linked by rules and
  counted ([Match records across systems](/docs/explore-and-check/match-records-across-systems)).

**Where they overlap.** Krusgraph can also create a semantic model, a Power BI report and a data agent. Business Process
Solutions ships its own for its standard areas, with hierarchies and currency conversion. For those areas, use the ones
BPS ships.

#### Status

- The SAP pack has been tested on synthetic SAP-shaped data.
- Krusgraph for Fabric is in public preview. The name Krusgraph.Modeler is registered with Microsoft; it is published
  to an organisation's tenant on request ([Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)).

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft or SAP. Microsoft, Microsoft
Fabric, Fabric IQ, Power BI and Dynamics 365 are trademarks of the Microsoft group of companies. SAP, SAP S/4HANA and
SAP ECC are trademarks or registered trademarks of SAP SE in Germany and other countries. Salesforce is a trademark of
Salesforce, Inc.*

### Monitor ERP and Krusgraph

**Running Monitor ERP and want your data in Microsoft Fabric?** Krusgraph maps the tables once they are in Fabric,
proposes keys and links by rule, counts them on your rows and builds the items you approve.

Krusgraph comes in two forms: the Krusgraph MCP server, which you use from your AI assistant, and Krusgraph for Fabric, a
workload you use inside your Fabric workspace. Both read the tables after they have landed in Fabric; neither connects
to Monitor ERP. [Get started with the MCP server](/docs/get-started/connect) · [Krusgraph for Fabric](/docs/krusgraph-for-fabric)

Below: what Monitor ERP is, how its data could reach Fabric, what Krusgraph does once it is there, where the rows stay,
what would help, and what is built today.

<!-- figure:mon-film -->
Film: [Monitor ERP and Krusgraph](/static/media/krusgraph-monitor-erp.mp4), a little over a minute, with drawn screens.
Made with AI. No data from Monitor ERP or from any customer is shown.
<!-- /figure -->

<!-- figure:erp-flow -->
1. Monitor ERP, the source: an ERP system for manufacturing companies, by Monitor ERP System AB.
2. A route into your Fabric, with Fabric's own tools in your tenant: the API through a notebook (designed, not built), the
   database through a Copy job and a gateway (designed, not built), or file exports loaded by a notebook (built).
3. The landed tables, in a lakehouse in your Fabric, on your capacity.
4. Krusgraph maps the tables, proposes keys and links by rule, counts them on your rows, shows a dry run and creates only
   after your yes. There is no Monitor pack.
5. The Fabric items you approve: a semantic model, a report, a data agent, an ontology, an API for GraphQL, notebooks
   and a pipeline.
<!-- /figure -->

#### What Monitor ERP is

Monitor ERP is a Swedish ERP system for manufacturing companies, made by Monitor ERP System AB. This page describes it
only that far; [Monitor ERP System AB's own site](https://www.monitorerp.com/) is the reference for the product. We found no public field
reference for Monitor ERP.

#### How Monitor data could reach Fabric

Krusgraph does not move rows. The data reaches Fabric with Fabric's own tools, in your tenant, on your capacity. Three
routes are designed. Which one fits depends on your Monitor licence and on Monitor ERP System AB, not on Krusgraph:

| Route | What it needs | State today |
| --- | --- | --- |
| The API, through a notebook in your Fabric | API access under your Monitor licence. The notebook would read the API key at run time from your own Azure Key Vault, so the key is never in code and never reaches Krusgraph | Designed, not built |
| The database, through a Copy job and a gateway | Read access to the database, if you host it and your licence and support agreement allow direct reads, with a login that can only read | Designed, not built |
| File exports | Files you export from Monitor ERP and upload to your lakehouse | The load notebook is built and tested on a local Spark. No screen offers it yet |

Nothing in these routes is built for Monitor ERP specifically.

#### What Krusgraph does once the tables have landed

The same steps as for any source ([The short version](/docs/concepts/the-short-version)):

- **General rules.** Krusgraph proposes keys and links by fixed rules, and shows the rule behind each one
  ([How relationships are inferred](/docs/concepts/how-relationships-are-inferred)). A column whose meaning is unclear
  is reported, not guessed.
- **Swedish business words.** When a name finds nothing literally, Krusgraph also tries common Swedish business words,
  such as kund, artikel, faktura and leverantör. They have been measured on synthetic schemas written for the purpose.
- **Checks on your rows.** Every key and link is counted against the rows: keys that are not unique, and links with rows
  that match nothing ([Review, check, then create](/docs/explore-and-check/review-check-then-create)). If you know
  keys the names do not show, you can give them to Krusgraph.
- **A dry run, then your yes.** Each item is shown as a dry run first and created only after you say yes. Nothing is
  deleted.

**There is no Monitor pack.** A pack is Krusgraph's list of known keys and links for one system, each with its source,
as for SAP ([SAP on Fabric](/docs/concepts/sap-on-fabric)). A Monitor pack would be built only from three sources:
Monitor's own documentation, as far as it is public or shared with permission; a customer's schema export (table and
column names, types and declared keys, no rows), given with written permission; and checks on that customer's own rows,
run in the customer's Fabric. Nothing in it would be guessed, and a key or link would be marked as counted only after a
check on real rows.

#### The gap Krusgraph fills

Getting Monitor ERP data into Fabric is half the job. The other half starts once the tables have landed, and nobody has
told Fabric that the order lines belong to the orders, or that the part number in one table is the same part as in
another.

Someone has to work out which columns are keys, which columns link the tables, and whether those links hold in the
rows, preferably before a report shows the wrong delivery figure to the whole management team. That is the step
Krusgraph does.

What a Monitor ERP customer could get from both:

- **Their Monitor ERP data in their own Fabric**, next to data from their other systems.
- **Keys and links proposed by rule and counted on their own rows**, each decision shown and theirs to accept or reject.
- **Fabric items built from the plan they approved:** a semantic model, a report, a data agent or an ontology, each
  after a dry run.

[The status below](#status) says what is built.

#### Where the rows stay

Whatever the route, the rows stay in your tenant and the loads run on your capacity. The steps that map, check and build
return names, types, rules and counts, not row values. One optional tool shows a few rows when a column's meaning is
unclear, and it masks columns that look like personal data unless you ask for them. In the designed routes, passwords
and API keys stay in your Key Vault or a Fabric connection. What Krusgraph's server keeps is on [Trust](/trust).

#### What would help

These are questions we would like to ask Monitor ERP System AB. The answers decide which route fits and whether a Monitor
pack can be built:

- **Partner API key.** Is there a partner API key? Is such a key per integrator or per customer, and is one needed when
  the code runs in the customer's own Fabric under the customer's own key?
- **API licence.** What does an API licence allow, and is it the customer's licence or the integrator's?
- **Rate limits.** How many calls, how fast, and is there a "changed since" filter, so that a load reads only what has
  changed?
- **Direct database reads.** May a customer who hosts the database read it directly, and on which database engine and
  version?
- **Field documentation.** Is a field reference available to licensed customers, and may it be shared for building a
  pack?

#### Status

- Nothing is built for Monitor ERP specifically, and there is no Monitor pack.
- Of the three routes into Fabric, only the loading of file exports is built. It has been tested on a local Spark.
- The general rules, the Swedish business words and the checks on the rows run on whatever tables land in Fabric.
- Krusgraph for Fabric is in public preview. The name Krusgraph.Modeler is registered with Microsoft; it is published
  to an organisation's tenant on request ([Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)).

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Monitor ERP System AB or Microsoft.
Monitor ERP is a product of Monitor ERP System AB. Microsoft, Microsoft Fabric, Fabric IQ, Power BI and Azure are
trademarks of the Microsoft group of companies. Monitor and Monitor ERP are trademarks of their owner.*

### Intent-driven design

**Most data projects start with the tables and hope the KPIs follow. Intent-driven design starts with the question.**
Someone in the business writes down what they want to know, "revenue per customer and month", and the work runs
backwards from there: which tables and fields answer it, which joins it needs, what is missing, and finally what the
end user gets.

The question decides which tables matter. Which domain each table belongs to, and who answers for it, is on
[Domain-driven design for data](/docs/concepts/domain-driven-design-for-data) and
[Data mesh on Microsoft Fabric](/docs/concepts/data-mesh-on-microsoft-fabric); what a domain offers others is on
[Data products](/docs/concepts/data-products).

This page follows the order Microsoft uses for its reference architectures: the picture, the steps, then what is built
and what is not.

#### Architecture

<!-- figure:intent-flow -->
1. The intent: a KPI in plain words, such as revenue per customer and month, or late deliveries per customer, collected
   wherever the business works.
2. Krusgraph matches each request to the data by rules, with no AI model: answerable now, answerable with a trap (the
   rule it must follow, with its counts), missing data (the table or field named), or unclear (one question to answer
   first). Built for SAP order-to-cash and tested on synthetic data.
3. What is missing is brought in with Fabric's own tools: mirroring, a Copy job through a gateway, a notebook for a
   REST API, or file exports. Naming the missing table and field is built; setting up the route is planned, on the
   roadmap.
4. Krusgraph plans, checks and builds after your yes: keys and links counted on the rows, then gold views, a semantic
   model, a report and a data agent. The data agent's example queries start with the id of the request they answer;
   the gold views and the semantic model get the tables those requests use, without the id. Created live on synthetic
   data; the data agent is experimental.
5. The answer: the business asks the data agent in Microsoft 365 Copilot, published as Microsoft Learn documents.

Krusgraph does not connect to source systems today. It reads tables once they have landed in Fabric; connecting is on
the roadmap ([below](#on-the-roadmap)).
<!-- /figure -->

#### Dataflow, with an example

Take three requests on the synthetic SAP order-to-cash demo:

| Request | What Krusgraph says | Why |
| --- | --- | --- |
| Revenue per customer and month | Answerable now | The billing header is counted once per billing document, by sold-to party and billing month. Its key was counted unique. |
| Order value per material and month | Answerable, with a trap | The order header's value repeats on every order line, so the query sums the lines instead. One line points at no order and is left out. |
| Late deliveries per customer | Missing data | The actual goods issue date (`LIKP.WADAT_IST`) is not in the plan. The date the delivery was created is not the date it left. |

The first two become queries, and the tables they use go to the gold views and the semantic model. The third tells you
exactly which field to bring in before anyone builds a chart that answers the wrong question. The data agent gets one
example query per answerable request, with the request's id at the top, so a year later you can still see why a view
exists.

#### Components

- **`requirements_draft`** matches a pasted list of requests to the checked plan
  ([From business requirements to checked items](https://github.com/Krusmaster/fabric-backend/blob/main/docs/REQUIREMENTS-TO-FABRIC.md)).
- **`plan_backend` and `validate_plan`** propose the keys and links and count them on the rows
  ([Review, check, then create](/docs/explore-and-check/review-check-then-create)).
- **The creating tools** build the gold views, semantic model, report and data agent, each after a dry run
  ([One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)).
- **Fabric's own tools** land what is missing: mirroring, Copy jobs, notebooks and file loads. Krusgraph's part in
  that step is planned: [Krusgraph Connect](https://github.com/Krusmaster/fabric-backend/blob/main/docs/CONNECT-DESIGN.md),
  on the roadmap below.

#### On the roadmap

**Joule as the first step: planned.** For SAP, the request could begin in SAP Joule. Joule would name the business process
behind the KPI, the integration candidates (the SAP tables, views or APIs that hold the data) and their schemas. Krusgraph
would take that list as the input to its plan: which tables to land in the lakehouse, how they connect, and what to check
on the rows once they are there. Together with Krusgraph Connect below, that makes the flow from a request to a built item
run on its own, with a dry run and your yes at each step that creates something. This depends on what SAP offers through
Joule, Agent2Agent and SAP's MCP gateway; nothing of it is built, and no date is set ([Copilot Studio, Joule and
Krusgraph](/docs/get-started/copilot-studio-joule-and-krusgraph)).

**Krusgraph Connect: planned.** The step where Krusgraph would connect to your systems and fetch the tables and views a
request needs. The plan is that Krusgraph names what is missing, proposes the route for each source and sets it up in
your own Fabric with Fabric's own tools:

- **Databases:** mirroring where Fabric supports it, otherwise a Copy job through a gateway.
- **Systems with only a REST API:** a notebook in your Fabric that calls the API under your own key.
- **File exports:** a notebook that loads the files you upload.

Every setup would be a dry run first and your yes, as with everything Krusgraph creates. The design is written down;
nothing of it is built, and no date is set. Until then, the tables land with Fabric's own tools, set up by you or your
partner, and Krusgraph takes over from there.

#### Considerations

- **Rules, not guesses.** The same list and the same plan give the same answer every time. A word the rules do not
  understand becomes a question, not a guess.
- **Only SAP order-to-cash today.** The word lists and the field names cover SAP order-to-cash in English and Swedish.
  Other areas and other ERP systems need their own pack.
- **No row values.** The matching reads names, rules and counts. Personal-data columns are never used.
- **You decide.** Nothing is created before a dry run and your yes.

#### Status

- `requirements_draft`: experimental; tested on the synthetic SAP demo.
- Planning, checking and building: created live in Fabric on synthetic data; the data agent is experimental.
- Bringing in a source: planned, on the roadmap; designed, not built.
- Asking the data agent in Microsoft 365 Copilot: Microsoft's, as Learn documents it.
- Copilot as an MCP client: GitHub Copilot in VS Code, in agent mode, has been tried with Krusgraph (8 December 2026).

#### How to work with it in data

The sketch above is the idea. This part is the work: what each step is in {{PRODUCT}}'s tools, who does it, and one
request followed through on the synthetic shop sample. Each step names the tool and what its answer holds, so you can
check it against the tool's own answer. Each tool that creates something answers with a dry run first and changes
Fabric only with `dry_run=false`, after your yes.

**The working loop**

1. **The question, in plain words.** One line per KPI: what it counts or adds up, by what, and per which period, such
   as "Order value per customer and month". Where a word can mean two things, write which: revenue as invoiced or as
   ordered, a list price or the price paid.
2. **Match it to the data: `requirements_draft` (experimental).** Paste the list. Each line gets an id (R1, R2 ... in
   the order given) and one of four states, by fixed word lists and the plan's names, with no AI: answerable; trap
   (answerable if the rule the answer states is followed); missing (the table or field is named); unclear (one
   question to answer first). The SAP word lists cover order-to-cash; on other tables, general rules read a count
   (RQ-G1), a sum or a value (RQ-G2) and an average (RQ-G3). "Quantity per product" is the sum of the quantity column;
   where several columns could be meant, the line gets a question. With `source_plan=true` and no source, it lists what the
   requests need before anything has landed. Its answer also says what to feed the next steps (`feeds`): the tables
   for the gold views and the semantic model, and one example query per answerable request for the data agent.
3. **The plan: `plan_backend`.** Keys and relationships, each with the rule that produced it (such as K2 for a column
   named after its table, R1 for a column named after the table it points at). Nothing is deployed. A column the rules
   cannot place is listed as ambiguous or unlinked, not guessed.
4. **The count: `validate_plan`.** Counts each key on the rows (rows, nulls, distinct) and each relationship (rows with
   a value, orphans), and lists the header amounts a join would repeat (`amount_levels`). The creating tools do not run
   it, so run it before you build. `requirements_draft` reads the same counts: a join that did not hold makes the
   request a trap, with the orphans named.
5. **The decisions.** What the rules and the counts leave open is for a person to decide: a link that only
   `suggest_relationships` proposes, a key, a definition. A link you accept goes into every later call as
   `confirmed=[...]`; `review_plan` writes each decision with its reason (`decisions=[...]`) into a file for your own
   repository. In `start`, this is the step decide.
6. **The dry run.** Each creating tool (`create_gold_views`, `create_semantic_model`, `create_report`,
   `create_data_agent` and the others) answers with what it would create, by name. A dry run with a gate says why the
   build would be of little use and which step comes first. A tool that needs a permission the operator has not
   granted answers kind `consent`, naming the scope; the dry run still works.
7. **The build.** The same call with `dry_run=false`, after your yes to exactly those names. A create that answered
   started (kind `timeout`) was sent once: call the same tool with `check` to read how it went, instead of sending it
   again. After a create that succeeded, `next_steps` lists what the data product still lacks and `already_built` what
   exists.
8. **Read it back: `verify_build` (tried live).** Reads each built item back and compares it with its dry run, by
   rules, not by AI; recounts a report's cards from the rows; flags doubled totals and what never refreshed or ran. It
   reads a semantic model, a report, an ontology, an API for GraphQL, a pipeline, a notebook and an app. It has no
   kind for the data agent or the drift monitor.
9. **Follow up: `plan_drift` and the drift monitor.** `plan_drift` compares today's plan with an existing API for
   GraphQL and says what `create_backend` with that name would change; it changes nothing. `create_drift_monitor`
   builds a notebook and a pipeline that, once scheduled, compare the plan each night with the last one saved in
   `krusgraph.plans` and have your Fabric e-mail what changed and what it reaches. It watches structure (tables,
   columns, types, keys, relationships), not values or freshness. When a change reaches a request, paste the same list
   again: the same list gives the same ids, so the request and what was built for it stay paired.

**Who does what**

| Role | Writes or decides | Tools |
| --- | --- | --- |
| Business owner | The question and its definition (what revenue means here); the answer to an unclear request; the yes to the names before a build. | Reads the states and the dry runs; says yes or no. |
| Analyst | The list as pasted, one request per line; the rule a trap states, carried into the report; whether the built report answers the question as defined. | `requirements_draft`, `answer_query_draft`, `verify_build` for the report's cards |
| Data engineer | Keys and links, from the rules and the counts; the decisions with their reasons; landing what is missing with Fabric's own tools; the dry runs and the builds. | `plan_backend`, `validate_plan`, `suggest_relationships`, `review_plan`, the creating tools, `verify_build`, `plan_drift`, `create_drift_monitor` |
| Platform admin | The permissions the creating tools need (kind `consent` names the scope); whether the drift monitor's schedule may run (the opt-in `DataPipeline.Execute.All`); the capacity the items run on. | The operator's settings; no tool of its own |

Where decisions are kept as rules (the local MCP server, [Decision rules](https://github.com/Krusmaster/fabric-backend/blob/main/docs/DECISION-RULES.md)),
each records the role that decided, never a person's name. The hosted service does not store decisions; the review
file in your repository is the record.

**A worked example: revenue per customer and month, on the shop sample**

The shop sample is seven synthetic tables: customers, categories, products, addresses, orders, order_items and
audit_log. `start` with `sample=true` walks it without Fabric. The counts below are what the tools answer on its rows.

*The question and its definition.* The business owner writes "Revenue per customer and month". The shop has no invoice
table and no amount column: what it can answer is quantity × list price on the order lines. So the definition is
written down with the request: revenue here is quantity × list price, the value as ordered at today's list price, not
the price paid.

*Matching it.* On the shop's plan and counts, the general rules give:

| Request as written | State | Why |
| --- | --- | --- |
| Revenue per customer and month | Missing (RQ-G0) | Revenue reads as the catalog's customer invoice (billing), and no table of the shop reads as one. That is right: the shop holds orders, not invoices. |
| Order value per customer and month | Trap (RQ-G2) | The sum of quantity × `products.list_price` by customer per month, over three joins counted on the rows. The trap it states: no column holds an amount, so the value is computed; a list price is not the price paid, and a later change of the price changes the history. Per month is `orders.order_date`, the first date column the rules found. |
| Sales per customer and month | Unclear (RQ-G4) | "Sales" is a word these rules do not read; the answer asks for the line to be written another way. |

The second line is the definition written in words the rules read, so that is the line that goes on. Its `feeds` name the
tables customers, order_items, orders and products for the gold views and the semantic model, and one example query for
the data agent that starts with `-- R1: Order value per customer and month`. `requirements_draft` with `sample=true` reads
the synthetic SAP demo, not the shop; on the shop it needs the tables in a lakehouse. The answers above come from the same
rules run on the shop's plan and counts.

*The plan.* `plan_backend` on the shop:

| Table | Key | Rule | Rows |
| --- | --- | --- | --- |
| customers | customer_id | K2 | 10 |
| categories | id | K2 | 3 |
| products | product_id | K2 | 8 |
| addresses | address_id | K2 | 17 |
| orders | order_id | K2 | 60 |
| order_items | order_id + line_no | K5 (a line: the reference to its header plus a line number) | 134 |
| audit_log | none | K3 (queried, never pointed at) | 40 |

| Relationship | Rule | Used by the request |
| --- | --- | --- |
| order_items.order_id → orders.order_id | R1 | yes |
| orders.customer_id → customers.customer_id | R1 | yes |
| order_items.product_id → products.product_id | R1 | yes |
| products.category_id → categories.id | R1 | no |
| addresses.customer_id → customers.customer_id | R1 | no |
| audit_log.customer_id → customers.customer_id | R1 | no |

`orders.ship_to_id` is a column no naming rule places on the sample. `suggest_relationships` proposes
`addresses.address_id`: all 60 values are there, 15 different ones. On the same tables in a lakehouse, rule R5 counts
the rows and plans it. The request does not use it, so it can wait for its own decision.

*The count.* `validate_plan` on the sample: 6 of 6 keys unique and 6 of 6 relationships hold without orphans, over
232 rows of the keyed tables. The three joins the request uses: order_items → orders, 134 rows with a value and 0
orphans; orders → customers, 60 and 0; order_items → products, 134 and 0. Under `amount_levels` it names the trap in
numbers: `products.list_price` summed over the joined order lines gives 22 610.90; once per product it is 1 666.60
(about 13.6x). The price is multiplied by the quantity on each line, never summed over the lines.

*The decisions.* Two, both written into the review file with their reasons: the definition (list price, not price
paid; the business owner's) and that `orders.ship_to_id` stays open (the data engineer's; this request does not need
it).

*The dry run and the build.* `create_gold_views` and `create_semantic_model` with `tables=["customers", "order_items",
"orders", "products"]`, then `create_data_agent` with the request. The semantic model's measure for the definition is
**Order amount**: `SUMX('order_items', 'order_items'[quantity] * RELATED('products'[list_price]))`, at line level, with
the note that the price is the list price as it stands at query time. {{PRODUCT}} does not create a measure named
Revenue. If the report should say Revenue, that is a change to the report or the model by a person; the dry run of a
later update in place of that model lists a measure added by hand as in the live model and not in the plan, which the
update would remove, so build under another name or keep the label in the report.

*Read back and follow up.* `verify_build` with the names that were built, such as
`{"semantic_model": "shop_model", "report": "shop_report"}`; then `plan_drift` before the next change to the API, or
a drift monitor on the lakehouse. On 29 November 2026 `verify_build` was tried live on the shop's data product.

**Built and planned**

- **Built:** naming what a request needs and what is missing, with `requirements_draft` (experimental). Also built: the
  plan, the count, the review file and the decisions in it; the dry runs and the builds of gold views, a semantic model, a
  report and a data agent (created live in Fabric on synthetic data; the data agent is experimental); `verify_build`
  (tried live); `plan_drift` and the drift monitor (the monitor's schedule is off by default).
- **Not built:** `semantic_model_draft` does not take a request's measures as input; `requirements_draft` gives them
  as a list to review.
- **Planned, on the roadmap, no date:** Joule as the first step, and Krusgraph Connect, which would set up the route
  for what is missing (mirroring, a Copy job through a gateway, a notebook for a REST API, file loads)
  ([On the roadmap](#on-the-roadmap)). Until then, the data engineer lands the missing tables with Fabric's own tools,
  and the loop goes on from step 3.

**Common mistakes**

- **Starting from the tables.** A model of every table answers no one's question in particular, and the question it
  misses is found by the first person who reads the report. Start from the list; let `requirements_draft`'s `feeds`
  name the tables.
- **Guessing joins.** A column that looks like it points somewhere is not a link. On the shop, `orders.ship_to_id`
  matched against `customers.customer_id` finds 35 of the 60 values; against `addresses.address_id` it finds all 60.
  Use the links the rules planned and the counts held, and decide the rest with the counts in front of you.
- **Building before counting.** The creating tools do not run `validate_plan`. A key with duplicates or a link with
  orphans builds without complaint and gives wrong totals later; a header amount summed over its lines gives 22 610.90
  where 1 666.60 is right.
- **Leaving the definition unwritten.** "Revenue" can be invoiced, ordered or paid. On the shop, the request stayed
  missing until the definition said what it is, and the measure that answers it is named after what it adds up.
- **Treating the dry run as the check.** A dry run says what would be created, not whether the numbers are right.
  Count first, read back with `verify_build` after.

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft or SAP. Microsoft, Microsoft
Fabric and Microsoft 365 Copilot are trademarks of the Microsoft group of companies. SAP is a trademark or registered
trademark of SAP SE in Germany and other countries.*

### When you do not need {{PRODUCT}}

{{PRODUCT}} works out how the tables of a source relate, names the rule behind each key and relationship, counts them
against the rows when you ask, and builds Fabric items from the plan you reviewed. That is work for a certain kind of
source. For other sources and other needs something you already have is enough, and this page lists those cases. Each
case says what to use instead, what {{PRODUCT}} would add if you used it anyway, and how to tell which case you are in.

How this page was written: the other tools are named as alternatives with a link to their own documentation, and nothing
is claimed about how well they do their work. What they are and what they need is on the linked page, read 24 December
2026. What {{PRODUCT}} does is described on [How relationships are
inferred](/docs/concepts/how-relationships-are-inferred) and, item by item, under [Choosing what to build](/docs/items).

#### A reviewed semantic model already exists

- **Use instead:** the model you have. Reports, Excel and agents can read it as it is, and an ontology (preview) can be
  generated from it in Fabric: [Generate an ontology from semantic models](https://learn.microsoft.com/fabric/iq/ontology/how-to-generate-from-semantic-models)
  (Learn, read 24 December 2026), which says the relationship types follow the relationships defined in the model.
- **What {{PRODUCT}} would add:** little. `compare_semantic_model` checks the model's relationships against a plan of
  the same source and lists where they differ, which is a second opinion and not a requirement.
- **How to tell:** somebody can say who went through the model's relationships and when, and the totals in its reports
  agree with the source system.

#### The keys are already declared, and you trust them

- **Use instead:** the declared keys. A Fabric warehouse and a SQL analytics endpoint can carry primary and foreign
  keys: [Primary, foreign, and unique keys](https://learn.microsoft.com/fabric/data-warehouse/table-constraints)
  (Learn, read 24 December 2026). Tools that read declared keys can then follow them directly.
- **What {{PRODUCT}} would add:** it reads declared keys first and they always win over a name rule (rules K0 and R0),
  so the plan would repeat what you have. The one addition is the count: the same Learn page says these constraints are
  supported only as `NOT ENFORCED`, so a declared key can still hold duplicates, and `validate_plan` counts that.
- **How to tell:** the keys are in the table definitions, someone keeps them when tables change, and the load that
  fills the tables checks them.

#### A handful of tables you know by heart

- **Use instead:** your own hands. Draw the relationships in Power BI
  ([Create and manage relationships](https://learn.microsoft.com/power-bi/transform-model/desktop-create-and-manage-relationships),
  Learn, read 24 December 2026) or write the joins in SQL.
- **What {{PRODUCT}} would add:** a count of the keys and references you already believe in, and the same definition
  as several items. A plan for five tables tells its owner nothing new about how they connect.
- **How to tell:** you can write the joins down from memory, and nobody else has to take over the reasoning behind
  them.

#### You want an answer, not an item

- **Use instead:** a query. The SQL analytics endpoint and the warehouse answer T-SQL
  ([Query the warehouse or SQL analytics endpoint](https://learn.microsoft.com/fabric/data-warehouse/query-warehouse),
  Learn, read 24 December 2026); a notebook or a report you already have does the same job.
- **What {{PRODUCT}} would add:** `join_path` says how two tables connect and gives the SQL, and `validate_plan` counts
  the keys and references that join rests on, both without creating anything. An API, a model or a view is something to own
  afterwards, and for one figure that is more than the question needs.
- **How to tell:** the question will not come back next month, and nobody else needs the same figure.

#### A one-off question to Copilot or a chat assistant

- **Use instead:** the assistant you have, on the model or data that exists.
  [Copilot in Fabric](https://learn.microsoft.com/fabric/fundamentals/copilot-fabric-overview) and
  [Copilot for Power BI](https://learn.microsoft.com/power-bi/create-reports/copilot-introduction) are described on
  Learn (read 24 December 2026), with what each needs.
- **What {{PRODUCT}} would add:** nothing to the question itself. {{PRODUCT}} is the step before: a model whose keys and
  relationships each have a rule and a count. If such a model already exists, ask the assistant ([Ask from
  Copilot](/docs/get-started/ask-from-copilot)).
- **How to tell:** the answer is read once by someone who would notice if it were wrong, and no report or decision is
  built on it.

#### You already write Python in a notebook

- **Use instead:** semantic link, Microsoft's Python library for Fabric notebooks
  ([What is semantic link?](https://learn.microsoft.com/fabric/data-science/semantic-link-overview); the tutorial
  [Discover relationships using semantic link](https://learn.microsoft.com/fabric/data-science/tutorial-relationships-detection)
  shows its functions for proposing relationships and listing the values that break them; Learn, read
  24 December 2026).
- **What {{PRODUCT}} would add:** keys and relationships that span several columns (SAP-shaped tables), the name of the
  rule on every proposal, and the build from the plan afterwards, without a notebook. The two use different methods and
  can propose different links; {{PRODUCT}}'s rules miss some, and [the scores page](/scores) lists what they find, get
  wrong and miss on schemas with known answers.
- **How to tell:** the team works in notebooks already, and what you want is a table of proposed links to read, not
  items built from them.

#### An agent should carry out work you have already designed

- **Use instead:** Microsoft's own MCP servers for Fabric and Power BI, which manage workspaces and items, read files
  and run queries, for example the [local Fabric MCP server](https://learn.microsoft.com/fabric/onelake/onelake-local-mcp)
  (Learn, read 24 December 2026). The others are listed on
  [With Microsoft's Fabric MCP servers](/docs/reference/with-microsoft-s-fabric-mcp-servers).
- **What {{PRODUCT}} would add:** the plan, when there is none: how the tables relate, with a rule and a count. Both
  can be added to the same client, and the page above describes a usual division of work. {{PRODUCT}} is not a tool
  for day-to-day operations on a workspace, and none of its tools deletes an item.
- **How to tell:** you already know how the tables relate and which items you want, and the open task is doing it.

#### When {{PRODUCT}} helps

- **Many tables and no declared keys.** A lakehouse filled from a source system can hold hundreds of tables with no
  key in any definition. {{PRODUCT}} proposes keys and relationships by fixed rules and reports an ambiguous column
  instead of guessing.
- **You have to show why each link is there.** Every key and relationship carries the rule that produced it, and
  `validate_plan` counts it against the rows, so a reviewer reads a rule and a number, not a judgement. The count is a
  step you run: `create_backend` does not run it for you.
- **Several items should come from one reviewed plan.** The API for GraphQL, the semantic model, the views and the
  other items on [Choosing what to build](/docs/items) are built from the same plan, each with a dry run first and
  nothing deleted.

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft. Microsoft, Microsoft Fabric,
Fabric IQ, Power BI and Microsoft Copilot are trademarks of the Microsoft group of companies.*

## Check

How a plan is made, how to read it, how to check it against the rows before anything is built, how to keep the review, and the fixes proposed for what the check finds.

### Review, check, then create

<!-- figure:docs-film-review-check-then-create -->
In 43 seconds: read the plan, count it against the rows, then create after a dry run. [Film](/static/media/krusgraph-docs-review-check-then-create.mp4). Made with AI. Synthetic data.
<!-- /figure -->

**To start in Fabric:** in your workspace, choose **+ New item → Krusgraph** and pick a lakehouse.

A plan is a proposal, so read it before anything is built.

1. **Review the plan.** Each key and relationship carries the rule that made it; ambiguous columns and tables without a key are listed. Correct a key with `keys` and add a relationship the rules did not make with `confirmed`.
2. **Check it against the data.** `validate_plan` counts duplicate and NULL key values and references with no matching row. `create_backend` does not run it for you, so ask for it. A check that passes shows the data agrees with the plan today; it does not show that the plan means the right thing. With `fixes=true` it also proposes a fix per finding and applies nothing (see *Fix data issues*).
3. **Create the API.** `create_backend` creates the API for GraphQL item, or updates the one with that name. By default it answers with a dry run (created or updated, what changes, the checks that passed); `dry_run=false` writes. An update keeps the field names the existing API has for the same relationships. If it would still remove relationships the API has, nothing is written and the answer lists them with the `confirmed` entries that keep them (both field names included); `allow_removals=true` drops them on purpose.
4. **Query it.** `describe_backend` gives the field names; `query_graphql` runs read-only queries and refuses mutations. Two portal steps stay manual (see below).
5. **Keep the review.** `review_plan` writes the plan, your decisions with their reasons and the check results as one
   file for your own repository. Pass it back later as `previous`: the corrections apply again and what changed since
   is listed (see *Keep your review*).

What the check counts, as formulas, with the SQL it sends: [Counting a plan against the rows](/docs/concepts/mathematics#counting-a-plan-against-the-rows-validate-plan)
and [the total that doubles](/docs/concepts/mathematics#the-total-that-doubles-rows-per-header).

<!-- figure:docs-film-verify-what-was-built -->
**After the build: verify.** In 47 seconds: verify_build reads each item back and compares it with the dry run, by rules, not by AI. [Film](/static/media/krusgraph-docs-verify-what-was-built.mp4). Made with AI. Synthetic data.
<!-- /figure -->

### Preview answers before you build

Before anything is built, the dry run of `create_semantic_model` can show what each proposed measure would return. Pass `preview=true`: every measure of the draft is counted on your rows with read-only queries, under your own sign-in, and the answer gets `preview_answers`.

**These are counts on the current rows, not a forecast.** They say what the measure returns on the rows as they are when you ask. The rows change, and the model may read silver or gold tables that do not exist yet, so the built model can answer differently after a refresh.

Each preview answer carries:

- **the number**: the measure's count or sum, and for most measures the top 5 groups of one dimension with the rest counted together;
- **the SQL it ran**, so you can run it yourself;
- **the relationship path** it used, each step with the plan's rule (R1, SAP pack, SAP flow);
- **a fan-out check** of every join in that SQL: each join goes from the many side onto the whole key of the one side, so it adds no rows. A key that `validate_plan` counted as not unique is flagged and its query is not run. A measure that sums an amount at header level gets the trap written out: the same sum over the joined line rows and how many rows that join makes (for example 3 orders become 7 joined rows, factor 2.33).

Strict mode is the default and the only mode:

- only `COUNT` and `SUM` are read, never a row's value;
- at most one grouping dimension, top 5 groups; a group of fewer than 3 rows is never shown on its own, and a sum over fewer than 3 rows is not shown;
- a column flagged as personal data is never summed or grouped by, and no column of a table of people or addresses is grouped by; the answer lists what was left out and by which rule;
- with `KRUSGRAPH_NO_ROW_VALUES` on, group labels are replaced by "group 1", "group 2" and so on.

A measure whose DAX is not one of the forms the draft writes is listed as not previewed, with the reason; nothing is guessed. On SAP sources the six counting measures of the order-to-invoice flow are previewed first, counted from the view's definition over the source tables. At most 12 measures are previewed per call, within the call's time budget; narrow with `tables` to preview others.

### Keep your review

<!-- figure:docs-film-keep-your-review -->
In 48 seconds: one file with the plan, your decisions and the checks, for your own repository. [Film](/static/media/krusgraph-docs-keep-your-review.mp4). Made with AI. Synthetic data.
<!-- /figure -->

A review is worth keeping when the next report or app builds on the same tables. `review_plan` returns one JSON file
(`krusgraph-review.<source>.<schema>.json`) and a short Markdown report; it creates nothing in Fabric.

- **What it holds:** the format and its version, a plan id, the source (workspace, item and schema names), a
  fingerprint of the tables' columns and types, the plan snapshot (the same one the drift monitor keeps), every key and
  relationship as an item (`key:orders`, `rel:orders.customer_id>customers`) with its rule and what the rules alone
  proposed when you corrected it, open questions (ambiguous columns, tables without a key, items you left open), and the
  `keys` and `confirmed` arguments that carry your corrections into the other tools. Names, types, rules, decisions and
  counts only: no row values, samples, connection strings or tokens.
- **Two statuses per item.** *Review* is what a person decided: proposed, accepted, rejected or open, with a reason
  (`decisions`). *Check* is what the counting queries found: not checked, passed, failed or stale, with the counts and
  the time. They are kept apart: an accepted relationship can fail its check, and a passing check does not show that a
  relationship means the right thing.
- **Reading it back.** With `previous`, the decisions apply again, the schema is compared with the file's (tables,
  columns, types, keys and relationships added or removed), decisions that no longer match the plan are listed, and a
  check on a table whose columns changed becomes *stale*: an old pass is not carried forward as new evidence.
  `validate=true` runs the checks again.
- **Limits.** A relationship you reject stays rejected in the file, but the other tools still infer it from the names;
  leave it out of what you build. A large schema may not fit one answer; `tables` limits the file to an area.

#### The studio state (experimental)

One versioned JSON per data product that gathers what the steps above already produced, for a page or a card to draw:
`fabric_backend.studio_state.build(plan, review, validation=..., dry_runs=..., requirements=...)`. It is a library
function only; no tool and no tool option returns it yet. It runs no query and changes nothing in Fabric.

- **What it holds:** `graph` (tables with their key, relationships with the rule that made each, its certainty, review
  and check status; nodes and edges in the `krusgraph-graph` format, version 1), `checks` (the review's one count of
  keys and links), `decisions` (the links that wait for a person, why, and the counted evidence; the plan's own
  questions; the decisions already made), `measures` (the semantic model draft's suggested measures with their reasons,
  and a matched requirements list when given), `dry_runs` (one card per creating tool's dry-run answer; without one,
  the offline drafts marked `draft`), `preview_answers` (an empty slot for now) and `log` (the check time, the change
  list and entries you pass).
- **Versioned:** `format` `krusgraph-studio-state`, `version` 1, and a `state_id` digest of everything but the log. The
  same inputs give the same bytes.
- **Limits:** experimental, tested on synthetic data only (the shop, the SAP demo and the mill samples). Names, types,
  rules, decisions and counts only, no row values.

### Fix data issues

`validate_plan` with `fixes=true` proposes one fix per finding of the check. It proposes only: nothing is applied,
written or run. Each entry has an `id`, what is wrong, the fix in plain words, the counts before (the check's own) and
the counts expected after, the PySpark lines the silver notebook would add, the T-SQL that counted it, and a `type`:

- **mechanical**, a stated rule with nothing to decide: a row with a NULL key goes to quarantine; of exact copies of a
  row one stays; rows that share a key and differ keep the latest by a load or change time column when the table has
  one (named like `updated_at`); a reference that matches no row goes to quarantine, so nothing is lost; an amount a
  flat table repeats on every row of a header value moves to a table with one row per header value.
- **business_decision**, a question with options and no default: which of two differing rows is right when no time
  column orders them, whether an orphan should be dropped for good or its parent created, which level a header amount
  belongs to when a join with its lines would sum it once per line (the two sums are run and returned side by side),
  and every finding with no mechanical fix.

A NULL in a reference column is not an orphan: it is not counted as one, and the row stays. To tell exact copies from
differing rows, `fixes=true` runs one more counting query per key that is not unique. `review` takes a file from
`review_plan` (its keys and relationships are used, and its decisions show on each entry); `tables` keeps the entries
about some tables.

To apply, pass the ids you accept to `silver_notebook_draft` or `create_silver_notebook` as `fixes=["key:customers",
"rel:orders.customer_id>customers"]`. An orphan fix takes `{"id": ..., "choice": "set_null"}` where that is offered; a
duplicate key takes `{"id": ..., "winner": "<column>"}`. The notebook applies exactly those fixes, in silver only: it
reads the source tables, writes the silver tables and `krusgraph_quarantine` (every row it removes, with the reason), and
prints a table of counts per fix at the end. An id that is only a question is refused, and a decision still open stops the
notebook before it writes anything. `create_silver_notebook` stays a dry run unless `dry_run=false`, and the notebook runs
only when you run it. Unit-tested on 8 November 2026 on the six datasets of /check and the shop example
(tests/test_n155_fix_plan.py).

### Find lost leading zeros

An import can read `001245` as a number and write `1245`. The key then no longer meets the same key in the other table. It is
common with files. Fabric's shortcut for Excel files does it, and Microsoft says so
([Excel limitations](https://learn.microsoft.com/en-us/fabric/onelake/shortcuts/transformations#excel-limitations), in preview, read 1
January 2027).

`validate_plan` can count it: *"312 of 340 orphans match when padded to 6 characters"*. It works for any source, not only for Excel.

- **It can be chance.** Two different number series can meet when they are padded. The answer says how many would match by chance, and
  draws no conclusion when that is most of them.
- **Fix it at the source.** Read the column as text where the table is loaded. If the file itself has no zeros, ask whoever exports it.
- **An expression to review.** The answer has T-SQL that puts the zeros back. {{PRODUCT}} does not run it and changes nothing.

*For operators: this is behind the setting `KRUSGRAPH_LOST_ZEROS=1` and is off by default.*

### Check SQL from an agent

A data agent or a notebook assistant writes a SELECT, and its numbers look plausible. `validate_plan` with `query` set
to that SELECT reads it against the plan before anyone reads the numbers, and answers under the key "query_check". The query
itself is never run. Without `tables`, the check counts the keys and relationships of the tables the query names, so
each join comes with its counts from the same call.

- **Each join.** The column equalities between two tables (in `ON`, or in `WHERE` for a comma join) are compared with
  the plan's relationships. The answer says *matches* with the relationship, the rule that made it (a K or R rule, a
  cross-schema rule, or the SAP pack) and its counts (rows with a value, orphans); *partial* when the join uses only
  some of the relationship's columns (`VBAP.VBELN = VBAK.VBELN` without `MANDT`); or *not covered by the plan*, with
  the relationships the plan does have between the two tables. A table joined by no column equality at all is listed too.
- **The total that doubles.** `SUM` or `AVG` over a header amount (`SUM(products.list_price)`, `SUM(VBAK.NETWR)`) in a
  SELECT that joins the header to its line table on the relationship's columns: the join repeats the amount once per
  line row, so the sum is too large and the average is weighted by the number of lines. The warning carries the
  lines per header that `validate_plan` counted.
- **Two tables that only meet in a third.** `SUM`, `AVG` or `COUNT` over `invoices` in a SELECT that also joins
  `contact_info`, where both point at `customers` and not at each other: each invoice is read once per contact of the
  same customer. The warning names the two tables, the one they share and its key, what is repeated, and what to do
  instead: aggregate each table per key first and then join, or use `EXISTS` when the other table is only a filter. It
  is not given when the other table has at most one row per key, when each is aggregated on its own first, or for
  `COUNT(DISTINCT ...)`, `MIN` and `MAX`. Where a filter or a `GROUP BY` may leave one row and the text does not tell,
  the aggregate is *not judged*, with the reason. [What does "Can't determine relationships between the fields"
  mean?](/docs/answers/cant-determine-relationships) shows the shape with numbers.
- **What the plan does not know.** Tables that are not in the plan (or are in another schema) and columns that no
  table of the FROM has.

- **CTEs.** `WITH a AS (SELECT ...) SELECT ... FROM a JOIN ...` is read by putting each CTE where it is used, as a
  derived table. A CTE over one table of the plan, or over such a CTE, keeps that table's columns and rows, so its joins
  are compared with the plan's relationships like the table's own. A CTE grouped by the header's key (`GROUP BY MANDT,
  VBELN` on `VBAP`) gives one row per header row: joined to the header, it is not a fan-out. A header amount summed
  outside a CTE that joins the header to its lines is followed into the CTE, and the warning says so.
- **Chains of joins.** Header, item, schedule line: `SUM(VBAK.NETWR)` over `VBAP` and on to `VBEP` repeats the order
  value once per schedule line. When every step is a many-to-one relationship of the plan, joined from its many side,
  the warning lists the chain. A table joined to the chain any other way, and not on its whole key, is *not judged*.

What it reads: one SELECT in T-SQL or Spark SQL, with base and derived tables, simple CTEs, `INNER`, `LEFT`, `RIGHT`,
`FULL` and `CROSS` joins with `ON`, comma joins, `UNION` and subqueries, `[name]`, `"name"` and `` `name` `` quoting and a
`LIMIT` at the end. A recursive CTE (`WITH RECURSIVE`, or one that reads itself), a CTE with a column list, a `WITH`
inside a CTE, `JOIN ... USING`, `APPLY`, `PIVOT`, `LATERAL VIEW`, a nested join, more than one statement or anything but
a SELECT is answered *could not read*, with the reason and the line, and nothing is judged. A join that matches a
relationship says what the plan says about that join, not that the query answers the question; a join the plan has no
relationship for is not covered by the plan, not judged wrong.

The same check runs on the example queries `create_data_agent` writes: see Agent Guard in
[How do I create a Fabric data agent from my tables?](/docs/answers/how-do-i-create-a-fabric-data-agent-from-my-tables).

### Trace a column back to its source

You have the SQL files and notebooks that build a table, and nobody to ask. Which source columns is `net_sales` made of, and through
which steps? The page `/trace` reads the files and answers for every column of every table and view in them, level by level, with the
expression, the file and the line. You take the mapping with you as an Excel file or as text.{{#IF COLUMN_TRACE_ON}} [Open the page](/trace).{{/IF}}

1. **Open the files.** Drop `.sql` files, `.ipynb` notebooks or a folder from Fabric's Git integration, in any order, or paste SQL.
2. **Pick a table and a column.** The steps go back to the first source: a table that no file in the pile builds.
3. **Read what is not certain.** The list under the mapping names what the page cannot read or settle, why, and what to add.
4. **Download the mapping.** One row for each step of each column, and sheets for the first sources, the order the tables are
   built in, the joins and filters, and what the page cannot read.

The rules are fixed and there is no AI model. A step that the files do not settle is written as *not certain*, and is never filled in.

#### Where the files are read

In your browser tab, by a program that the page downloads. The files, their names and the answer are not sent anywhere and not saved.
The code in them is read as text and never run. A file with a password, a key or a connection string in it is not read, and the value is not repeated.

A value in quotes that looks like an e-mail address, a phone number, an account number or a personal identity number is shown as
*(hidden)*, on the page and in the download. One choice leaves out every text and number that is written in the code.

#### An example, worked by hand

An invented shop. Two silver views give names and types, a gold table adds the sales up, and a report view puts the customer's name on.

```sql
CREATE VIEW silver.orders AS
SELECT h.OrderNo AS order_id,
       h.CustNo  AS customer_id,
       CAST(h.OrderDate AS date) AS order_date
FROM bronze.sales_headers AS h;

CREATE VIEW silver.order_lines AS
SELECT l.OrderNo AS order_id,
       l.ItemNo  AS item_id,
       l.Qty * l.UnitPrice * (1 - l.Discount) AS net_amount
FROM bronze.sales_lines AS l
WHERE l.IsDeleted = 0;

CREATE TABLE gold.customer_year AS
SELECT o.customer_id,
       YEAR(o.order_date)         AS order_year,
       SUM(l.net_amount)          AS net_sales,
       COUNT(DISTINCT o.order_id) AS orders
FROM silver.order_lines AS l
JOIN silver.orders      AS o ON o.order_id = l.order_id
GROUP BY o.customer_id, YEAR(o.order_date);

CREATE VIEW report.top_customers AS
SELECT c.Name AS customer,
       g.order_year,
       g.net_sales,
       g.net_sales / NULLIF(g.orders, 0) AS net_sales_per_order
FROM gold.customer_year AS g
JOIN bronze.customers   AS c ON c.CustNo = g.customer_id;
```

The way back for two columns of the last view:

| Column | Level | From | Kind | Expression |
| --- | --- | --- | --- | --- |
| order_year | 1 | `gold.customer_year.order_year` | copied | `g.order_year` |
| | 2 | `silver.orders.order_date` | calculated | `YEAR(o.order_date)` |
| | 3 | `bronze.sales_headers.OrderDate` | cast | `CAST(h.OrderDate AS date)` |
| net_sales | 1 | `gold.customer_year.net_sales` | copied | `g.net_sales` |
| | 2 | `silver.order_lines.net_amount` | aggregated | `SUM(l.net_amount)` |
| | 3 | `bronze.sales_lines.Qty`, `UnitPrice` and `Discount` | calculated | `l.Qty * l.UnitPrice * (1 - l.Discount)` |

`IsDeleted` is in no column's way back, and it still decides the sum: only lines with `IsDeleted = 0` are counted. That is why joins and
filters are listed apart, with the table they apply to. A rebuild that leaves one out gives other numbers from the same columns.

#### From the mapping to PySpark

The page writes no PySpark. The mapping gives a person the parts, in order: one DataFrame for each row under "the order they are
built", its filters and joins from their list, and one expression for each column. For the example:

```python
# trace example, written by hand from the mapping
from pyspark.sql import functions as F

headers = spark.table("bronze.sales_headers")
orders = headers.select(
    F.col("OrderNo").alias("order_id"),
    F.col("CustNo").alias("customer_id"),
    F.col("OrderDate").cast("date").alias("order_date"),
)

lines = spark.table("bronze.sales_lines").filter(F.col("IsDeleted") == 0)
order_lines = lines.select(
    F.col("OrderNo").alias("order_id"),
    F.col("ItemNo").alias("item_id"),
    (F.col("Qty") * F.col("UnitPrice") * (1 - F.col("Discount"))).alias("net_amount"),
)

customer_year = (
    order_lines.join(orders, "order_id")
    .groupBy("customer_id", F.year("order_date").alias("order_year"))
    .agg(F.sum("net_amount").alias("net_sales"), F.countDistinct("order_id").alias("orders"))
)
customer_year.write.mode("overwrite").saveAsTable("gold.customer_year")

customers = spark.table("bronze.customers")
sales = spark.table("gold.customer_year")
top = sales.join(customers, sales["customer_id"] == customers["CustNo"]).select(
    customers["Name"].alias("customer"),
    sales["order_year"],
    sales["net_sales"],
    (sales["net_sales"] / F.when(sales["orders"] != 0, sales["orders"])).alias("net_sales_per_order"),
)
top.write.mode("overwrite").saveAsTable("report.top_customers")
```

Afterwards, compare the old table and the new one: the number of rows, and the sum of each number column. The mapping says where a column comes from, not that two programs give the same rows.

#### What is read, and what is not

| Read | Listed as not read, or not certain |
| --- | --- |
| **T-SQL and Spark SQL**: `CREATE VIEW`, `CREATE TABLE AS SELECT`, `SELECT INTO`, `INSERT ... SELECT`, `MERGE`, `UPDATE`, and the same inside a stored procedure | SQL that is put together as text and run (`EXEC(@sql)`), and what another procedure does |
| Common table expressions, subqueries, joins, `APPLY`, `UNION`, `CASE`, casts, aggregates and window functions | `SELECT *` from a table whose columns are not in the files: add its `CREATE TABLE`, or paste its columns |
| Temporary tables, in the file or procedure that makes them | A column without its table's name, when more than one table can have it |
| **Notebooks**: `.ipynb` and Fabric's `notebook-content.py`, `%%sql` cells, `spark.sql("...")` with the text written out | SQL text and table names that are known only when the notebook runs |
| **PySpark** in plain chains: `spark.table`, `select`, `withColumn`, `filter`, `join`, `groupBy().agg()`, unions and `saveAsTable` | Functions of your own, loops, pandas and RDDs |

Not read at all: Power BI models and DAX, pipelines, and Dataflow Gen2.

When the files write one table in two ways, `orders` and `dbo.orders`, the page asks if they are the same before it follows the
step. Two files that write the same table have no order between them, so both are shown.

*For operators: the page is behind the setting `KRUSGRAPH_COLUMN_LINEAGE=1` and is off by default.*

### Check the model before you ask Copilot

Copilot and other assistants answer from your semantic model: its tables, links, measures and names. A key that repeats or a
total that counts rows twice is in the model before anyone asks. So check the model first, then write down what it cannot say
by itself.

1. **Check the plan against the rows.** `validate_plan` counts the keys, the links and the totals that a join repeats. A key or
   link that fails comes first.
2. **Read what the model lacks.** `app_readiness` with `semantic_model` lists it: descriptions, a date table, a table without a link.
3. **Draft topics and AI instructions.** `semantic_model_draft` with `topics=true` writes them from the plan, and
   with `validate=true` it counts first.
4. **Answer the open questions.** The draft lists what no table can tell, such as which period to compare with.
5. **Save with Microsoft's tool.** The answer holds the text to paste into Microsoft's context-authoring skill. {{PRODUCT}} writes
   nothing to the model.

In Claude, the plugin has this as one job. Say *"Make my model ready for Copilot"* ([the jobs](/docs/get-started/work-in-claude)).

#### Who can ask AI about a new model

Anyone who can read it, from the start. The setting is on by default, for each model
([Control Copilot access](https://learn.microsoft.com/en-us/power-bi/create-reports/copilot-semantic-models#control-copilot-access-for-semantic-models),
Microsoft, read 1 January 2027).

- **Where.** Copilot in Power BI, Microsoft 365 Copilot Chat and Cowork, Fabric data agents, and Microsoft's remote MCP tools. For
  the last one, [another Microsoft page](https://learn.microsoft.com/en-us/power-bi/developer/mcp/remote-mcp-server-get-started) asks for
  build permission (read 1 January 2027).
- **Models built on top.** They do not take over the choice. Each model has its own setting.
- **Row-level security.** It still applies in Copilot
  ([Microsoft](https://learn.microsoft.com/en-us/fabric/iq/connectors/copilot-power-bi-fabric), read 1 January 2027) and in data agents
  ([Microsoft](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-sharing), read 1 January 2027). People with write
  permission on the model read every row.

To turn it off for one model: open the model's settings in Fabric, then **Explore and AI access**, and turn off *Allow any person
with only read permissions to use AI*. You need write permission on the model. People with write or build permission still reach it.

{{PRODUCT}} can say this in the dry run, before you create the model. It also counts the columns that look like personal data by name.
`verify_build` then reads what the setting says. {{PRODUCT}} never changes the setting.

*For operators: this is behind the setting `KRUSGRAPH_AI_REACH=1` and is off by default.*

#### What a topic is

A topic is a short text about one subject, stored with the semantic model: a title, a summary that says when it applies, keywords
and a body. The assistant picks the topics that fit the question
([Topics for semantic models](https://learn.microsoft.com/en-us/fabric/iq/semantic-models/topics), Microsoft, read 29 December 2026).
Topics are in **preview** at Microsoft.

{{PRODUCT}} drafts up to seven of them, by fixed rules and without an AI model. The subjects are the measure to use, totals that
repeat rows, what one row stands for, currency and unit, what a total includes, which date to use, and fields nobody has
explained. A subject with nothing to say is left out.

- A draft names only tables, columns and measures that are in the drafted model.
- Each line has its source: a rule, a count, the model, or a card for a known system. A line on a link that is not counted says so.
- What the plan cannot know becomes a question for the model's owner, and never a line in the topic.
- Columns that look like personal data are left out, and no value from a row is shown.

#### One drafted topic, from the sample shop

The generator wrote this from the invented shop, after counting its rows.

{{TOPIC_EXAMPLE}}

#### What goes into a topic, and what goes into AI instructions

An assistant chooses topics by how well they fit the question, so a topic can be missing from an answer. A rule for **every**
question therefore belongs in the AI instructions, under **Prep data for AI** in Power BI
([AI instructions](https://learn.microsoft.com/en-us/power-bi/create-reports/copilot-prepare-data-ai-instructions), Microsoft, read
29 December 2026). {{PRODUCT}} drafts the two apart. For the shop, the instructions are:

{{TOPIC_INSTRUCTIONS}}

#### Before you save

- **Do not give report readers the Contributor role to make topics work.** When this page was read, assistants used topics only for
  people with that role or a higher one. Microsoft calls it a known, temporary issue. Row-level security does not
  apply to Contributors, Members and Admins, so a reader with that role can see all rows.
- **Put no secrets or personal data in a topic.** The model's security does not filter the text of a topic.
- **Ask questions with known answers afterwards.** A saved topic does not make an answer right, and it does not show that an
  assistant used it. Microsoft says the same about context for agents
  ([Context for AI agents](https://learn.microsoft.com/en-us/fabric/iq/semantic-models/context-for-ai-agents), read 29 December 2026).

*For operators: the topic drafts are behind the setting `KRUSGRAPH_TOPICS=1` and are off by default. With it on,
`semantic_model_draft` is in the tool listing with `topics`. The command line then has `krusgraph topics`, which prints the drafts as
one file to read.*

### Match records across systems

<!-- figure:golden-record-film -->
Where this is heading: a golden record you can prove. Film: [one customer in a CRM, an ERP and master data](/static/media/krusgraph-golden-record.mp4), 45 seconds. A vision of where {{PRODUCT}} is going. Made with AI. Synthetic data.
<!-- /figure -->

The same customer often sits in several systems: a CRM, an ERP and a master data hub. `match_records` counts how
they line up on a key you name, such as an organisation number, VAT id or e-mail address. It reads two or three tables
(each a source, a schema, a table and its key column or columns), normalises the key by fixed rules and counts on the
rows. It changes nothing.

The rules, one per key column, shown in every answer with the reason it was chosen:

- **N1** trimmed and upper case (the default).
- **N2** N1, then spaces, dashes, dots and slashes removed: organisation numbers, VAT ids, DUNS, GLN. Proposed when the
  column is named as one; another side of the same key takes it too, so `STCD1` beside `org_no` is compared the same way.
- **N3** trimmed and lower case: e-mail addresses.
- **N4** spaces, dashes, brackets, dots, slashes and plus signs removed, and a leading 00 removed: telephone numbers.
  A national number that starts with one 0 stays as it is, because the country code cannot be known by rule.

For each pair of sides, and for all three together, every distinct key falls in one bucket: **matched** (once on each
side), **only in** one side, or **duplicated** (on more than one row of a side, so it cannot be matched safely).
**Conflicts** are matched keys where a compare column you name (`compare: {"name": ..., "country": ...}`) differs after
N1. Each count comes with the SQL that produced it, and a few example keys per bucket; a key that looks like personal
data by name (an e-mail address, a telephone number) is masked unless `show_personal_data=true`. Names and countries are
compared, never returned.

When both sides compare a `name`, keys found on one side only whose name is exactly the same after N1 are listed as
candidates for a person to look at. They are not matched.

Sides in two lakehouses or warehouses of one workspace are counted over one SQL connection with three-part names
(`[lakehouse].[schema].[table]`). Sides in different workspaces, or on a SQL database with its own endpoint, are
refused with a hint: make a OneLake shortcut to the table in one lakehouse and name that lakehouse.

`sample=true` runs it on a synthetic set of the same customers in a CRM, an ERP and an MDM hub, with formatting
differences, a few customers in one system only, two duplicates and two conflicts. The next step it names: decide per
field which source wins.

**What it does not do yet.** No fuzzy matching: keys meet only when their normalised text is equal, and names are never
used to match. No merge: nothing is joined or written. The golden record view, one row per customer with the winning value
per field, comes next. Unit-tested on the synthetic set and the multi-lakehouse fixture (SQLite).

The buckets as sets, with the SQL that counts them and the sample's numbers:
[Matching records across systems](/docs/concepts/mathematics#matching-records-across-systems-match-records).

{{#IF MATCH_RECORDS_OFF}}**Availability.** Not yet switched on in the hosted service; available in a [pilot](/partners) on request.{{/IF}}{{#IF MATCH_RECORDS_ON}}**Availability.** Switched on in the hosted service: `match_records` is in the tool listing. It reads and counts only; nothing is merged or written.{{/IF}}

*For operators: the tool is registered only when the setting `KRUSGRAPH_MATCH_RECORDS=1` is set.*

## Build

What you can build once the plan is reviewed.

### One plan, five Fabric pieces

<!-- figure:docs-film-create-in-fabric -->
In 42 seconds: five Fabric pieces from one plan, each after a dry run and your yes. [Film](/static/media/krusgraph-docs-create-in-fabric.mp4). Made with AI. Synthetic data.
<!-- /figure -->

Everything {{PRODUCT}} creates comes from one plan: the keys and relationships inferred from a source, with the rule behind
each one, checked against the rows when you run the checks, and corrected by you through `keys` and `confirmed`. From that plan:
`create_backend` makes the **API for GraphQL** with nested relationships (a dry run first, as with the others; `plan_drift`
shows what an update would change); `create_views` the **wide T-SQL views** on the SQL analytics endpoint;
`create_semantic_model` the **Power BI semantic model** in Direct Lake mode with the same relationships,
`create_ontology` the **Fabric IQ ontology** with entity types, keys, relationship types and bindings, and
`create_data_agent` the **data agent** with the plan as instructions and examples. Those four answer with a dry run
first. Change the plan once (a confirmed relationship, a key) and every piece is rebuilt from it; `plan_drift` and
`lineage` tell you what a change reaches. The pieces agree with each other because none of them was modelled by hand.

From the same plan, further down the lakehouse: `silver_notebook_draft` writes de-duplicated silver tables with every
reference checked, and `gold_views_draft` the **gold views** on top of them, as materialized lake views (generally
available in Fabric since September 2026) whose data quality rules are the plan's keys and relationships. A model you
already have is checked against the plan with `compare_semantic_model`. And when changes go through Git rather than
straight into the workspace, `export_item_definitions` gives every piece as the files Fabric's Git integration reads.

<!-- figure:docs-film-data-agent -->
**The data agent.** In 48 seconds: a Fabric data agent with the checked plan as its instructions. [Film](/static/media/krusgraph-docs-data-agent.mp4). Made with AI. Synthetic data.
<!-- /figure -->

<!-- figure:docs-film-lineage-and-drift -->
**Before a change: lineage and drift.** In 46 seconds: what builds on a table, and the nightly drift monitor. [Film](/static/media/krusgraph-docs-lineage-and-drift.mp4). Made with AI. Synthetic data.
<!-- /figure -->

### Fabric IQ: the same graph as an ontology

Fabric IQ's **ontology (preview)** item describes a business as entity types with properties and a key, relationship
types between them, and data bindings to tables. That is the information {{PRODUCT}} already infers for a source, with
the rule behind every key and relationship. `ontology_draft` writes the plan in the ontology item's own shape, nothing deployed:

- a **summary** with what needs a hand (keyless tables, composite keys, composite-column relationships);
- a **binding checklist**: entity type → table, key column, property → column, relationship → columns, each with its rule;
- a **Turtle file** the portal's *Import ontology* accepts into an empty ontology item, using the mappings Microsoft documents
  for import (`owl:Class` → entity type, `owl:DatatypeProperty` → property, `owl:ObjectProperty` → relationship type,
  `rdfs:label`, `rdfs:comment`, `skos:altLabel` → display name, description, synonym); bindings are then done in the portal
  following the checklist;
- the **item definition** (generation 2, TMDL parts) that `POST /workspaces/{id}/ontologies` and Git integration take,
  with tables bound DirectLake-style to the source, entities with keys and properties, and the relationships.

Creating the item through the API needs the delegated scope `Item.ReadWrite.All` and Contributor on the workspace,
and the workspace on a Fabric capacity (`POST /workspaces/{id}/ontologies`, `updateDefinition`; Microsoft's REST
specification, read 26 October 2026). `create_ontology` does that with a dry run by default;
without the permission it answers `consent` naming the scope when asked to create. The portal route (Import ontology
with the Turtle file) needs nothing beyond what you already have. Once an ontology exists, Fabric IQ's own pieces take
over: the ontology agent and data agents use it as context, and the built-in graph can be materialised from its entity
and relationship types. Ontology is in preview and its definition format can change; the draft follows the item's own
definition as of 2026, checked against recorded definitions and, through `create_ontology`, against Fabric itself.

**Why not just Fabric IQ / the Fabric ontology?** The ontology (preview) item is where the plan lands. Microsoft Learn
describes three ways to fill one: by hand, generated from an existing Power BI semantic model (which then already carries
the relationships), or with the ontology agent, which "explores the workspace items you point it to", "samples a few rows
per table", drafts entity types, relationships and bindings "grounded in the discovered evidence" and "runs structural and
grounding checks on the draft" ([What is Fabric IQ?](https://learn.microsoft.com/en-us/fabric/iq/overview), [What is
ontology (preview)?](https://learn.microsoft.com/en-us/fabric/iq/ontology/overview), [Use the ontology agent
(preview)](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-agent); read from the documentation's
source repository on 1 November 2026). {{PRODUCT}} creates the ontology item; the evidence step comes before it:
`plan_backend` names the rule behind every key and relationship, `validate_plan` counts duplicate key values, references
with no matching row and the total that doubles against the rows, `suggest_relationships` checks candidates against the
data, and you decide with `keys=` and `confirmed=`; [/check](/check) does the plan and the counting in the browser, with
no account and no capacity. The same reviewed plan then becomes the ontology item (`create_ontology`) and, from one plan,
the API for GraphQL, the semantic model and the notebooks. {{PRODUCT}} does not replace the ontology item, its agent, its
rules or its metrics.

#### What the ontology is for

The ontology is built from the plan you reviewed: its keys and links, as you corrected them, with the counts the
check gave them. Each table becomes an entity type, with its key when the key is one column, each link a
relationship type, and each is bound to the table and columns it came from. People and agents can then use business names (customer, order, product)
for tables whose connections were counted on the rows first. A table without a key, or with a key of two columns or
more, is drafted without a key, and the summary says why; a person decides
([Ontologies](/docs/concepts/ontologies)).

In an assistant, `ontology_draft` gives the ontology as files and creates nothing; `create_ontology` answers with a
dry run and creates the item only with `dry_run=false`. In Krusgraph for Fabric, the item offers the ontology once two
or more keys and one or more links have passed the check
([Next steps with other workloads](/docs/krusgraph-for-fabric/next-steps-with-other-workloads)).

#### The ontology and the data agent

Microsoft documents that Fabric IQ's ontology agent and data agents can use an ontology as context; `create_ontology`
names that as a step after creation. A data agent that `create_data_agent` builds reads the tables; with `ontology="<the
ontology's name>"` it also gets the ontology item as another data source (a Fabric preview; see [Ask from
Copilot](/docs/get-started/ask-from-copilot)). Its instructions use the same business names for the tables as the ontology
draft, and the same checked joins ([How do I create a Fabric data agent from my
tables?](/docs/answers/how-do-i-create-a-fabric-data-agent-from-my-tables)).

#### Ask the ontology over MCP

Microsoft documents that an ontology can act as an MCP server, so an MCP client (Learn's example is Visual Studio Code
in agent mode) can ask it. The address is the workspace id and the ontology's item id in this form:
`https://api.fabric.microsoft.com/v1/mcp/dataPlane/workspaces/<workspace-ID>/items/<ontology-item-ID>/ontologyEndpoint`.
After `create_ontology` has created the item, and in `verify_build`, the **Hand-over** line gives the two ids and the
URL filled in.

As Learn states it: the ontology MCP server is a **preview**; it needs a paid F2 or higher capacity, or a Power BI Premium
per capacity (P1 or higher) with Fabric enabled, and the tenant settings for ontology and Fabric items; "you can't
currently use Service Principal to access the ontology MCP"; and the URL "is subject to change in future releases", so do
not hard-code it. In Microsoft 365 Copilot Chat an ontology answers only through a published agent. The routes by what you
have: [Ask from Copilot](/docs/get-started/ask-from-copilot). Source: [Use Ontology MCP Server
(Preview)](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-mcp-server) (6 November 2026, read on
11 December 2026).

#### Status

- Ontology is a preview item in Fabric, and its definition format can change.
- `create_ontology` is Tried live. It created the ontology `shop_ontology` live on synthetic data on 28 October 2026
  (7 entity types, 5 with a key; 7 relationship types), and again on 2 and 26 November 2026.
- On 29 November 2026, `verify_build` read back `shop_ontology_2` and found it matched its dry run: 7 entity types, 5 with
  a key, 7 relationship types and 14 data bindings.
- Creating the item needs the tenant setting *Users can create Ontology (preview) items*. While it was off, Fabric
  answered `FeatureNotAvailable`.
- On 29 October 2026 the first item was reviewed in the Fabric portal.

### Shared ontology

<!-- figure:shared-ontology-film -->
Film: [one shared Fabric IQ ontology over SAP and Dynamics 365](/static/media/krusgraph-shared-ontology.mp4), 34 seconds. Synthetic example. Voice and music are AI-generated.
<!-- /figure -->

One shared Fabric IQ ontology over SAP and Dynamics 365: customers and products matched by rules, counted on the rows,
accepted by a person, and bound to one conformed gold layer.

This page describes what the code does today, with the numbers from its tests on a synthetic pair of sources.

#### The problem

The same customer exists in SAP as a `KNA1` row and in Dynamics 365 as a Dataverse `account` (or a Business Central
`Customer`); the same product as a `MARA` row and a Dataverse `product` (or an `Item`). An ontology per source gives two
Customer entity types and nothing that says which rows are the same customer. A join on names guesses, and a join on a
typed number misses `13` against `0000000013`.

{{PRODUCT}} plans over both sources as two schemas of one product lakehouse (`schema="sap+d365"`, for example through
schema shortcuts), so both are read on one SQL connection.

#### How the match is found

Fixed rules propose which column of one master holds the other side's key:

- **M0, declared:** the column names the other source and an identifier, such as `new_sapcustomerno`.
- **M1, same official identifier:** a VAT number, organisation number, DUNS or GLN on both sides.
- **M2, counted overlap:** a key-shaped column such as `accountnumber` against SAP's customer or material number.

Names (`NAME1` against `name`) are never a match rule. M0 and M2 compare values after trimming, case folding and
stripping leading zeros; M1 after removing spaces, punctuation and a country prefix. When only SAP has a client column
(`MANDT`), the match runs within the client with the most rows, and the other clients' rows count as only in SAP. The
columns Link to Fabric adds (`Id`, `IsDelete`, `SinkCreatedOn`, `SinkModifiedOn`, `versionnumber`) are never a key, and
GUID lookups ending in `id` are never read as numbers.

Each candidate is counted with counting queries only; no row value reaches the answer. A match holds when at least
95 % of the filled values find the other side; M2 has certainty 0.9 with at least 50 distinct values, 0.6 below that.
The counts give the rows matched, **ambiguous** (the value is held by another row of the same side, or finds more than
one row on the other side), only in SAP and only in Dynamics 365. No rule resolves an ambiguous row. The person accepts
the match on the Decide step; nothing is joined before that.

#### The shared gold

With a match accepted, `create_pipeline` drafts one notebook (`<name>_shared_gold`) and a pipeline with one Notebook
activity and no schedule. The notebook writes Delta tables in the product lakehouse's `gold` schema, in order:
`xref_customer` (one row per source row with its `customer_key`, the rule, `only_in` and `ambiguous`), `dim_customer`,
the transaction tables re-keyed to `customer_key`, then `xref_product` and `dim_product`. Only one-to-one pairs share a
key; an ambiguous row keeps its own. The notebook stops before creating anything if `gold` is a source schema or holds
a table of these names that it did not create. Source tables are only read.

Its last cell counts each match again, prints the counts beside the accepted ones, and fails the run if a source row
has more than one key, an ambiguous row was merged, or a key is more than one row of its dimension.

<!-- figure:shared-gold -->
- SAP (schema `sap`): `KNA1`, `MARA`, `VBAK`, `VBRK`, `LIKP`. Dynamics 365 (schema `d365`): `account`, `product`, `opportunity`, `salesorder`, `invoice`, `incident`.
- `gold`, built by one notebook as Delta tables: `xref_customer` and `dim_customer` (9 rows), `xref_product` and `dim_product` (5 rows), and `fact_sap_sales_order`, `fact_sap_invoice`, `fact_sap_delivery`, `fact_d365_opportunity` re-keyed to `customer_key`. The last cell fails the run if an invariant breaks.
- The ontology: Customer and Product shared on `gold.dim_customer` and `gold.dim_product`; every other entity type from one source.
<!-- /figure -->

#### The ontology

`create_ontology` on the same path drafts one ontology item definition (generation 2, TMDL parts):

- **Shared entity types:** `Customer` on `gold.dim_customer`, keyed on `customer_key`, and `Product` on
  `gold.dim_product`, keyed on `product_key`. Each records both source tables with their keys and the accepted match's
  id, rule and counts.
- **Single-source entity types:** `SapOrder`, `D365Order`, `SapInvoice`, `D365Invoice`, `SapDelivery`,
  `D365Opportunity`, `D365Case`. Orders and invoices exist in both systems, but no rule says that an SAP order and a
  Dynamics 365 order are the same order, so none is guessed. The SAP headers have the composite key `MANDT` + `VBELN`
  and get no key property, with a note to pick one in the portal.
- **Relationships only where the plan proves them:** a re-keyed transaction table points at `Customer` (its plan link to
  the party table plus the accepted match), and single-column links inside one source are kept. Dataverse's filtered
  lookups (`customerid` where `customeridtype` is account), composite links and links into a table now inside a shared
  entity are listed as notes, not written. On the pair, nothing proves a link to `Product`, so none is written.

#### Links between documents (D0, D1)

On a plan over several schemas, {{PRODUCT}} also proposes links between two systems' *documents*: a Salesforce order
and the ERP order it became, an opportunity and its order. Such a link exists only when an integration or a person
wrote one system's number into the other, so the rules read where that number is written:

- **D0, declared:** a column of a document header that names another system and a document, such as
  `Opportunity.M3_Order_No__c` (compared with M3's `OOHEAD.ORNO`) or `Order.SAP_Order__c` (SAP's `VBAK.VBELN`).
- **D1, reference field:** a standard field made for the other party's number: Salesforce `Order.OrderReferenceNumber`
  and `Order.PoNumber` against an ERP order number; M3 `OOHEAD.CUOR` and SAP `VBAK.BSTNK` against a Salesforce order or
  quote number.

Values are compared after trimming, case folding and stripping leading zeros, and counted with counting queries only.
Accept is offered (a bar the owner confirmed in chat on 21 December 2026) when at least 95 % of the distinct values
and of the filled rows find exactly one document, the
column holds at least 10 distinct values, and no target number is on two rows of one company. A reference that finds
two documents (the same number in two companies) is ambiguous: counted and never linked. `plan_backend` and
`validate_plan` list the candidates under `document_links`; the person accepts one in the Krusgraph item's Decide step, and only there (the owner's decision in chat on
21 December 2026; the chat does not accept a document link).

An accepted link is never a relationship of the plan. Create's gold notebook builds it as a bridge table,
`gold.link_<a>_<b>` (for example `gold.link_opportunity_order`), with the keys of both documents and the rule, one row per
pair and each source document at most once. No amount is in the bridge. The semantic model on the gold views reads the
bridge as a table with no measure, related many to one to each document view it links, with the filter one way only, from
the document into the bridge, and never one document to the other, so no total is summed across the link. An ERP order
keyed on company and number (M3's `CONO` + `ORNO`) is one column of the bridge, `to_key`. A side whose document has no
view or no key in the model is listed as not related, with the reason. The model on the source tables leaves the bridge
out. `verify_build` reads each bridge back and counts its checks again. Tested on synthetic rows only.

#### The flow and its safeguards

- Every creating call answers with a dry run first; it changes Fabric only with `dry_run=false`.
- `create_ontology` with `dry_run=false` reads the `gold` schema first. While a bound table or column is missing, it
  answers `not_yet`, lists what is missing and names `create_pipeline` as the step that comes first.
- The pipeline runs only with `run_once` and the `confirm_jobs` code from its dry run, after the person's yes, or when
  someone runs it in Fabric.
- `verify_build` reads the created ontology back and compares entity types, keys, bindings and relationship types with
  the dry run.
- Nothing is deleted. An item of the same name is updated in place: its definition is replaced by the dry run's.

#### Numbers from the synthetic pair

`tests/fixtures/sap_dynamics.py` is the SAP and Dataverse demo tables with a few added rows; every row is made up.

| Match | Rule | Matched | Ambiguous | Only in SAP | Only in Dynamics 365 |
| --- | --- | --- | --- | --- | --- |
| Customer: `account.accountnumber` → `KNA1.KUNNR` | M2 | 3 | 2 | 2 | 1 |
| Product: `product.productnumber` → `MARA.MATNR` | M2 | 2 | 0 | 2 | 1 |

Two accounts carry the same SAP customer number, so both are ambiguous. Two account numbers match as written, five
after normalising. Both matches hold with certainty 0.6 (fewer than 50 distinct values). With both accepted, the gold
SQL run on SQLite gives `dim_customer` 9 rows and `dim_product` 5 rows, and the ontology has 9 entity types and 7
relationship types (`tests/test_on1_shared_ontology.py`, `tests/test_on2_shared_gold.py`).

#### Status

- The shared ontology and its gold notebook are experimental ([test status](#test-status)).
- Fabric IQ's ontology is a preview feature in Fabric, and its definition format can change.
- The ontology's graph is optional. Microsoft Learn: "The graph isn't required, and Fabric doesn't materialize it
  without your input"; a person chooses it in the ontology (Home > Manage > Graph), for the entity types that meet the
  graph's limits, a key among them
  ([Materialize a graph from an ontology](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph),
  page updated 17 November 2026, read 25 December 2026). Learn's
  [overview](https://learn.microsoft.com/en-us/fabric/iq/ontology/overview) says this replaces the earlier picture in
  which every ontology had a built graph. `verify_build` compares the ontology's definition with the dry run and reads
  no graph's content. By default it still reports an ontology with no graph item in the workspace as `differs`, which
  is stricter than Learn; with the operator setting `KRUSGRAPH_ONTOLOGY_HONEST_CHECK=1` that is `not checked` with a
  note that the graph is optional, and a graph item matched on its name alone is `not checked` as well.
- Not built yet: the combined semantic model over this gold (`create_semantic_model` answers `not_yet` on this path),
  Order and Invoice across sources on this path (the document links above are read on a plan over several schemas, and
  name no Dataverse field), filtered lookups as relationships, and Business Central counted on rows (its names
  are recognised in the tests only).

#### The calls, in order

A synthetic example:

```
start(workspace="demo", source="sales_product_lh", schema="sap+d365", step="check")
start(workspace="demo", source="sales_product_lh", schema="sap+d365", step="decide",
      plan={"decisions": [
        {"item": "match:d365.account.accountnumber>sap.KNA1.KUNNR", "review": "accepted"},
        {"item": "match:d365.product.productnumber>sap.MARA.MATNR", "review": "accepted"}]})
create_pipeline(workspace="demo", source="sales_product_lh", schema="sap+d365", name="sales_360_gold", run_once=true)
create_pipeline(..., name="sales_360_gold", dry_run=false, run_once=true, confirm_jobs="<jobs.confirm>")
create_ontology(workspace="demo", source="sales_product_lh", schema="sap+d365", name="sales_360")
create_ontology(..., name="sales_360", dry_run=false)
verify_build(workspace="demo", source="sales_product_lh", schema="sap+d365", items={"ontology": "sales_360"})
```

Check shows the customer match; its one-line summary counts ambiguous rows among those that match, and its evidence
lists them apart. Decide records the person's yes. The `create_pipeline` dry run shows the notebook, the pipeline and
the `jobs.confirm` code; the second call creates both and runs the pipeline once. A `create_ontology` dry run with only
the customer match accepted offers the product match as its next action.

*{{PRODUCT}} is independent and not affiliated with SAP or Microsoft. Dynamics 365, Microsoft Fabric and Fabric IQ are
trademarks of Microsoft.*

### Create a dbt flow

`dbt_schema` with `project=true` writes a dbt project as files, for dbt-fabric 1.12 on dbt-core 1.12 and a Fabric
Warehouse; it creates nothing and runs no dbt. With `check_rows=true` the keys and relationships are counted first,
and the project is built from that checked plan:

- `dbt_project.yml`, `profiles.example.yml` (placeholders and `authentication: CLI`, no secret) and a `README.md` that
  says how to run it (`dbt debug`, `dbt parse`, then `dbt build`, the step that changes the Warehouse).
- `models/sources/`: the source tables with `unique` and `not_null` on single-column keys and `relationships` on
  single-column relationships.
- `models/staging/`: one view per table, columns renamed to snake_case (the README lists the renames), cast to a Fabric
  Warehouse type only where the metadata gives one, and de-duplicated on the key.
- `models/marts/`: a table per fact table, joined only over relationships whose target key was counted unique; the
  others are left out and listed with the reason. A header amount is never in a mart at line grain, and child rows are
  summed to the header before the join.
- `tests/`: a key or a relationship over several columns as a singular test. dbt_utils' `unique_combination_of_columns`
  is not used, so no package is needed. The sources differ on dbt-utils (read 15 December 2026): dbt Labs' page on Fabric
  configurations says it is not supported at this time, and the dbt-fabric README lists dbt_utils 1.4.1 as reviewed, with
  Fabric overrides.

`fixes` takes the ids accepted from `validate_plan(fixes=true)` (see *Fix data issues*) and writes them as staging logic:
the latest row by the accepted column, a row whose reference has no parent left out (a NULL reference is kept), or the
reference set to NULL with `{"id": ..., "choice": "set_null"}`. Moving a header amount stays with the silver notebook. The
SQL of each file is checked to parse as T-SQL and the YAML to load, in unit tests on the shop example and the /check
datasets (tests/test_n156_dbt_flow.py, 8 November 2026).

Whether dbt, PySpark notebooks, T-SQL views or Dataflow Gen2 fits your team, and which draft goes with each, all from
the same checked plan: [the guide in the repository]({{GITHUB}}/blob/main/docs/CHOOSE-DBT-OR-NOTEBOOKS.md).

### Use with Lovable

<!-- figure:docs-film-app-on-onelake -->
In 41 seconds: a Lovable app on your Fabric tables, through an API for GraphQL. [Film](/static/media/krusgraph-docs-app-on-onelake.mp4). Made with AI. Synthetic data.
<!-- /figure -->

Lovable meets {{PRODUCT}} twice. In Lovable's chat, {{PRODUCT}} is a custom MCP connector{{#IF CLIENT_REGISTRATION}} at `{{CONNECT_URL}}`{{/IF}} that plans,
checks and creates the API for GraphQL item. Then Lovable's own
Microsoft Fabric connector reads that item with a service principal, after the introspection and permission steps above
and an app registration in Entra. Step by step: [Use {{PRODUCT}} with Lovable](/lovable). `app_readiness`
says what is still missing on the API; `app_starter` gives the prompt, the queries and a Supabase edge function that
keeps the app's Entra secret on the server side.

A live example: [Shop Desk](https://demo.krusgraph.com), built in Lovable, reads synthetic data in the demo workspace
through a read-only API for GraphQL that `create_backend` made.

When the Fabric capacity of the demo workspace is paused, the demo's pages show a saved copy of the same synthetic
shop data instead, with a banner and tags that say it is a saved copy: the rows `fabric_backend.seed.rows(42)` makes
(10 customers, 3 categories, 8 products, 17 addresses, 60 orders and 134 order lines). The demo's pages show units,
not money. Ask needs the live capacity and gives no answer from the saved copy.

<!-- figure:docs-film-apis-through-mcp -->
**The API from any MCP client.** In 55 seconds: create_backend, describe_backend and query_graphql from an MCP client, on OneLake. [Film](/static/media/krusgraph-docs-apis-through-mcp.mp4). Made with AI. Synthetic data.
<!-- /figure -->

### App access

An app built on the API for GraphQL does not use your {{PRODUCT}} sign-in. It calls the API with its own identity,
usually a Microsoft Entra service principal (the route `app_starter` drafts), and what it can read depends on two
settings in Fabric:

- **Who may call the API.** The app's identity needs *Run Queries and Mutations* on the item (the second manual step
  above), and for a service principal the tenant setting that lets service principals use Fabric APIs.
- **Which identity reads the data.** The API connects to its source either with **single sign-on**, where each caller's
  own identity reads the source and that caller's permissions (row-level security defined on the source included)
  apply, or with **saved credentials**, where one stored identity reads the source for every caller. With saved
  credentials a caller needs only access to the API, so **the app's users can see data they have no permission to read
  themselves.** {{PRODUCT}} does not set this; check it in the item's settings in the Fabric portal before you publish an app.

The API for GraphQL has no row-level security of its own. Restrict rows at the source and use single sign-on, or
expose only views that hold the rows the app may show. `app_readiness` lists what it can read about an API and marks the
permissions as "unknown" with the portal path, because the Fabric API does not return them.

### One source for dashboards, board tools and agents

**Feeding a KPI board, a dashboard or an operations tool straight from ERP exports or Excel files, one tool at a
time?** That works for one board. With several tools, each one holds its own copy of the logic, and the numbers start
to differ. The alternative is to keep the data in one analytics platform, such as Microsoft Fabric, Snowflake or
Databricks, and let each tool read the same checked layer.

Below: why one layer is better, when a direct feed is fine, what {{PRODUCT}} builds in your own Fabric that such tools
can read, how data in Snowflake or Databricks fits in, why this matters for AI agents, and a short example.

#### The pattern: one checked layer, many readers

- **One definition per measure.** "Orders per week" is written once, in a view or a semantic model, and each tool
  reads that. With a feed per tool, each tool has its own filter and its own idea of where a week starts.
- **Keys and relationships checked against the rows.** A join that repeats an order amount on every order line doubles
  a total. In one layer, the keys and links are counted once (duplicates, empty values, references with no matching
  row), and every reader gets the result of that check.
- **History and lineage.** A platform holds the tables over time and can show what builds on what. An export file
  shows one moment, and not where its numbers came from.
- **Access managed in one place.** Who may see which rows is decided on the platform, not again in each tool's own
  user list.
- **Source changes noticed once.** When the ERP system gains, loses or retypes a column (drift), one layer has to
  notice it. With a feed per tool, each feed breaks on its own, or keeps running on a column that changed meaning.
- **No copy of the business logic in each tool.** The tool shows the numbers. It does not compute them its own way.

**When a direct feed is fine.** One small board, one source, one team and a definition nobody else needs: an export or
a direct connection is less to set up and less to look after, and a platform would be more than the job asks for. The
pattern starts to matter when a second tool wants the same number, or when a second source has to be joined in.

**Which platform is a separate choice.** The point is one platform instead of logic scattered across tools. Fabric,
Snowflake and Databricks can each be that platform. {{PRODUCT}} builds in Fabric, so the next section describes Fabric.

#### What {{PRODUCT}} builds that a tool can read

Each piece below is an ordinary Fabric item in your own workspace. All of them come from one plan: the keys and
relationships {{PRODUCT}} proposes by named rules and counts against your rows when you run the check
([Review, check, then create](/docs/explore-and-check/review-check-then-create)). Each is built after a dry run and
your yes ([One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)).

- **Gold views.** One wide view per fact table over the silver tables, as materialized lake views in a `gold` schema
  of the lakehouse, with the plan's keys and relationships as data quality rules. `gold_views_draft` writes them as a
  draft; `create_gold_views` creates the notebook, and the views exist once that notebook has run. The notebook has
  been created live on synthetic data, and the same notebook ran in Fabric as a step of the pipeline.
- **Wide T-SQL views on the SQL analytics endpoint.** `create_views` writes them in a schema you name. Creating them is
  experimental: the dry run has run live, the creation is covered by unit tests.
- **An API for GraphQL** with the relationships nested, from `create_backend`. Updating an existing API in place has run
  live; creating a new item is experimental (one was created live and read back).
- **A Power BI semantic model** in Direct Lake mode with the same relationships, from `create_semantic_model`
  (created live on synthetic data).
- **A data dictionary.** `data_dictionary` writes the tables, columns, keys and relationships with their rules as a
  Markdown document to hand over. It is a draft: it creates nothing in Fabric.
- **Drift monitoring.** `create_drift_monitor` creates a notebook and a pipeline that compare the plan with the last saved
  one and report tables and columns that were added or removed, changed types and changed keys. Both items have been
  created live on synthetic data. You run them in Fabric; the daily schedule is off by default. The notebook installs the
  library at the tag of the server's version. When the repository has no tag for that version yet, give `library_ref` a
  commit of the repository (or `main`).
- **A count of the same record across systems.** `match_records` counts how one customer lines up in two or three
  tables on a key you name. It reads and counts, and merges nothing. It sits behind a switch, and its availability is
  stated on [Match records across systems](/docs/explore-and-check/match-records-across-systems).

An external tool gets this data in one of two ways.

**The tool reads.** Most dashboard and board tools can read at least one of these:

- **SQL**: the lakehouse's SQL analytics endpoint, where the gold views and the wide views are queried with T-SQL.
  Microsoft documents that a materialized lake view is stored as a Delta table in the lakehouse and is queried like
  the lakehouse's other tables
  ([Microsoft Learn](https://learn.microsoft.com/en-us/fabric/data-engineering/materialized-lake-views/overview-materialized-lake-view)).
- **GraphQL**: the API for GraphQL item, over HTTPS. Two steps in the Fabric portal stay manual, and what a caller can
  read depends on how the API connects to its source: [App access](/docs/build-from-a-plan/app-access).
- **Power BI**: the semantic model, for tools that read Power BI models.

The tool reads with an identity you give it, and Fabric decides what that identity may read. {{PRODUCT}} sets no
permissions on the items it builds and creates no security policies.

**Something pushes rows to the tool.** Some tools read nothing and take rows through their own API or a file import.
Then a job has to send the rows: a pipeline or a notebook in Fabric that reads the gold view and calls the tool's API,
or writes the file the tool imports. This part is yours to build and run. {{PRODUCT}} builds no connector to any
third-party tool. The pipeline it creates (`create_pipeline`) runs the silver, gold and check notebooks in order and
stops on a failed check; it sends nothing to another tool. As an MCP tool it neither runs nor schedules that pipeline,
and in Krusgraph for Fabric a pipeline runs or is scheduled only when you tick **Run once** or **Schedule**. A push job
of your own can still start from the same gold view, so the tool is fed from the checked layer and not from a new
export.

#### Data in Snowflake or Databricks

The hosted service and Krusgraph for Fabric read sources through Fabric: a lakehouse, and, as experimental source types,
a warehouse, a SQL database and a mirrored database. They do not connect to Snowflake or Databricks. Data that lives in
one of those reaches {{PRODUCT}} through an item in Fabric, set up once in the Fabric portal by you
([Sources](/docs/concepts/sources)):

- **Snowflake.** Microsoft documents mirroring for Snowflake: the data is replicated into OneLake, and the mirrored
  database gets a SQL analytics endpoint
  ([Mirroring Snowflake, Microsoft Learn](https://learn.microsoft.com/en-us/fabric/mirroring/snowflake)). The same page
  says that granular security set in the Snowflake warehouse has to be configured again in the mirrored database.
- **Azure Databricks (Unity Catalog).** Microsoft documents a mirrored Azure Databricks catalog: the catalog structure
  is mirrored to Fabric, the data stays where it is and is read through shortcuts, and the item gets a SQL analytics
  endpoint ([Mirroring Azure Databricks, Microsoft Learn](https://learn.microsoft.com/en-us/fabric/mirroring/azure-databricks)).
- **OneLake shortcuts.** A table that a lakehouse holds as a shortcut is listed by the lakehouse's SQL analytics
  endpoint like its own tables, so {{PRODUCT}} plans it with them
  ([OneLake shortcuts, Microsoft Learn](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts)).

Microsoft's [mirroring overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview) lists both Snowflake and
Azure Databricks among its sources, neither marked as preview when these pages were read on 9 December 2026. On
{{PRODUCT}}'s side, reading a mirrored database, a Snowflake database item or a mirrored Azure Databricks catalog is
experimental.

If your data and your tools stay in Snowflake or Databricks, the pattern above holds there as well: one checked layer,
many readers. The items {{PRODUCT}} creates are Fabric items, so it does not build that layer in Snowflake or Databricks.
The local server has a Databricks adapter and a Snowflake adapter that only draft ([Databricks (Draft
only)](/docs/build-from-a-plan/databricks-draft-only)).

#### Why this matters for agents

An AI assistant or a data agent answers from what it is given. Given five exports with five column spellings and no
stated keys, it has to guess how they join, and a wrong join gives a wrong number in a confident sentence. Given one
layer with keys, relationships, measures with definitions, a data dictionary and an ontology, it has the joins and the
names written down, each with the rule and the count behind it.

- **The item and the MCP server.** Krusgraph for Fabric, an item in your workspace, and the MCP server for AI assistants use the same
  rules, the same plan and the same checks ([Two ways in, one plan](/docs/get-started/two-ways-in-one-plan)). In an
  assistant, the AI model writes the conversation; the keys, the links and the counts come from the rules.
- **The Fabric data agent.** `create_data_agent` writes the plan into a data agent's instructions and examples: the
  business names, which joins the check counted as safe, and which amounts must not be summed over lines. Columns that
  look like personal data are left out unless you ask for them. Creating it is experimental.
- **The Fabric IQ ontology.** `create_ontology` creates a Fabric IQ ontology (a preview item in Fabric) from the same
  plan: entity types with keys, relationship types and bindings. It has been created live on synthetic data.
  Microsoft documents that data agents can use an ontology as a source; a data agent that {{PRODUCT}} builds is not
  connected to the ontology item, and uses the same business names and the same checked joins
  ([Fabric IQ: the same graph as an ontology](/docs/build-from-a-plan/fabric-iq-the-same-graph-as-an-ontology)).
- **Access applies to the agent as well.** Through the MCP server, every call runs as the signed-in person with that
  person's own Fabric permissions, so an assistant reaches the workspaces and tables that person can reach. For the
  Fabric data agent, Microsoft documents that it reads its sources with the asking user's identity and permissions,
  that it is read-only, and that row-level and column-level security still apply
  ([Fabric data agent, Microsoft Learn](https://learn.microsoft.com/en-us/fabric/data-science/concept-data-agent)).
  The API for GraphQL is the exception to check: it has no row-level security of its own
  ([App access](/docs/build-from-a-plan/app-access)).
- **A dry run before any build.** Every creating tool first answers with what it would create or change. An agent
  that calls one gets the dry run, not a new item.
- **A person's yes before Create.** Nothing is created until a person has seen the dry run and said yes, in the
  assistant or with the Create button in the item. {{PRODUCT}}'s tools delete nothing.

What an assistant is told does leave Fabric: the names, the counts and the rows you ask for pass through the MCP server
to your AI client and its AI provider ([What it accesses](/docs/hosting-and-permissions/what-it-accesses)).

#### A short example: weekly orders on a board

The synthetic shop sample has customers, products, orders and order lines. It has no stores and no returns, so this
example shows weekly orders per customer country. A returns table would be a second fact table with a gold view of its
own, and a store would be one more table the orders point at.

1. **Plan and check.** The plan gives `orders` the key `order_id` and the link from `orders.customer_id` to
   `customers`. `validate_plan` counts both on the rows.
2. **Build the gold view.** `gold_views_draft` drafts `gold.orders`: one row per order, with the customer's country
   joined in as `customers_country`. The dry run of `create_gold_views` shows the notebook; after your yes it is
   created, and the view exists once the notebook has run.
3. **The board reads it.** A board that reads SQL asks the SQL analytics endpoint:

```sql
SELECT customers_country AS country,
       DATEPART(ISO_WEEK, order_date) AS iso_week,
       COUNT(*) AS orders
FROM gold.orders
GROUP BY customers_country, DATEPART(ISO_WEEK, order_date);
```

4. **Or it reads GraphQL.** A board that reads GraphQL asks the API for the orders, for example
   `{ orders(first: 100) { items { order_id order_date customer_id } } }`, and groups them by week itself;
   `describe_backend` gives the exact field names, the relationship to the customer included.
5. **Or rows are pushed.** A board with an import API and no way to read gets the result of the same SQL from a job you
   write and run.

A second board, a report and a data agent can then read the same `gold.orders`. The week boundary and the join to the
customer are written once. This example is a sketch on synthetic data.

#### Status

- Krusgraph for Fabric is in public preview ([Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)).
- Experimental today: creating a data agent, creating a new item for an API for GraphQL, creating the wide T-SQL
  views, and reading a warehouse, a SQL database or a mirrored source. `match_records` is behind a switch.
- {{PRODUCT}} builds no connector to a dashboard or board tool.
- The Microsoft Learn pages cited here were read on 9 December 2026. Fabric changes; Microsoft's pages are the
  reference.

*{{PRODUCT}} is independent and not affiliated with Microsoft, Snowflake or Databricks. Microsoft, Microsoft Fabric,
Fabric IQ, OneLake, Power BI and Excel are trademarks of the Microsoft group of companies. Snowflake and Databricks are
trademarks of their owners.*

### Ossie and Krusgraph

Apache Ossie (incubating) is an open format for describing what data means: which tables there are, what identifies a
row, how the tables link and how a number is calculated. The description is a text file, so one tool can write it and
another can read it. {{PRODUCT}} reads such a file and counts on your rows whether its keys and links hold, and it can write
its own plan as such a file.

<!-- figure:ossie-logo -->
[Apache Ossie (incubating)](https://ossie.apache.org/)
<!-- /figure -->

#### What we have submitted

{{CONCEPT_OSSIE_STATUS}}
{{PRODUCT}} is independent of the Apache Software Foundation.

The team behind {{PRODUCT}} wrote the converter for the Ossie project, under the Apache License 2.0. It is a tool of its own:
it does not need {{PRODUCT}}, a Fabric sign-in or a network connection. This is what it does:

- **It goes both ways.** A Fabric semantic view becomes an Ossie file, and an Ossie file becomes a semantic view, ready to
  upload to a lakehouse.
- **It says what did not fit.** The two formats do not hold the same things. What cannot be carried across is listed with a
  code, the place in the file and the reason.
- **It translates only simple sums and counts.** SUM, AVG, MIN, MAX and COUNT over one table are written in both SQL and DAX.
  A longer formula is not rewritten: it is kept as it is, or left out and listed.
- **It takes a semantic view that is split into several files.** If two of the files give the AI different instructions,
  the first is kept and the other is listed.

The code, the tests and a guide are in [our repository]({{GITHUB}}/tree/main/contrib/ossie-converters/fabric-semantic-view).

#### How it works

<!-- figure:ossie-flow -->
1. **A file comes in.** An Ossie file from another tool, or a Fabric semantic view. The converter turns a semantic view
   into an Ossie file for tools that read only that; {{PRODUCT}} reads both.
2. **It is read as declared, not trusted.** A link in a file is a claim about the data until somebody has looked.
3. **It is counted.** Each key and each link is counted against your rows in Fabric, with your own sign-in.
4. **You get an answer per key and link:** it holds, it does not hold and how many rows say so, or it was not understood
   and why.
5. **The way back.** {{PRODUCT}}'s plan is written as an Ossie file, with the rule and the counts beside each link.
<!-- /figure -->

#### What goes in, and what comes out

| You give | You get |
| --- | --- |
| An Ossie file (YAML or JSON) | for each declared key and link: holds, does not hold or not counted, with the counts; what was not understood, listed with the reason |
| A Fabric semantic view (YAML) | the same |
| Nothing but the tables | the plan as an Ossie file: tables, columns, keys, links and the row count of each fact table |

In an assistant, ask for it in your own words and give the file:

- *"Check this Ossie file against the tables in my lakehouse."* The tool is `validate_plan`, with the file's text as `ossie`.
- *"Give me the plan as an Ossie file."* The tool is `review_plan`, with `ossie=true`. A link you have rejected is left out.

In the {{PRODUCT}} app, an operator can turn on `KRUSGRAPH_APP_OSSIE` (off by default): the card **Check an Ossie file**
under the chat then takes a file or pasted text and gives the plan as a download. Nothing is written to Fabric in any of
these, and the app does not keep the file.

#### A worked example

An invented shop has four tables. Order 12 names customer 9, and there is no customer 9. A Fabric semantic view declares
four links and two metrics. This is the part of it that matters here:

```yaml
{{CONCEPT_OSSIE_VIEW}}
```

The answer: *{{CONCEPT_OSSIE_RESULT}}*

{{CONCEPT_OSSIE_LINKS}}

And for the two metrics:

{{CONCEPT_OSSIE_METRICS}}

The first link is the one to look at. A report that joins orders to customers would show one order with no customer, or
leave it out. The file alone could not say that.

The same link in the plan, written as an Ossie file:

```yaml
{{CONCEPT_OSSIE_FILE}}
```

#### Why the column's type matters when a metric goes from SQL to DAX

SQL and DAX have functions with the same names, and they do not take the same columns. A column that is TRUE or FALSE,
such as *paid*, is the common case: SQL counts it with COUNT, and DAX COUNT does not support it. So the type of the column
decides what is written:

| In SQL | The column | In DAX |
| --- | --- | --- |
| COUNT | numbers, dates or text | [COUNT](https://learn.microsoft.com/en-us/dax/count-function-dax) |
| COUNT | TRUE/FALSE, or a type that is not known | [COUNTA](https://learn.microsoft.com/en-us/dax/counta-function-dax), which counts every value that is not blank |
| MIN, MAX | numbers, dates or text | [MIN](https://learn.microsoft.com/en-us/dax/min-function-dax), [MAX](https://learn.microsoft.com/en-us/dax/max-function-dax) |
| MIN, MAX | TRUE/FALSE | left out and reported: DAX MIN and MAX do not support it |
| SUM, AVG | numbers | SUM, AVERAGE |
| SUM, AVG | anything else | left out and reported: a number is needed |

#### What is not carried over, and why

- **Metrics are looked at, not taken over.** {{PRODUCT}} says whether a metric that is one aggregation of one column can be
  written in DAX. It does not calculate it or build a measure from it. A longer expression is listed as not looked at.
- **Descriptions, labels and instructions for an AI** in a file are not used. The file comes from somebody else, so its text
  is data and never something to act on.
- **A calculated field carries no key or link.** Only a field that is one column can be counted.
- **From the plan, only row counts are written as metrics.** A sum can count a header's amount once per line, and that
  decision is made level by level in the [semantic model](/docs/items/power-bi-semantic-model-direct-lake).
- **Columns that look like personal data** are left out of the file and named in the answer.
- **A Fabric semantic view has one column on each side of a link.** An Ossie file can hold a link on several columns; a
  semantic view cannot ([Learn](https://learn.microsoft.com/en-us/fabric/fundamentals/semantic-views-yaml-reference)).
- **The YAML is read by a strict reader:** at most 512 KB, and no anchors, tags or several documents in one file. Anything
  else is refused with its line, never guessed at.

#### Which version

{{PRODUCT}} writes version 0.3.0.dev0, **an unreleased draft**: the format can change before it is released, and the file
says which version it follows. It reads 0.3.0.dev0, the older 0.1.x, and 0.2.0.dev0, which Fabric's semantic views use.

The details, field by field: [OSSIE.md]({{GITHUB}}/blob/main/docs/OSSIE.md). The draft in the other direction, from the plan
to Fabric: [Semantic view YAML](/docs/items/semantic-view-yaml-draft-preview).

*Apache, Apache Ossie, Ossie and the Ossie logo are either registered trademarks or trademarks of the Apache Software
Foundation in the United States and/or other countries. {{PRODUCT}} is independent of the Apache Software
Foundation, which does not endorse it. It is not affiliated with Microsoft.*

### Databricks (Draft only)

The same engine reads Databricks too, in the local server only (`KRUSGRAPH_PLATFORM=databricks`): a Unity Catalog schema
through its `information_schema`, where declared primary and foreign keys count as K0 and R0 and column tags feed the
personal-data rules; the checks run as counting queries on a SQL warehouse. From the same plan it drafts informational
constraints (with `RELY` only where the counts hold), views, a Lakeflow pipeline whose expectations are the plan's keys
and relationships, metric views and a bundle. **Draft only.** The hosted service at {{DOMAIN}} reads Fabric only. Set-up
and the documentation each draft rests on: [Databricks in the
repository](https://github.com/Krusmaster/fabric-backend/blob/main/docs/DATABRICKS.md). Databricks' own managed MCP
servers (Genie, Databricks SQL, Unity Catalog functions) answer questions and run SQL; {{PRODUCT}} is the part that works
out how the tables relate. {{PRODUCT}} is not affiliated with Databricks.

### Two steps stay manual

Fabric has no API for these yet, and the connector tells you when they are needed:

1. **Introspection** on the GraphQL item (item → Settings → Introspection) — needed by tools such as Lovable that read the schema.
2. **Permissions** on the item for other apps or service principals that should query it.

### Measure Killer and Krusgraph

**Building a Power BI model on your Fabric tables, and keeping it lean as reports pile up?** Two separate tools help at
two different moments. Krusgraph helps before the model exists: it works out how your tables relate and builds the
model from a checked plan. Measure Killer helps afterwards: it shows what in your models and reports is used.

Below: what each tool does, how they fit together, where they overlap, and what is not there today.

<!-- figure:mk-film -->
Film: [Measure Killer and Krusgraph](/static/media/krusgraph-measure-killer.mp4), about two and a half minutes, with drawn
screens. Made with AI. Synthetic data.
<!-- /figure -->

#### What Measure Killer is

Measure Killer is a tool for Power BI made by Brunner BI. It scans semantic models and their reports and marks which
measures and columns are used and which are not, so that what nobody uses can be found and, if you choose, removed. It
also follows lineage for a column from its data source, through Power Query and the semantic model, to the report
visuals that use it.

Described from Brunner BI's public pages as of 30 November 2026:
[measurekiller.com](https://measurekiller.com/),
[Features](https://measurekiller.com/features),
[Find unused measures and columns](https://measurekiller.com/docs/how-tos/find-unused-measures-and-columns) and
[Data lineage](https://measurekiller.com/docs/how-tos/data-lineage). The lineage sentence was brought up to date on
7 December 2026 from the release notes of Measure Killer 3.0.1 (4 November 2026) and 3.0.3 (4 December 2026). What each
edition includes is on Brunner BI's site.

#### What Krusgraph does

Krusgraph works out how the tables in Microsoft Fabric relate, using fixed rules, and shows the rule behind every key and
link it proposes ([How relationships are inferred](/docs/concepts/how-relationships-are-inferred)). Then:

- **It counts every key and link against the rows.** A key that is not unique, or a link with rows that match nothing,
  shows with its count before a report is built on it
  ([Review, check, then create](/docs/explore-and-check/review-check-then-create)).
- **It flags totals that would count twice** when a header is joined to its lines
  ([Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled)).
- **It builds the items you approve:** a semantic model, a Power BI report, views, a Fabric IQ ontology and more, each
  after a dry run, and nothing is created until you say yes
  ([One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)).

#### The gap Krusgraph fills

Measure Killer starts from a model that already exists. The step before it is working out how the tables relate, and
that step is easy to get quietly wrong.

A real example: an order table and its order lines. Freight is stored on the order. Join the two, and an order with
three lines shows its freight three times. Nothing breaks. The report just says freight has tripled, and someone
finds out in the Monday meeting.

Krusgraph does that step before the model exists. It proposes the keys and links, counts them on your rows, and tells
you that the freight total would count three times, before a report is built on it. Then you decide.

What you get from using both:

- **A model built on keys and links that were counted, not guessed.**
- **A model you can still explain six months later.** Each key and link keeps the rule behind it, its count, and
  whether you accepted it.
- **A model that does not fill up with measures nobody remembers.** As reports pile up, Measure Killer shows which
  measures and columns are still used.

They barely overlap. Krusgraph has no idea which measures your reports use, and Measure Killer does not propose keys or
count links against the rows.

#### The business flow

Who does what, from a KPI to a model that still adds up and stays lean months later.

<!-- figure:mk-business-flow -->
Four lanes: the business, Krusgraph on OneLake, Microsoft Fabric and Measure Killer. Seven steps:

1. **Need.** A KPI for the Monday meeting: freight per order and month.
2. **Check before the model.** Krusgraph counts the keys and links on the rows and flags that freight, stored on the
   order, would count three times if joined to the order lines.
3. **Decision.** The owner reads the dry run and says yes: freight at order level.
4. **Build.** A semantic model and a first report, built from the plan. Created live in Fabric on synthetic data.
5. **Use.** Reports pile up, and a measure gets added for every new question.
6. **Clean up.** Measure Killer shows which measures and columns are still used, as its own documentation describes.
7. **Explain later.** Each key and link keeps its rule, its count and who said yes, so the model can still be
   explained. The next KPI starts the next round.

Krusgraph does not connect to Measure Killer: one works before the model, the other after it.
<!-- /figure -->

#### How they fit together

<!-- figure:build-audit-flow -->
1. Your Fabric tables, the source: tables in a lakehouse, warehouse or SQL database in your tenant.
2. Krusgraph, before the model: it proposes keys and links by rule, counts them on your rows, flags totals that would
   count twice and shows a dry run. Its lineage runs from source table to Fabric item.
3. The semantic model and a first Power BI report, built from the plan you approved after your yes. Created live in
   Fabric on synthetic data.
4. Your reports grow: your team adds reports and measures in Power BI over time, and some stop being used.
5. Measure Killer by Brunner BI, after the model: it scans semantic models and their reports and marks which measures
   and columns are used. Its lineage runs from column to report visual.

The gap Krusgraph fills is the step from tables to a model. Together: a model that starts from checked keys and links
and stays lean as reports grow. The two tools do not exchange anything today.
<!-- /figure -->

- **Before the model: Krusgraph.** It helps build the model from the tables: keys and links proposed by rule, counted
  against the rows, then the semantic model and a first report from the plan you approved.
- **After the model: Measure Killer.** As reports and measures multiply, it helps keep models and reports lean and
  shows what is used and what is not.

The natural order is to build and check with Krusgraph, then clean up and audit with Measure Killer.

**Where they overlap.** Both tools show lineage, and both start at the source tables. Krusgraph shows which Fabric items
build on a source table; it does not follow a column down to report visuals. Measure Killer follows a column from its
data source, through Power Query and the semantic model, to the visuals that use it; its release notes name sources
such as Fabric lakehouses, warehouses and SQL databases among them.

**Not integrated today.** The two tools do not exchange anything. A person runs one, then the other.

**Ideas we would like to explore.** These are ideas, not features of either tool: reading Measure Killer's own export of
unused measures and columns, so that the next build from Krusgraph's plan leaves them out after a dry run that names
each one; and joining Krusgraph's lineage from source table to Fabric item with Measure Killer's lineage from column to
visual, to show which report pages a change to a source table would reach.

#### Status

- Krusgraph for Fabric is in public preview. The name Krusgraph.Modeler is registered with Microsoft; it is published
  to an organisation's tenant on request ([Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)).
- Krusgraph's semantic models and reports have been created live in Fabric on synthetic data.
- The Measure Killer facts on this page were checked against Brunner BI's public pages as of 30 November 2026, and the
  lineage sentences against its release notes up to version 3.0.3 (4 December 2026). Its features and editions change;
  Brunner BI's site is the reference.

*Krusgraph is independent and not affiliated with, endorsed by or sponsored by Brunner BI or Microsoft. Measure Killer
is a product of Brunner BI. Microsoft, Microsoft Fabric, Fabric IQ and Power BI are trademarks of the Microsoft group of
companies. Measure Killer is a trademark of its owner.*

## Choosing what to build

{{PRODUCT}} turns one checked plan (the keys and relationships of a source, each with its rule and, after
`validate_plan`, its counts) into several things. None of them is right for everyone, and for most of them the same need
can be met another way, inside Fabric or outside it. This part has one page per thing {{PRODUCT}} builds or drafts, all
with the same six sections, so that two of them can be compared line by line: what it is, the need it fills, pros and
cons, technology-neutral alternatives, capacity and operations, and how to build, check and remove it.

**The plan is the neutral part.** The items are ways to deliver it. A plan that says "an order line points at one
product, counted, no orphans" is equally true for an API, a semantic model, a dbt test and a view on another platform.
So the question on every page is not "should we use {{PRODUCT}}" but "which delivery does this need call for", and the
answer may be something {{PRODUCT}} only drafts, or does not write at all.

How these pages were written: what {{PRODUCT}} does is read from the code, and each page names the file and function.
What Fabric does is read from Microsoft Learn on 24 December 2026, with the page linked where it is used; a feature
Learn marks as preview is marked preview here with that date. Other platforms are named as alternatives with a link to
their own documentation and nothing is claimed about how well they do it. How the keys and relationships themselves are
worked out is on [How relationships are inferred](/docs/concepts/how-relationships-are-inferred) and
[How {{PRODUCT}} uses graph theory](/docs/concepts/how-krusgraph-uses-graph-theory), with the formulas on
[The mathematics](/docs/concepts/mathematics), and is not repeated here.

**Before any of them:** for some sources and needs nothing here has to be built, and something you already have is
enough. Those cases are on [When you do not need {{PRODUCT}}](/docs/concepts/when-you-do-not-need-krusgraph).

**Need by need**

| The need | What {{PRODUCT}} builds | The same need met another way |
| --- | --- | --- |
| An app or an agent reads rows with their related rows | [API for GraphQL](/docs/items/api-for-graphql) | a REST API you write; the SQL endpoint directly; [T-SQL views](/docs/items/t-sql-views) read over SQL |
| People slice figures in Power BI or Excel | [Power BI semantic model](/docs/items/power-bi-semantic-model-direct-lake) | [semantic view YAML](/docs/items/semantic-view-yaml-draft-preview); a model built by hand; a metric layer on another platform |
| A first page of figures to look at | [Power BI report](/docs/items/power-bi-report) | a report built by hand in Power BI; a notebook; another BI tool on the views |
| One shared vocabulary for agents and teams | [Fabric IQ ontology](/docs/items/fabric-iq-ontology-preview) | an ontology generated from a semantic model in Fabric; an OWL file kept in your own tools; the data dictionary |
| Analysts query joined tables in SQL | [T-SQL views](/docs/items/t-sql-views) | dbt models; views on another warehouse; the gold views |
| Clean tables: one row per key, no broken references | [Silver notebook](/docs/items/silver-notebook) | dbt staging models and tests; a Dataflow; constraints and expectations on another platform |
| Wide tables for reporting, kept in the lakehouse | [Gold views](/docs/items/gold-views) | dbt marts; T-SQL views; tables written by your own notebooks |
| Silver, gold and a check run in order | [Pipeline](/docs/items/pipeline) | a dbt job; your own orchestrator; running the notebooks by hand |
| Business users ask questions in plain language | [Data agent](/docs/items/data-agent) | a report; an agent of your own on the API for GraphQL; an agent on another platform |
| Know when the source's structure changed | [Drift monitor](/docs/items/drift-monitor) | `plan_drift` when you ask; dbt tests in CI; a schema check of your own |
| Others find the data and know what it is | [Published catalog entry](/docs/items/published-catalog-entry) | descriptions written by hand; a catalog you already run; the data dictionary in a wiki |
| Tests and models in a dbt repository | [dbt sources and project](/docs/items/dbt-sources-and-project-draft) | the silver and gold notebooks; hand-written dbt |
| A model defined as an open YAML file | [Semantic view YAML](/docs/items/semantic-view-yaml-draft-preview) | the semantic model; Ossie YAML for other tools |
| Changes go through Git and review | [Git export](/docs/items/git-export-of-the-item-definitions-draft) | the creating tools directly; Fabric's own Git sync of items already built |
| A record of what was decided and counted | [Review file and data dictionary](/docs/items/review-file-and-data-dictionary-draft) | your own design document; a data contract |

**A short decision path**

1. **Who consumes it?** Code and agents: the API for GraphQL. People in Power BI or Excel: the semantic model. People who
   write SQL: views. People who ask in plain language: the data agent, and only after the first three questions below.
2. **Is the plan checked?** Run `validate_plan` first. A build on keys that were never counted repeats their faults in
   every item; the dry runs say so (a gate) and name the step that comes first.
3. **Does the source need cleaning?** Duplicate keys or references without a parent: silver first, then build on silver.
   If the source is already clean, a silver layer is one more thing to run and keep.
4. **Where do your people work?** A team that keeps SQL in Git and runs tests in CI is better served by the dbt draft
   than by notebooks. A team that lives in the Fabric portal is better served by the items. Both come from one plan,
   so this choice can be changed later.
5. **Is the feature in preview?** The ontology and the semantic view are preview in Fabric (Learn, read 24 December
   2026). Build them to learn and to prepare, and keep the semantic model or the views as the thing people depend on.
6. **Who will keep it?** Every item on these pages needs an owner after the build. If nobody will, prefer the draft that
   lives in a repository (dbt, Git export, review file) to an item nobody watches.

**Which outputs have a page, and why**

Every item a creating tool makes in Fabric has a page, eleven in all. Of the drafts, four have a page because they are a
delivery of their own, with a need and alternatives of their own: the dbt files, the semantic view YAML, the Git export
and the hand-over documents (`review_plan` and `data_dictionary`, on one page because both are documents for people and
answer the same need). The other drafts (`semantic_model_draft`, `ontology_draft`, `silver_notebook_draft`,
`gold_views_draft`, `drift_monitor_draft`) are the same definition as their creating tool's dry run and are covered on
that item's page. Tools that read and answer (`join_path`, `lineage`, `plan_drift`, `analyze_schema`) build nothing and
have no page here; they are in the [tool reference](/docs/reference/tools).

**What is the same for every item**

- A creating tool answers with a dry run and changes Fabric with `dry_run=false`, as the signed-in person, with that
  person's rights. No tool deletes an item, a view or a table. Removing something is done by a person in Fabric.
- Each permission the hosted app holds, and which tool uses it, is on
  [What it accesses](/docs/hosting-and-permissions/what-it-accesses). A tool whose permission is missing answers kind
  `consent` and names it; its dry run still answers.
- `verify_build` reads a built semantic model, report, ontology, API for GraphQL or pipeline back and compares it with
  its dry run, by rules. The other items are not read back by it; each page says what to do instead.
- No page here makes a claim about time or money. What an item uses of your Fabric capacity depends on your data and
  your use; where Learn gives a limit, the limit is quoted with its page.

### API for GraphQL

#### What it is

One Fabric API for GraphQL item over a source's tables. Each table is a type, each column a field, and each relationship
of the plan is a nested field in both directions (an order's customer, a customer's orders), so one query returns rows
with their related rows. `create_backend` builds the definition in `fabric_backend/graphql.py` (`definition`) from the
plan's tables, keys and relationships, and `fabric_backend/deploy.py` (`deploy`) sends it. It never deletes an item,
never writes rows, and gives a read-only API unless you ask for `writable=true`. It does not run `validate_plan` for you.

#### The need it fills

- **Who:** an app developer, or someone building an agent or a low-code app, who needs data over HTTP with one sign-in.
- **Typical jobs:** a screen that shows an order with its lines and customer; an agent tool that looks one record up;
  a front end built in an app builder that reads a schema.
- **Signs you need it:** the consumer is code; it wants a few records with their relations, not a whole table;
  the people calling it should use their own Fabric permissions.
- **Signs you do not:** the consumer is a person in Power BI (build the semantic model); you need totals over millions
  of rows (a model or SQL is the better tool); you need to load whole tables somewhere else (use the SQL endpoint, a
  pipeline or OneLake directly).

#### Pros and cons

- **For:** the relationships are in the schema, so the caller does not write joins and cannot join wrongly; one item
  serves several apps; the item is in Fabric's Git integration ([Learn](https://learn.microsoft.com/fabric/cicd/git-integration/intro-to-git-integration), read 24 December 2026).
- **Against, Fabric's limits** ([Learn](https://learn.microsoft.com/fabric/data-engineering/api-graphql-limits), read 24 December 2026): a lakehouse or mirrored
  database is read through its SQL analytics endpoint and cannot be written through the API; a page holds 100 items by
  default, pagination reaches at most 100,000 items, a response is at most 64 MB, a request ends after 100 seconds,
  a query nests at most 10 levels, and one item holds at most 1,000 objects.
- **Against, {{PRODUCT}}'s limits:** every column of the endpoint is mapped, technical columns included; a relationship
  the definition cannot carry is listed in `skipped_relationships` instead of guessed; two
  steps stay manual in the portal ([Two steps stay manual](/docs/build-from-a-plan/two-steps-stay-manual)); an update
  replaces the definition, so types added by hand to the same item leave it.
- **Against, in general:** GraphQL is one more interface to explain to a team that already knows SQL or REST.

#### Technology-neutral alternatives

- **The SQL endpoint with views.** Better when the consumers already speak SQL or use a BI tool. The plan feeds it
  through `create_views` and `join_path`.
- **A REST API you write yourself**, in any host. Better when you need your own business logic, caching or a contract
  you control field by field. The plan feeds it as documentation: `data_dictionary` for the tables and `join_path` for
  the joins your code should make.
- **A semantic model** when the callers want measures, not rows.
- **Another platform's own API or sharing feature** when the data lives there. The plan's keys and relationships carry
  over as a dbt sources file (`dbt_schema`) or, in the local server, as drafts for Databricks and Snowflake
  ([Platforms in the repository]({{GITHUB}}/blob/main/docs/PLATFORMS.md)); {{PRODUCT}} builds no API there.

#### Capacity and operations

- **Uses:** the item lives in a workspace on a Fabric capacity, and each query runs against the source with the
  caller's own permissions.
- **Permissions:** `GraphQLApi.ReadWrite.All` to create or update the item, `GraphQLApi.Execute.All` for `query_graphql`;
  Contributor on the workspace.
- **Who maintains it:** whoever owns the apps that call it. A field an app reads is a contract.
- **On a schema change:** `plan_drift` compares today's plan with the item: new tables and columns, mapped columns the
  source no longer has, relationships the plan no longer supports. A re-run of `create_backend` updates in place, keeps
  the field names of unchanged relationships, and writes nothing when the update would drop relationships the API has
  (kind `would_remove`). The drift monitor does the same comparison every night for a lakehouse.

#### Build, check, remove

- **Build:** `plan_backend`, `validate_plan`, then `create_backend` (a dry run), then `create_backend` with `dry_run=false`.
- **Check:** `verify_build` with `items={"api": "<name>"}` reads the types, fields and relationships back;
  `describe_backend` lists the exact field names; `app_readiness` checks what an app needs.
- **Remove:** {{PRODUCT}}'s tools never delete. Delete the item in the Fabric portal, after checking with `lineage` and your
  app owners that nothing calls it.

### Power BI semantic model (Direct Lake)

#### What it is

One Power BI semantic model in Direct Lake mode: a table per source table, the plan's relationships with their
cardinality and filter direction, a calendar table, and suggested measures (counts, and sums of
amount and quantity columns). `create_semantic_model` writes the TMDL in `fabric_backend/semantic_model.py` (`draft`),
the same text `semantic_model_draft` returns. It never refreshes a model unless you pass `refresh=true`, never adds a
row-level security role you did not pass in `roles`, and never deletes an item.

#### The need it fills

- **Who:** BI developers and analysts; through them, everyone who reads a report or connects Excel.
- **Typical jobs:** the same total in every report; a new report without rebuilding relationships; a model an agent or
  Copilot can read.
- **Signs you need it:** people ask for figures by month, product or customer; several reports should agree; the data
  is in Delta tables in OneLake.
- **Signs you do not:** the consumer is an app (the API); there is one report and it will stay one (the model is still
  needed, but a hand-built one may do); your organisation's BI tool is not Power BI (see the alternatives).

#### Pros and cons

- **For:** Direct Lake reads the Delta tables without a copy of the data in the model, and its refresh copies
  metadata, not the data ([Learn](https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview), read 24 December 2026); the relationships are
  the counted ones, so a filter flows the way the data supports; a relationship the model cannot express is listed
  with the reason instead of written.
- **Against, Fabric's limits** (the same page): Direct Lake needs a Fabric capacity licence and has guardrails per
  capacity size (rows per table, model size); {{PRODUCT}} writes Direct Lake on SQL, which falls back to DirectQuery
  when a table is a SQL view or the warehouse uses SQL-based granular access control; calculated columns on Direct Lake
  tables are not supported in that mode. Learn recommends Direct Lake on OneLake for new models; the draft's
  README names the change.
- **Against, {{PRODUCT}}'s limits:** the measures are suggestions by rule, not your business definitions, and need a
  person's review; an update replaces the definition, so tables, relationships and measures added outside the plan
  leave the model. Measures written by hand in that model are lost at the next update from the plan.
- **Against, in general:** a semantic model ties the definitions to Power BI's engine and DAX.

#### Technology-neutral alternatives

- **A model built by hand in Power BI** when the model is small or the definitions are mostly business logic the plan
  cannot know. `compare_semantic_model` checks it against the plan; `semantic_model_draft` gives a starting file.
- **Import mode** when the data is small, or needs transformations Direct Lake does not allow. The draft is a
  starting point; the storage mode is changed by hand.
- **A semantic view** (preview) when you want the definition as open YAML in the lakehouse:
  [Semantic view YAML](/docs/items/semantic-view-yaml-draft-preview).
- **A metric layer on another platform** when the data and the BI tool live there, such as [metric views in
  Databricks](https://docs.databricks.com/aws/en/uc-semantics/metric-views) or [semantic views in
  Snowflake](https://docs.snowflake.com/en/user-guide/views-semantic/overview). The plan can be exported as drafts for
  both in the local server (`databricks_metric_view_draft`, `snowflake_semantic_view_draft`; Draft only) and as Apache
  Ossie YAML ([Ossie and Krusgraph](/docs/build-from-a-plan/ossie-and-krusgraph)).
- **Plain SQL views** with the aggregations written out, when a handful of fixed figures is all that is needed.

#### Capacity and operations

- **Uses:** a Fabric capacity; memory when queried, within the guardrails of the capacity size (Learn, above).
- **Permissions:** `Item.ReadWrite.All` to create or update; Contributor on the workspace. `verify_build` reads the
  refresh history and runs its figure queries with `Dataset.Read.All` (Power BI Service); without it those lines say
  not checked.
- **Who maintains it:** a BI owner. Measures are business definitions and change with the business.
- **On a schema change:** a column the model names and the source lost shows as a difference in `verify_build` and in
  the drift monitor's summary of what a change reaches. A re-run of `create_semantic_model` rewrites the model from
  today's plan. With the operator switch `KRUSGRAPH_DLK1` on, the dry run and `verify_build` also say whether the
  model still runs in Direct Lake.

#### Build, check, remove

- **Build:** `validate_plan`, then `create_semantic_model` (a dry run; it lists the relationships left out and why, and
  the role candidates), then with `dry_run=false`.
- **Check:** `verify_build` with `items={"semantic_model": "<name>"}`: tables, columns, relationships and measures
  read back, the figures recounted from the rows, doubled totals flagged.
- **Remove:** delete the semantic model in the portal. Reports bound to it stop working, so run `lineage` first.

### Power BI report

#### What it is

One Power BI report bound to an existing semantic model, with one page: up to four cards, a column chart by month, a
bar chart by a dimension and a table, built from the model's own measures and columns in
`fabric_backend/report.py` (`visuals`), or one blank page with `empty_page=true`. `create_report` adds one item. It
never updates a report: when one of that name exists it answers kind `already_exists` and leaves it as it is.

#### The need it fills

- **Who:** an analyst or a project lead who wants to see that the model answers sensible numbers, and a starting page.
- **Typical jobs:** a first look after the model is built; a page whose cards `verify_build` can recount from the rows.
- **Signs you need it:** the model is new and nobody has looked at its figures yet.
- **Signs you do not:** you have report designers and a house style (start from the blank page or skip this);
  you need a report people will use every day (that one is designed with them, by a person).

#### Pros and cons

- **For:** each visual draws a measure by a column that the model's relationships reach, so a header amount is not
  repeated per line by the layout; the cards are the ones `verify_build` recounts; the report is in the PBIR format,
  the default report format, readable as files ([Learn](https://learn.microsoft.com/power-bi/developer/projects/projects-report), read 24 December 2026).
- **Against, {{PRODUCT}}'s limits:** one page and one fixed layout; at most four cards; no theme, no drill-through, no
  bookmarks; it is created once and never updated, so a changed model does not change the report.
- **Against, in general:** a generated page shows that numbers exist, not that they are the numbers the business
  wants. A report nobody asked for is clutter in a workspace.
- **Fabric's limits** are far from what one page reaches (1,000 pages per report and 1,000 visuals per page, same page).

#### Technology-neutral alternatives

- **A report built by hand** in Power BI Desktop or the service: better for anything people will keep.
- **Excel or another BI tool** connected to the semantic model or to the SQL views, when that is where people work.
- **A notebook** with a few queries and charts, for an analyst's one-off look. `analysis_notebook_draft` drafts one.
- **No report at all:** `verify_build` on the model recounts the measures without a report.

#### Capacity and operations

- **Uses:** the report itself holds no data; each view of it queries the semantic model on its capacity.
- **Permissions:** `Item.ReadWrite.All` to create the report and to read the model's definition; Contributor.
- **Who maintains it:** whoever takes it over. {{PRODUCT}} does not touch it again.
- **On a schema change:** the report follows its model. A measure or column the model lost shows as a broken visual
  in Power BI, and `verify_build` reports the difference between the report's fields and the model.

#### Build, check, remove

- **Build:** `create_report` with the model's name (a dry run lists the visuals and their fields), then `dry_run=false`.
- **Check:** `verify_build` with `items={"report": "<name>"}`: the model it is bound to, the visuals, and each card's
  number recounted from the rows.
- **Remove:** delete the report in the portal. Nothing else depends on it.

### Fabric IQ ontology (preview)

#### What it is

One Fabric IQ ontology item, **in preview** in Fabric ([Learn](https://learn.microsoft.com/fabric/iq/ontology/overview), read 24 December 2026):
an entity type per table with its key and properties, a relationship type per relationship of the plan, and bindings
from each entity type to its table. `create_ontology` writes the definition in `fabric_backend/ontology.py`
(`ontology_parts`); `ontology_draft` gives the same as a file, a binding checklist and an OWL file in Turtle. It never
deletes an item and never loads data into the ontology.

#### The need it fills

- **Who:** data architects and the people who build agents; later, every team that should mean the same thing by
  "customer".
- **Typical jobs:** an agent that answers in business terms; one vocabulary across several sources;
  a description of the business that is not tied to one report.
- **Signs you need it:** several agents or teams define the same concepts differently; you are evaluating Fabric IQ.
- **Signs you do not:** you have one source and one report; you need something to depend on in production today
  (it is a preview); nobody will own the vocabulary.

#### Pros and cons

- **For:** the plan already holds what an ontology asks for, with the rule behind each key and relationship; the
  ontology binds to data where it lies and is not a second store (Learn: it "isn't itself a general-purpose data-query
  engine"); the item is in Fabric's Git integration, as preview
  ([Learn](https://learn.microsoft.com/fabric/cicd/git-integration/intro-to-git-integration), read 24 December 2026).
- **Against, Fabric's side:** preview, so the item, its format and its limits can change; the tenant has to enable the
  ontology settings first; Learn describes a newer ontology experience next to an older one, so check which one your
  tenant shows.
- **Against, {{PRODUCT}}'s limits:** an entity key must be a string or an integer; keyless tables, keys on several
  columns and relationships on several columns need a hand and are listed in the summary; an update replaces the
  definition, so entity types added outside the plan leave it; table names become entity names, and business names
  need a person ([Shared ontology](/docs/build-from-a-plan/shared-ontology) covers one vocabulary over several sources).
- **Against, in general:** an ontology nobody consumes is documentation with extra steps.

#### Technology-neutral alternatives

- **An ontology generated from a semantic model**, which Fabric offers itself (Learn, same page): better when the
  model already carries your business names and measures.
- **An OWL file in your own tools.** `ontology_draft` writes Turtle, and the library RDF/XML; better when the
  vocabulary must live outside one platform.
- **The semantic model alone** when the consumers are reports and Copilot in Power BI.
- **A data dictionary or a data contract** when the need is a shared written definition, not a machine-read one:
  `data_dictionary`, and the ODCS contract ([data contract in the repository]({{GITHUB}}/blob/main/docs/DATA-CONTRACT.md)).
- **Apache Ossie YAML** for tools that read that format ([Ossie and Krusgraph](/docs/build-from-a-plan/ossie-and-krusgraph)).

#### Capacity and operations

- **Uses:** a Fabric capacity; the ontology holds definitions and bindings. A graph over the instances is optional and
  is something you opt in to in Fabric (Learn, same page); {{PRODUCT}} does not do that.
- **Permissions:** `Item.ReadWrite.All`; Contributor on the workspace.
- **Who maintains it:** a named owner of the vocabulary. Without one, do not build it.
- **On a schema change:** a renamed or removed column breaks its binding. `verify_build` compares entity types, keys,
  properties, bindings and relationship types with the dry run; a re-run of `create_ontology` rewrites it.

#### Build, check, remove

- **Build:** `ontology_draft` to read what needs a hand, then `create_ontology` (a dry run), then `dry_run=false`.
- **Check:** `verify_build` with `items={"ontology": "<name>"}`.
- **Remove:** delete the ontology item in the portal. A data agent that uses it as a source loses that source.

### T-SQL views

#### What it is

Wide T-SQL views in a schema of their own (default `krusgraph`) on the source's SQL analytics endpoint or warehouse:
one per fact table with its dimensions joined in, one per header table, and one per relationship that is hard to read.
`create_views` writes the SQL in `fabric_backend/views.py` (`statements`) and runs `CREATE SCHEMA` when the schema is
missing and `CREATE OR ALTER VIEW` inside it. Nothing is dropped and nothing outside that schema is touched. Columns
that look like personal data by name are left out unless you ask for them. Status: experimental.

#### The need it fills

- **Who:** analysts and anyone with a SQL client or a BI tool that reads SQL.
- **Typical jobs:** "give me orders with customer and product in one table"; a source for a tool that cannot follow
  relationships; a readable layer over technical table names.
- **Signs you need it:** people keep writing the same joins, or write them differently.
- **Signs you do not:** the consumers use the semantic model (the joins are already there); the tables are large and
  the wide join is queried often (a stored table such as a gold view serves that better); you keep SQL in dbt.

#### Pros and cons

- **For:** plain SQL, readable by anyone, and the most portable thing on these pages; no data is copied; a SQL
  analytics endpoint allows views, functions and procedures within its read-only boundary
  ([Learn](https://learn.microsoft.com/fabric/data-engineering/lakehouse-sql-analytics-endpoint), read 24 December 2026).
- **Against, Fabric's side:** a view is computed at each query; a Direct Lake on SQL model over a view falls back to
  DirectQuery ([Learn](https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview), read 24 December 2026), so do not point the semantic
  model at these views; the views of a SQL analytics endpoint are not carried by Fabric's Git integration, which is
  why the Git export writes them as a `.sql` file next to the item folders.
- **Against, {{PRODUCT}}'s limits:** a join is written for every relationship of the plan whether or not it was
  counted, so run `validate_plan` first; `CREATE OR ALTER` replaces a view of the same name in that schema, also one
  you edited; a wide view over line rows repeats a header's amounts on every line, and SQL cannot stop a `SUM` over it.
- **Against, in general:** views multiply. Each one is a name somebody will depend on.

#### Technology-neutral alternatives

- **dbt models** when SQL belongs in Git with tests and review:
  [dbt sources and project](/docs/items/dbt-sources-and-project-draft).
- **Gold views** when the joined result should be stored and refreshed in the lakehouse.
- **Views on another warehouse.** The same statements are written in Databricks SQL and Snowflake SQL by the local
  server (Draft only; [Platforms in the repository]({{GITHUB}}/blob/main/docs/PLATFORMS.md)). For any other engine,
  `join_path` gives the join columns and the dry run gives SQL to adapt by hand.
- **No views:** `join_path` answers one join when someone asks, and writes nothing.

#### Capacity and operations

- **Uses:** nothing until queried; each query runs on the endpoint's capacity.
- **Permissions:** the SQL sign-in (`user_impersonation` on Azure SQL Database, which the endpoint uses) and rights to
  create objects; Contributor is enough.
- **Who maintains it:** the data team that owns the endpoint.
- **On a schema change:** a view over a dropped column fails when queried. `lineage` lists the views that read each
  table, and the drift monitor names the views a change reaches. A re-run of `create_views` rewrites them from today's
  plan; a view whose table is gone stays until a person drops it.

#### Build, check, remove

- **Build:** `create_views` (a dry run returns every statement), then `dry_run=false`.
- **Check:** `verify_build` does not read views back. Run the dry run again and compare, query a view, and use
  `lineage` to see the views Fabric holds.
- **Remove:** `DROP VIEW` in the SQL editor, by a person with rights, and the schema when it is empty.

### Silver notebook

#### What it is

One Fabric notebook (PySpark) attached to a lakehouse. When a person runs it, it reads the source tables and writes
clean copies in a schema of their own (default `silver`): rows without a key and duplicate keys go to a quarantine
table with the reason, rows whose reference has no parent go there too, and each step carries the rule behind it as a
comment. `create_silver_notebook` writes the notebook from `fabric_backend/silver.py` (`spec`). It never runs the
notebook, never writes over a source table, and never writes over a table it did not create.

#### The need it fills

- **Who:** data engineers who own a lakehouse fed by systems they do not control.
- **Typical jobs:** one row per key before anything is built on top; a list of the rows that were left out and why.
- **Signs you need it:** `validate_plan` counts duplicate keys or orphans; totals differ between two reports.
- **Signs you do not:** `validate_plan` passes on the source as it is; the source is a warehouse or a mirrored
  database (the notebook is for lakehouses); you already clean data in dbt or upstream.

#### Pros and cons

- **For:** nothing disappears silently, every removed row is in `krusgraph_quarantine` with its rule; a re-run gives
  the same result; the notebook is code you can read and change.
- **Against, {{PRODUCT}}'s limits:** duplicates are removed only on a key that was declared, given by a person or
  counted unique; a key guessed from names keeps every row and the notebook says so. Each table is rewritten in full
  on every run, with no incremental load. "The latest row wins" needs an ordering column; without one, one row per key
  is kept by a content hash, which is repeatable and not a business rule.
- **Against, Fabric's limits** ([Learn](https://learn.microsoft.com/fabric/data-engineering/notebook-limitation), read 24 December 2026): a notebook's
  content is at most 32 MB and at most 256 code cells are executed: limits to know for a source with very many tables.
- **Against, in general:** a silver layer is a second copy of the data, to store and to keep current.

#### Technology-neutral alternatives

- **dbt staging models and tests** on a warehouse: better when the team reviews SQL in Git. `dbt_schema` with
  `project=true` drafts them from the same plan ([Choose dbt or notebooks in the repository]({{GITHUB}}/blob/main/docs/CHOOSE-DBT-OR-NOTEBOOKS.md)).
- **Fixing it at the source**, when the duplicates are a fault upstream. `validate_plan` gives the counts to take there.
- **Materialized lake views with constraints** straight on the source tables, when dropping bad rows is enough and no
  quarantine is needed.
- **Constraints and expectations on another platform:** the local server drafts informational constraints and a
  pipeline with expectations for Databricks from the same plan (Draft only;
  [Databricks in the repository]({{GITHUB}}/blob/main/docs/DATABRICKS.md)).

#### Capacity and operations

- **Uses:** Spark on your capacity for each run, and storage for the silver tables and the quarantine table.
- **Permissions:** `Notebook.ReadWrite.All` to create or update the notebook; Contributor. Nothing runs with it.
- **Who maintains it:** a data engineer. Someone has to run or schedule it, and read the quarantine.
- **On a schema change:** a column the notebook names and the source lost makes that step fail. Draft it again from
  today's plan; the drift monitor says when the plan changed.

#### Build, check, remove

- **Build:** `silver_notebook_draft` to read the steps, `create_silver_notebook` (a dry run), then `dry_run=false`.
  Then a person runs the notebook in Fabric.
- **Check:** as part of a pipeline, `verify_build` compares the notebook's code cells with the dry run and says when
  it never ran. The check notebook of `create_pipeline` counts the keys and references on the silver tables.
- **Remove:** delete the notebook in the portal; drop the tables of the silver schema and the quarantine table in the
  lakehouse. {{PRODUCT}} does neither.

### Gold views

#### What it is

One Fabric notebook that creates materialized lake views: a wide view per fact table over the silver tables, in a
schema of their own (default `gold`), each with data quality constraints that mirror the plan's keys and
relationships. A materialized lake view is stored as a Delta table and refreshed by Fabric
([Learn](https://learn.microsoft.com/fabric/data-engineering/materialized-lake-views/overview-materialized-lake-view), read 24 December 2026).
`create_gold_views` writes the notebook from `fabric_backend/gold.py` (`spec`). It never runs it, and when run, the
notebook stops before writing over a table it did not create.

#### The need it fills

- **Who:** data engineers and BI developers who want a reporting layer in the lakehouse.
- **Typical jobs:** one stored table per subject for reports; the join done once instead of in every query.
- **Signs you need it:** the same wide join is read often; a semantic model should read a few tidy tables.
- **Signs you do not:** the source is small and a T-SQL view is enough; you have no silver tables and do not want
  them; the lakehouse has no schemas.

#### Pros and cons

- **For:** declarative, the definition is one SQL statement per view; Fabric chooses how to refresh and shows refresh
  history, data quality counts and lineage (Learn, same page); the result is a Delta table, so a Direct Lake model
  reads it without the fall-back a SQL view causes.
- **Against, Fabric's limits:** materialized lake views need a schema-enabled lakehouse
  ([Learn](https://learn.microsoft.com/fabric/data-engineering/lakehouse-schemas), read 24 December 2026); incremental refresh needs the Delta
  change data feed on the source tables, otherwise Fabric chooses between a full refresh and none (Learn, overview).
- **Against, {{PRODUCT}}'s limits:** every constraint is `ON MISMATCH DROP`: a row that breaks a rule is left out of
  the view and counted, not stopped, so somebody has to read the counts. The join follows one tree of many-to-one
  relationships per fact table; a second path to the same dimension is not joined. The refresh schedule is set by a
  person in the lakehouse.
- **Against, in general:** a third copy of the data after the source and silver.

#### Technology-neutral alternatives

- **dbt marts** on a warehouse, from the same plan, joined over the relationships the counts showed to be many-to-one:
  [dbt sources and project](/docs/items/dbt-sources-and-project-draft).
- **T-SQL views** when nothing needs to be stored: [T-SQL views](/docs/items/t-sql-views).
- **Tables written by your own notebooks or pipelines**, when the logic is more than joins.
- **Views, tables or metric definitions on another platform**; the plan can be exported as drafts for Databricks and
  Snowflake in the local server (Draft only; [Platforms in the repository]({{GITHUB}}/blob/main/docs/PLATFORMS.md)).

#### Capacity and operations

- **Uses:** Spark on your capacity when the views are created and at each refresh; storage for each view.
- **Permissions:** `Notebook.ReadWrite.All`; Contributor. Nothing runs with it.
- **Who maintains it:** a data engineer, who also owns the refresh schedule in the lakehouse.
- **On a schema change:** a view over a dropped silver column fails at its next refresh. Draft the notebook again
  from today's plan and run it.

#### Build, check, remove

- **Build:** `gold_views_draft`, `create_gold_views` (a dry run), then `dry_run=false`; then a person runs the notebook.
- **Check:** the check notebook of `create_pipeline` compares each view's row count and sums with the silver fact
  table before the join; `verify_build` covers the notebook as part of a pipeline.
- **Remove:** delete the notebook in the portal; drop the materialized lake views in the lakehouse.

### Pipeline

#### What it is

Four items: the silver notebook, the gold views notebook, a check notebook, and one data pipeline that runs them in
that order, each after the one before succeeded. The check counts keys and references on the silver tables and
compares each gold view's rows and sums with the fact table; when a count does not hold, the notebook fails and so
does the run. `create_pipeline` builds them from `fabric_backend/pipeline.py` (`check_spec`, `pipeline_content`). It
never runs or schedules anything unless you ask for `run_once` or `schedule`, which need an opt-in permission and a
confirmation, and it never deletes.

#### The need it fills

- **Who:** data engineers who want silver and gold to run as one job that fails loudly.
- **Typical jobs:** a nightly refresh; a run that stops before bad data reaches the reports.
- **Signs you need it:** you built silver and gold and run them by hand; a wrong total reached a report once.
- **Signs you do not:** you have no silver or gold notebooks; you already orchestrate in another tool; the source is
  not a lakehouse with schemas.

#### Pros and cons

- **For:** the check is the same counting as `validate_plan`, written into the notebook as plain code with no
  library to install; a pipeline is deployed and scheduled as one unit
  ([Learn](https://learn.microsoft.com/fabric/data-factory/pipeline-overview), read 24 December 2026); pipelines and notebooks are in Fabric's Git
  integration ([Learn](https://learn.microsoft.com/fabric/cicd/git-integration/intro-to-git-integration), read 24 December 2026).
- **Against, {{PRODUCT}}'s limits:** three fixed steps in one order; no retries, branches or alerts beyond what a
  person adds in Fabric; the notebooks are replaced on an update, so edits made in Fabric are lost; a key that was
  not counted is reported by the check without failing the run.
- **Against, in general:** a schedule is a standing use of capacity, and a failing nightly job needs someone who
  reads it.

#### Technology-neutral alternatives

- **A dbt job** when the transformations are dbt models: Fabric has a dbt job item
  ([Learn](https://learn.microsoft.com/fabric/data-factory/dbt-job-overview), read 24 December 2026; its dbt Fusion
  support is marked preview there). The plan feeds it through `dbt_schema` with `project=true`; you run dbt.
- **Your own orchestrator** (a scheduler you already run): the three notebooks can be run from it; the pipeline item
  is then not needed.
- **The Git export** (`export_item_definitions` with `items=["pipeline"]`) when the pipeline should arrive through
  review and a deployment pipeline instead of a direct create.
- **A pipeline on another platform:** the local server drafts a Lakeflow pipeline for Databricks whose expectations
  are the plan's keys and relationships (Draft only).

#### Capacity and operations

- **Uses:** Spark on your capacity for each run of three notebooks; nothing between runs.
- **Permissions:** `Notebook.ReadWrite.All` and `DataPipeline.ReadWrite.All`; Contributor. Running or scheduling from
  {{PRODUCT}} needs `DataPipeline.Execute.All`, which is opt-in and off unless the operator turned it on.
- **Who maintains it:** a data engineer on call for the run.
- **On a schema change:** the silver step fails at the changed table, or the check fails, and the run stops there.
  `lineage` with `runs` reads the latest runs and Fabric's error text. Build again from today's plan.

#### Build, check, remove

- **Build:** `create_pipeline` (a dry run shows the four definitions), then `dry_run=false`. Run it in Fabric, or
  confirm `run_once` after a dry run that shows it.
- **Check:** `verify_build` with `items={"pipeline": "<name>"}`: the steps in order, what each waits for, each
  notebook's code, and whether it ever ran.
- **Remove:** delete the pipeline and the three notebooks in the portal, and any schedule with them.

### Data agent

#### What it is

One Fabric data agent over the source: instructions written from the plan (business names, which joins are safe and
which are not, header amounts not to sum over lines), the plan's tables selected, and a few example questions with
their T-SQL over safe joins. `create_data_agent` drafts it in `fabric_backend/data_agent.py` (`draft`) by rules and
templates. {{PRODUCT}} uses no language model; the agent it creates does, inside Fabric. It never deletes, and it
leaves columns that look like personal data out of the instructions and examples unless asked. Status: experimental.

#### The need it fills

- **Who:** business users who ask questions in plain language, and the data team that has to make the answers right.
- **Typical jobs:** "how many orders last month per region"; a first answer without waiting for a report.
- **Signs you need it:** the same simple questions reach the data team again and again; a checked model already exists.
- **Signs you do not:** the plan is not checked (the agent will join wrongly with confidence); people need exact,
  repeatable figures for a decision or an audit (a report on the semantic model); users need more than a screen of rows.

#### Pros and cons

- **For:** the agent starts from counted joins instead of guessing them; only joins that `validate_plan` counted are
  called safe; the instructions are text a person can read and correct.
- **Against, Fabric's limits** ([Learn](https://learn.microsoft.com/fabric/data-science/concept-data-agent), read 24 December 2026): it needs a paid
  F2 or higher capacity and tenant settings for AI; it answers in English; an answer shows at most 25 rows and 25
  columns; it takes up to five data sources and up to 100 example queries per source; the agent's capacity and the
  data source's capacity must be in the same region; the language model cannot be changed. Topics, which
  {{PRODUCT}} also writes for SQL sources, are a preview.
- **Against, {{PRODUCT}}'s limits:** at most ten examples; it sets up the one source you name; an update replaces the
  instructions, the data source selection and the examples.
- **Against, in general:** an answer from a language model can differ between two askings and can be wrong. The
  instructions narrow that and do not remove it. Someone has to test it with real questions before others rely on it.

#### Technology-neutral alternatives

- **A report on the semantic model** for questions that are asked every week: one fixed, checked answer.
- **An agent of your own on the API for GraphQL** or on the SQL endpoint, in the agent framework you already use:
  better when you need another model, another language or your own guardrails. The plan feeds it through
  `describe_backend`, `join_path` and `answer_query_draft`, which writes a query by rules for a person to review.
- **Agents on another platform** over its own semantic layer, when the data is there. The plan can be exported as the
  drafts named on the [semantic model page](/docs/items/power-bi-semantic-model-direct-lake).
- **No agent:** `answer_query_draft` and the T-SQL views, for a team that reads SQL.

#### Capacity and operations

- **Uses:** a Fabric capacity of size F2 or higher (Learn, above); each question runs queries on the source.
- **Permissions:** `Item.ReadWrite.All`; the people who ask need access to the agent and to the data, with their own rights.
- **Who maintains it:** a named person who reviews instructions and examples when the data or the business changes.
  Learn recommends a periodic review (same page).
- **On a schema change:** instructions and examples that name a dropped column make the agent write failing SQL. The
  drift monitor names the agents a change reaches; a re-run of `create_data_agent` rewrites from today's plan.

#### Build, check, remove

- **Build:** `validate_plan`, then `create_data_agent` (a dry run shows the instructions, the examples and their sizes
  against the documented limits), then `dry_run=false`.
- **Check:** `verify_build` does not read a data agent back. Run the dry run again to see what differs, and ask the
  agent the example questions in Fabric and compare with `answer_query_draft`.
- **Remove:** delete the data agent in the portal.

### Drift monitor

#### What it is

A notebook and a pipeline that, when scheduled, read the lakehouse's schema each night, work out today's plan,
compare it with the one saved last time, save today's in `krusgraph.plans`, and, when something changed, have the
pipeline's Outlook activity e-mail a short summary of what changed and what it reaches. Your Fabric sends the
e-mail; {{PRODUCT}} does not. `create_drift_monitor` builds them from `fabric_backend/monitor.py` (`notebook_cells`,
`pipeline_content`). The schedule is off by default, existing schedules are kept, no secret is written and nothing is
deleted.

#### The need it fills

- **Who:** the owner of a data product whose source is changed by others.
- **Typical jobs:** hear about a dropped column before the report's users do; a history of how the structure changed.
- **Signs you need it:** an upstream change has broken something once; several items build on one lakehouse.
- **Signs you do not:** the source is not a lakehouse; you control every change to it yourself; a check in CI already
  covers it.

#### Pros and cons

- **For:** it reports what a change reaches (APIs, models, views, agents), not just that a column moved; the plans it
  keeps are a record of the structure over time.
- **Against, {{PRODUCT}}'s limits:** it watches structure (tables, columns, types, keys, relationships), not values,
  volumes or freshness; it runs once a night, so a change is seen the next morning; the notebook installs this
  library from GitHub at each run, at the tag of the server's version by default, and the install fails if that tag
  is not there.
- **Against, Fabric's limits** ([Learn](https://learn.microsoft.com/fabric/data-engineering/notebook-limitation), read 24 December 2026): inline
  installs are off by default in pipeline runs and are enabled by a parameter, which the pipeline sets; libraries
  installed that way are not kept between runs, and dependency versions may change between runs.
- **Against, in general:** an alert nobody acts on is noise. The schedule is a standing use of capacity.

#### Technology-neutral alternatives

- **`plan_drift` on request**, before a release or after a known change: no items, no schedule.
- **dbt tests in CI** (`dbt_schema`): the keys and references are tested when the pipeline runs, on any warehouse
  dbt has an adapter for. This tests the data, where the monitor compares the structure.
- **The check notebook of the pipeline**, which fails the run when a key or reference no longer holds.
- **A schema check of your own** against the review file: `review_plan` writes the plan with a fingerprint per table
  that a script can compare.
- **Lineage in another tool:** `lineage` with `format="openlineage"` returns OpenLineage events for tools that read them.

#### Capacity and operations

- **Uses:** one short Spark run a night on your capacity, and a small Delta table of plans.
- **Permissions:** `Notebook.ReadWrite.All` and `DataPipeline.ReadWrite.All`; the schedule needs the opt-in
  `DataPipeline.Execute.All`. The e-mail uses an Outlook connection in your Fabric.
- **Who maintains it:** the person named in `alert_email` (by default your own address), who reads the summary.
- **On a schema change:** this is the item that reports it. If the notebook itself fails, `lineage` with `runs`
  reads the latest runs and the error.

#### Build, check, remove

- **Build:** `drift_monitor_draft`, `create_drift_monitor` (a dry run), then `dry_run=false`; add `schedule=true` when
  the operator has turned the opt-in permission on, or set the schedule on the pipeline in Fabric.
- **Check:** `verify_build` has no kind for the monitor. Run the pipeline once in Fabric and read `krusgraph.plans`;
  `lineage` with `runs` shows how the latest runs went.
- **Remove:** delete the pipeline (and its schedule) and the notebook in the portal; drop `krusgraph.plans` if the
  history is not wanted.

### Published catalog entry

#### What it is

Not a new item: text on items that exist. For each data product the plan supports, `publish_catalog` prepares a card
(description, owner, proposed domain, tags, glossary terms, the counted checks and the quality rules from them) in
`fabric_backend/catalog_publish/__init__.py` (`prepare`), shows a diff, and with the dry run's `confirm` writes item
descriptions and adds tags that already exist, as you. It never removes a tag, never replaces the item's own first
sentence, never creates a tag or a domain, and never sets an endorsement; what needs an administrator or a data
steward comes as hand-over files. Status: experimental.

#### The need it fills

- **Who:** data stewards and product owners; the people who search the OneLake catalog.
- **Typical jobs:** a lakehouse and its model found by people outside the team, with a description that says what
  was checked; a hand-over package for the governance team.
- **Signs you need it:** items in the catalog have no description; people ask "which table is the right one".
- **Signs you do not:** the workspace is a sandbox; your organisation governs descriptions through another process
  that this would bypass.

#### Pros and cons

- **For:** the description states what was counted and when, not adjectives; the OneLake catalog is where Fabric
  users explore and govern items ([Learn](https://learn.microsoft.com/fabric/governance/onelake-catalog-overview), read 24 December 2026), so nothing new is
  provisioned; undo calls come with the answer.
- **Against, {{PRODUCT}}'s limits:** on the hosted service it writes only in workspaces the operator has listed
  (`KRUSGRAPH_CATALOG_WRITE_WORKSPACES`; empty means none), so for most readers today it is a dry run and a set of
  hand-over files; at most ten tags per item; domains, new tags, glossary terms and quality rules in Microsoft
  Purview are prepared, not written.
- **Against, in general:** a description is a claim that goes stale when the data changes; publishing makes data
  look ready for others, which is a decision for an owner, not a tool.

#### Technology-neutral alternatives

- **Descriptions written by hand** in the portal: fine for a few items.
- **A catalog you already run**, on any platform: the same card content is in the answer as data, the ODCS data
  contract is a file ([data contract in the repository]({{GITHUB}}/blob/main/docs/DATA-CONTRACT.md)), and `lineage`
  returns OpenLineage events.
- **The data dictionary** in a wiki or a repository, when the readers are a project team.
- **The Git export** with `items=["catalog"]`: the descriptions and tags per item with the REST calls, not sent, for a
  governance team that applies them itself.

#### Capacity and operations

- **Uses:** no capacity to speak of; a few REST calls.
- **Permissions:** the write is sent as the signed-in person, with a permission the app already holds
  (`Item.ReadWrite.All`) and that person's role on the workspace; what each call needs is in
  [Catalog write scope in the repository]({{GITHUB}}/blob/main/docs/CATALOG-WRITE-SCOPE.md).
- **Who maintains it:** the data product's owner, named on the card.
- **On a schema change:** the description still says what was counted on its date. Run `validate_plan` and the dry
  run again; the diff shows what the text would become.

#### Build, check, remove

- **Build:** `publish_catalog` (a dry run with the cards, the diff and the `confirm` value), then `dry_run=false` with
  that `confirm`, in an allowed workspace.
- **Check:** `verify_build` does not cover it. Read the item's description in the OneLake catalog, or run the dry run
  again: an empty diff means the text is as prepared.
- **Remove:** the answer lists the undo calls; a description can also be edited by hand in the portal.

### dbt sources and project (draft)

#### What it is

Files, nothing in Fabric. `dbt_schema` writes a dbt sources file with `unique` and `not_null` tests on key columns
and `relationships` tests on single-column relationships, from `fabric_backend/dbt.py` (`schema_yml`). With
`project=true` it drafts a whole project for a Fabric Warehouse in T-SQL (`project` in the same file): typed,
de-duplicated staging models and marts per domain, joined over the relationships the counts showed to be many-to-one.
It creates nothing and runs no dbt.

#### The need it fills

- **Who:** analytics engineers who keep transformations as SQL in Git with tests in CI.
- **Typical jobs:** tests for keys and references without writing them by hand; a first project to edit.
- **Signs you need it:** you use dbt already, or want review and CI around your SQL.
- **Signs you do not:** nobody on the team knows dbt; your transformations are PySpark on a lakehouse (the notebooks).

#### Pros and cons

- **For:** dbt's sources file is the same on every platform dbt has an adapter for, so this is the most portable way
  to carry the plan's keys and relationships; tests run where your data is; the files are reviewed like code.
- **Against, {{PRODUCT}}'s limits:** keys and relationships on several columns have no built-in dbt test and are written
  as comments; the project draft is T-SQL for the dbt-fabric adapter on a Fabric Warehouse and no other dialect; parts
  that could not be written from rules are listed as TODOs; you run dbt on it.
- **Against, in general:** dbt is a tool to install, run and learn, with its own versions to follow.

#### Technology-neutral alternatives

- **The silver and gold notebooks**, when the team works in Spark:
  [Silver notebook](/docs/items/silver-notebook), [Gold views](/docs/items/gold-views).
- **Quality checks in another tool:** `dbt_schema` with `quality` writes the same checks as Great Expectations or
  Soda drafts.
- **Hand-written dbt**, with the sources file as the one generated part.
- **A data contract** (ODCS) when the need is an agreement between teams, not a test run.

#### Capacity and operations

- **Uses:** nothing until you run dbt; then your warehouse's capacity for each model and test.
- **Permissions:** drafting reads names and, with `check_rows`, counts; running dbt uses your own connection.
- **Who maintains it:** the team that owns the repository. After the first commit the files are yours.
- **On a schema change:** a dropped column fails the model or test that names it, in your CI. Draft the sources file
  again from today's plan and review the difference in Git.

#### Build, check, remove

- **Build:** `dbt_schema`, or with `project=true` for the project draft; commit the files; run dbt yourself, in your
  own environment or as a dbt job in Fabric.
- **Check:** dbt's own test results are the check. `verify_build` does not apply: nothing was built in Fabric.
- **Remove:** delete the files from your repository, and drop what your dbt runs created.

### Semantic view YAML (draft, preview)

#### What it is

A YAML file for a lakehouse's semantic view, **a preview** in Fabric
([Learn](https://learn.microsoft.com/fabric/fundamentals/semantic-views-overview), read 24 December 2026): datasets, relationships and metrics in an open
format based on Apache Ossie. Publishing the view in Fabric creates a read-only Direct Lake semantic model from it.
`semantic_view_draft` writes the file in `fabric_backend/semantic_view.py` (`draft`) and lists the relationships that
do not fit. It writes nothing to Fabric or OneLake: a person uploads the file and publishes the view.

#### The need it fills

- **Who:** teams who want the model's definition as text in the lakehouse, next to the data.
- **Typical jobs:** try semantic views with a real model; keep definitions in a format other tools may read.
- **Signs you need it:** you are evaluating Fabric IQ; you want YAML to be the source and the model to be generated.
- **Signs you do not:** you need the modelling features of a full semantic model; the source is not a lakehouse; you
  need it in Git or a deployment pipeline today.

#### Pros and cons

- **For:** an open, readable definition; the generated model follows the file, so there is one thing to edit.
- **Against, Fabric's limits** (Learn, same page): lakehouses only; a published metric needs DAX; a relationship has
  one column on each side; the generated model is read-only and cannot be edited in Power BI Desktop, reached over
  XMLA or used to create an ontology; neither the view nor its model is in Git integration or deployment pipelines;
  a view cannot be published in a workspace with workspace-level private links;
  the List and Publish APIs are beta and do not accept a third-party token, which is why {{PRODUCT}} does not publish.
- **Against, {{PRODUCT}}'s limits:** a relationship is written only when its "one" side was counted unique; several
  columns per side need a combined key column first; the upload and the publish are manual.
- **Against, in general:** a preview format can change, and the file names the version it was written for.

#### Technology-neutral alternatives

- **The semantic model item** for anything people depend on today:
  [Power BI semantic model](/docs/items/power-bi-semantic-model-direct-lake).
- **Apache Ossie YAML** without Fabric's constraints, for other tools that read it
  ([Ossie and Krusgraph](/docs/build-from-a-plan/ossie-and-krusgraph)); Ossie is an unreleased draft specification.
- **A semantic layer on another platform**, written from the same plan as a draft in the local server
  (`snowflake_semantic_view_draft`, `databricks_metric_view_draft`; Draft only).

#### Capacity and operations

- **Uses:** nothing as a draft. Once published, the generated model uses capacity like any Direct Lake model.
- **Permissions:** drafting needs read access. Publishing needs Write on the lakehouse and Contributor (Learn).
- **Who maintains it:** whoever publishes it; the YAML is the source and must be republished after an edit.
- **On a schema change:** draft again and compare the files. A renamed view folder and its generated model are not
  kept in step by Fabric (Learn, same page).

#### Build, check, remove

- **Build:** `semantic_view_draft` (it counts the keys unless `validate=false`); upload the file to the view's folder
  in the lakehouse; publish it there.
- **Check:** Fabric's publish reports warnings. `verify_build` does not apply to a draft.
- **Remove:** delete the view folder and, separately, the generated model in Fabric; Learn notes that deleting one
  leaves the other.

### Git export of the item definitions (draft)

#### What it is

What the creating tools would create, as files in the layout Fabric's Git integration reads: a folder per item with
its definition, the T-SQL views as a `.sql` file, and a README. `export_item_definitions` writes them in
`fabric_backend/git_export.py` (`files_of`, `platform`). It calls neither Fabric nor a Git host; a person commits the
files and lets Fabric's source control or a deployment pipeline make the change.

#### The need it fills

- **Who:** platform teams with a rule that nothing reaches a workspace without review.
- **Typical jobs:** a pull request that shows exactly what the model or the API will be; the same items in test and
  production.
- **Signs you need it:** your workspaces are connected to Git; changes need a second pair of eyes.
- **Signs you do not:** you work alone in a sandbox (the creating tools do the same with less ceremony); the
  workspace is not connected to Git.

#### Pros and cons

- **For:** review, history and rollback come from Git, not from {{PRODUCT}}; the files are the same definitions the
  creating tools would send.
- **Against, Fabric's limits** ([Learn](https://learn.microsoft.com/fabric/cicd/git-integration/intro-to-git-integration), read 24 December 2026): Git
  integration lists semantic models and ontologies as preview, and reports, pipelines, notebooks, API for GraphQL and
  data agents without that label; the views of a SQL analytics endpoint are not carried, so they come as a `.sql`
  file to run by hand.
- **Against, {{PRODUCT}}'s limits:** a draft, so nothing checks that the commit was applied; items that refer to each
  other by id (a report to its model) rely on Fabric resolving them at sync.
- **Against, in general:** one more step and one more place where things can wait.

#### Technology-neutral alternatives

- **The creating tools directly**, with their dry runs as the review.
- **Fabric's own Git sync** of items you already built: build once in a development workspace, then commit from Fabric.
- **Infrastructure-as-code tools you already use** for Fabric; the definitions in the export are the parts the REST
  API takes, so they can be sent by another tool.
- **dbt in Git** for the transformation part: [dbt sources and project](/docs/items/dbt-sources-and-project-draft).

#### Capacity and operations

- **Uses:** nothing; files.
- **Permissions:** read access to draft. The commit and the sync use your own Git and Fabric rights.
- **Who maintains it:** the repository's owners.
- **On a schema change:** export again and read the difference in the pull request.

#### Build, check, remove

- **Build:** `export_item_definitions`, optionally with `items` naming what to include; commit; sync in Fabric.
- **Check:** after the sync, `verify_build` reads the built items back like any others.
- **Remove:** remove the folders from the repository; what Fabric then does with the items follows its Git
  integration and your branch rules. {{PRODUCT}} deletes nothing.

### Review file and data dictionary (draft)

#### What it is

Two documents for people. `review_plan` writes one JSON file and a Markdown report: every key and relationship with
what a person decided (proposed, accepted, rejected, open) and what the data said (not checked, passed, failed, stale),
from `fabric_backend/review.py` (`build`). `data_dictionary` writes hand-over documentation in Markdown: tables,
columns and types, keys and relationships with their rules, keyless tables, ambiguous columns, a diagram and an empty
Description column, from `fabric_backend/dictionary.py` (`data_dictionary`). Neither holds a row value, and neither
changes anything.

#### The need it fills

- **Who:** the person who inherits the data product; auditors; a steering group that wants to see what was decided.
- **Typical jobs:** "why is this relationship there"; a hand-over at the end of a project; the same decisions reused
  next time without doing the review again.
- **Signs you need it:** more than one person works on the model; decisions were made in a chat and nowhere else.
- **Signs you do not:** a throwaway exploration.

#### Pros and cons

- **For:** plain files in your own repository, readable without {{PRODUCT}}; the review file keeps decisions and
  checks apart, and a check goes stale when a table's columns change instead of being carried forward.
- **Against, {{PRODUCT}}'s limits:** the dictionary is cut above 60,000 characters; its Description column is empty
  for a person to fill; the review file is {{PRODUCT}}'s own JSON format, not a standard.
- **Against, in general:** documentation is only as current as its last run.

#### Technology-neutral alternatives

- **A data contract** in the Open Data Contract Standard, from the same counts, when the reader is another team or a
  tool ([data contract in the repository]({{GITHUB}}/blob/main/docs/DATA-CONTRACT.md)).
- **Your own design document or wiki**, with the dictionary pasted in as a start.
- **The OneLake catalog's descriptions** when the readers search in Fabric:
  [Published catalog entry](/docs/items/published-catalog-entry).
- **dbt's documentation** when the project is in dbt; the sources file carries the keys and references.

#### Capacity and operations

- **Uses:** counting queries on the SQL endpoint when `validate=true`; otherwise metadata reads.
- **Permissions:** the SQL sign-in and read access to the source.
- **Who maintains it:** whoever owns the repository the files are kept in.
- **On a schema change:** run `review_plan` again with the earlier file: decisions are carried over and checks on
  changed tables become stale. The dictionary is written again in full.

#### Build, check, remove

- **Build:** `review_plan` (with `validate=true` for counts) and `data_dictionary`; save the files where the team keeps
  its documents. In the {{PRODUCT}} app, an operator can turn on `KRUSGRAPH_APP_DOWNLOADS` (off by default): the dry run's
  answer then ends with **Download the drafts**, which gives the data dictionary, the gold views' SQL and dbt's sources
  file of the plan you decided on.
- **Check:** read them. The review report lists what needs attention first.
- **Remove:** delete the files. Nothing was built in Fabric.

## Systems

{{PRODUCT}} reads tables once they are in Microsoft Fabric. It never connects to a source system itself, holds no
credential for one and moves no rows. What differs from system to system is what {{PRODUCT}} already knows before it has
seen your tables. Each system below has a page: the way into Fabric, the keys to expect, what {{PRODUCT}} knows, the
traps, the data products, a first step on synthetic data, and the sources.

- **A knowledge pack** holds the keys and links of a known system's tables, and its traps.
- **A source card** names the system's objects and proposes the route that brings them into Fabric. The cards answer
  through `ingest_plan_draft`, which an operator turns on with `KRUSGRAPH_INGEST_PLAN`.
- **A master** is a table {{PRODUCT}} reads as the customers, products or suppliers when it matches records across systems.
- **A format** is a file layout {{PRODUCT}} drafts a notebook for.

For any other system the general rules run on the names and the rows. Every key or link carries its rule, and
`validate_plan` counts it on your rows. A pack or card is not a connector, and {{PRODUCT}} is not affiliated with any of
these systems' vendors. A switch is an operator setting, off by default; with it off every answer is as before. The
tables list only what is built today.

In the tables, I2 to I8 are the card's route rules: I2 a OneLake shortcut, I3 the vendor's own link to Fabric, I4
mirroring, I5 Copy job, I6 Dataflow Gen2, I7 a notebook or tool over the system's API, I8 a file export. L means read on
Microsoft Learn.

{{SYSTEMS_TABLE}}

#### Also in the docs

- **Identifiers.** Organisation numbers, VAT ids, LEI, IBAN, GLN, ISIN, BIC, bankgiro and plusgiro numbers can have their
  check digits counted before a match, behind `KRUSGRAPH_ID_CHECKS`:
  [the check digits](https://github.com/Krusmaster/fabric-backend/blob/main/docs/ID-CHECKS.md).
- **Monitor ERP** has [a page](/docs/systems/monitor) but no card and no pack, so the general rules run on whatever lands. What
  a pack would take: [Monitor ERP and Krusgraph](/docs/concepts/monitor-erp-and-krusgraph).
- **Several systems together**: [one customer across your systems](/sources) and
  [the synthetic demo of several systems](https://github.com/Krusmaster/fabric-backend/blob/main/docs/MULTI-SYSTEM-DEMO.md).
- **Data that is not in Fabric yet**: [the path from a database outside Fabric to a checked
  plan](https://github.com/Krusmaster/fabric-backend/blob/main/docs/NOT-IN-FABRIC-YET.md).
- **The same table in the repository**: [docs/SYSTEMS.md](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SYSTEMS.md),
  with how to add a system.

{{SYSTEM_PAGES}}
## Krusgraph for Fabric

<!-- figure:docs-film-krusgraph-for-fabric -->
In 43 seconds: the same engine as an item in Fabric, the Krusgraph item. [Film](/static/media/krusgraph-docs-krusgraph-for-fabric.mp4). Made with AI. Synthetic data.
<!-- /figure -->

**Krusgraph for Fabric** is {{PRODUCT}} as an item inside Microsoft Fabric, named **Krusgraph**. It is the same
engine as Krusgraph for Claude, without a chat: you click through the review and the build in Fabric's own editor. It uses **no AI model**:
the keys and links come from the engine's named rules, the checks count your rows, and nothing goes to an AI provider.
A data agent it creates is Fabric's own item, and Fabric's AI answers there when someone asks it.

Krusgraph for Fabric is in public preview. Ask at krusgraph.com, or your Microsoft sales representative. The name
Krusgraph.Modeler is registered with Microsoft, and we publish it to each organisation's tenant on request (up to 20
tenants while it is not listed in the Workload Hub); a listing in the Workload Hub is planned and not available. Which of the four products
suits you (Krusgraph for Fabric, Krusgraph for Claude, Krusgraph for Lovable or Krusgraph Open Source):
[Which Krusgraph should I use?](/choose)

### What the Krusgraph item does

You create it with **+ New item → Krusgraph** in a workspace on a Fabric capacity. The row at the top of the editor
shows its five steps, in this order: **Your data**, **Check**, **Decide**, **Dry run** and **Create**. Step by step, on
your own lakehouse: [Tutorials](/docs/tutorials).

1. **Your data.** Choose a lakehouse (or a warehouse, a SQL database or a mirrored database) and tick its schemas,
   picked from a list of the source's schemas, each with its number of tables. **Find keys and relationships** proposes
   the keys and links, each with the rule that found it (K0–K6, R0–R6) and what the rule means.
2. **Check.** The map: the tables and their links drawn as on the cards in Claude; **List** shows the same as rows for
   the keyboard and screen readers. The check against the rows runs on its own after Find keys: counting queries on the
   plan, as you, and each key and link comes back passed, failed (with its orphans, duplicates or empty values) or not
   checked. Counts only, never a row value. Onto says the numbers, Thinker the check and the questions, Builder what
   comes next; a switch turns them off and their sentences become plain text.
3. **Decide.** What the rows proved, and every key and link with its evidence and its own **Accept** and **Reject**.
   **Accept all** *N* **that passed** accepts those and opens the dry run; when something failed, **Review the** *N*
   **that failed** comes first. A rejection is never overturned by Accept all.
4. **Dry run.** One card per output, made by that output's own tool, saying what it would create or update. Nothing is
   written yet. An item of the same name that this Krusgraph item did not build is never written over. **Change**
   opens **Choose what to build**: silver notebook, gold views, pipeline, semantic model, report, API for GraphQL,
   ontology, data agent and App (Rayfin, preview), each with its name and the permission it needs, and optionally a
   **data product** over them. A new item starts with every output but the App ticked. The App needs the tenant
   setting *Enable Fabric App Items (preview)*; Create makes the App item, and its pages and read-only connector come
   as a package you publish.
5. **Create.** One output at a time, each card with its own result and **Open in Fabric**. The **data flow** is drawn:
   source tables, silver, gold and what is built on them; a box opens to show its code (the notebook cell, the SQL of
   a view, the pipeline step, the model's relationships and measures), exactly what was sent.

Create refreshes a semantic model it built once. A pipeline it built runs once after Create unless you turn off
**Run once** under **Change**; nothing is scheduled unless you tick **Schedule**, and a data agent stays an unpublished
draft unless you tick **Publish**. Turn on introspection on an API for GraphQL yourself, as its card says.

<!-- figure:guide-film-workload-keys-and-links -->
Find the keys and links in Fabric, 43 seconds: In your workspace, add Krusgraph, choose a lakehouse, and let the check count every key and link. It only reads. [Film](/static/media/krusgraph-workload-keys-and-links.mp4) · [Captions](/static/media/krusgraph-workload-keys-and-links.en.vtt). Krusgraph for Fabric is in public preview. Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft.
<!-- /figure -->

<!-- figure:guide-film-workload-decide -->
You decide, then the dry run, 43 seconds: Accept or reject each key and link with its rule and its count; the dry run shows what would be built, and nothing is created yet. [Film](/static/media/krusgraph-workload-decide.mp4) · [Captions](/static/media/krusgraph-workload-decide.en.vtt). Krusgraph for Fabric is in public preview. Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft.
<!-- /figure -->

<!-- figure:shot-model-review -->
<!-- /figure -->

<!-- figure:shot-model-outputs -->
<!-- /figure -->

<!-- figure:shot-model-preview-cards -->
<!-- /figure -->

<!-- figure:shot-model-flow -->
<!-- /figure -->

### Next steps with other workloads

**To start in Fabric:** in your workspace, choose **+ New item → Krusgraph** and pick a lakehouse.

After a Create, and on the Data product page, the item shows **Next, with other Fabric workloads**. The suggestions are
rules over what the check counted (rows, distinct values and orphans per key and link) and what this item already
built; no AI. Before a key has passed the check, the panel only says to check against the rows first. Each card names
the workload, gives one line of why it fits, and has one button, which starts with a dry run.

| Workload | What the card suggests | What happens |
| --- | --- | --- |
| Data Science | A notebook at the proven grain, with an Experiment: for a header and its lines (order items over orders), it sums the lines per header first, so no total is counted twice | Dry run, then Create puts the notebook in this item's workspace; or download it. Krusgraph runs it only when you choose Run now, and trains no model |
| Power BI | A semantic model and a report, or the report alone once the model exists | Built by the item |
| Data agent | A data agent written from the proven keys and links | Built by the item, left unpublished unless you tick Publish |
| Data Factory | Silver notebook, gold views and a pipeline | Built by the item; the pipeline runs once after Create unless you untick Run once, and is scheduled only if you tick it |
| Data Engineering | An API for GraphQL | Built by the item |
| Fabric IQ | An ontology (preview), once two or more keys and one or more links are proven | Built by the item |
| Apps | An App (preview) over a read-only connector | Built by the item, as an empty App item and one package command |

What the item already built is not suggested again.

<!-- figure:shot-model-next-steps -->
<!-- /figure -->

### Add it to your Fabric

Krusgraph for Fabric is in public preview. Ask at krusgraph.com, or your Microsoft sales representative. The name
Krusgraph.Modeler is registered with Microsoft. Until it reaches your tenant you can try it as a guest in Kruse
Consulting AB's own tenant ([Krusgraph in Microsoft Fabric](/pilot/fabric#guest-trial)). Because it is not yet listed
in the Workload Hub, we publish it to your organisation's tenant on request: your administrator sends us your tenant
id, turns on the tenant setting for workloads not validated by Microsoft, grants admin consent for the workload app once
and allows two addresses through the network. The steps, in order, are on
[Krusgraph in Microsoft Fabric](/pilot/fabric). After that anyone the tenant setting covers creates a **Krusgraph**
item with **+ New item**. The same steps as a tutorial, with what to check at the end:
[For administrators: turn on Krusgraph for your organisation](/docs/tutorials/turn-on-krusgraph).

- **Workload Hub listing:** planned, not available. Until then the item shows only in tenants it has been published
  to.
- **What it needs:** a workspace on a Fabric capacity (it does not run on Power BI Pro alone), and it is blocked where
  Private Link is on.
- **Plan:** reading, the check, drafts and dry runs in the item are free. Create needs a Team or Business plan, the same
  Microsoft Marketplace subscription that covers the MCP server, and every plan starts with a one-month free trial
  ([Pricing](/pricing)). Ask at krusgraph.com, or your Microsoft sales representative.

### Permissions in plain words

Every call runs as the person using the editor, with that person's own Fabric rights: {{PRODUCT}} can read and create
only what that person can. Your administrator consents once for the workload's Entra app. Reading the lakehouse's
tables and counting the checks uses the lakehouse's SQL endpoint as that person; building an output needs the
permission in this table on the person's sign-in. When one is missing, the dry run says so and Create refuses that
output, with the steps for your administrator.

<!-- figure:workload-permissions -->
<!-- /figure -->

Krusgraph for Fabric deletes only from the data product page (Delete from Fabric: a dry run, then the data product's name
typed, and only items its Model built), runs or schedules the pipeline only when you tick Run once or Schedule, and keeps
no table contents. What is
stored and for how long is on [For your IT department](/it#permissions); to withdraw consent, your administrator
removes the app under **Enterprise applications** in Entra.

### Network hosts

The editor that Fabric shows comes from our own host. If outbound web traffic is filtered, allow HTTPS (port 443,
TLS 1.2 or later) to:

| Host | What it is for |
| --- | --- |
| `workload.krusgraph.com` | The Krusgraph editor in Fabric's frame, and the engine it calls, as the signed-in person |
| `krusgraph.com` | The docs, help, privacy and terms pages the item links to |

Both are hosted in Azure, Sweden Central. Fabric (`app.fabric.microsoft.com`) and Microsoft sign-in
(`login.microsoftonline.com`) must be reachable as for any use of Fabric. More: [Network: hosts to allow](/it#network).

## Hosting and permissions

What the hosted server reads and asks for, and what to know when you run it yourself.
The whole flow in one picture is under How it works: [Architecture](/docs/concepts/architecture).

<!-- figure:hosting -->
{{CONCEPT_HOSTING}}
<!-- /figure -->

### What it accesses

<!-- figure:docs-film-security -->
In 41 seconds: your own sign-in, counts instead of values, and no table contents stored. [Film](/static/media/krusgraph-docs-security.mp4). Made with AI. Synthetic data.
<!-- /figure -->

The Entra app asks for delegated permissions only, all acting as the signed-in user. Each one, what the tools use it
for, and whether anything runs or is scheduled with it (the same table as on [/it](/it) and [/start](/start)):

The whole flow in one picture: [Architecture](/docs/concepts/architecture).

{{ACCESS_SCOPES}}

Every creating tool is a dry run until you pass `dry_run=false`; then it creates or updates only the item named in the
call, and never deletes.

With the operator switch `KRUSGRAPH_CONFIRM_WRITES` set, `dry_run=false` also needs a yes tied to a dry run: a short form
in a client that can show one, or else the `confirm_token` that the dry run carried. A token that is missing, expired or
made for other arguments answers kind `confirm_needed`, and nothing is written. The switch is off by default. More:
[Confirmed writes in the repository]({{GITHUB}}/blob/main/docs/CONFIRM-WRITES.md).

**The data path.** {{ACCESS_PLANNING}} `validate_plan` and `suggest_relationships` check keys and references against
the rows in Fabric with counting queries and return only the counts. {{ACCESS_CHECKS}} `sample_rows` returns up to 20 example rows of one table, and `query_graphql` returns the results you ask
for. `describe_backend`, `plan_drift`, `app_starter` and `lineage` read the definitions of items in the workspace.

Requested samples and query results pass through {{PRODUCT}} on their way to your MCP client. They are not kept after
the request. Names and counts are kept only in the background operations of the Krusgraph item in Fabric and of the guided chat on {{DOMAIN}}
(two days) and in the guided path's decisions (four hours): [the details](/privacy#background-operations-and-the-guided-path).
Your access tokens, and the Fabric and SQL tokens exchanged on your behalf, are held in memory only, never written to
disk or logs.{{#IF CLIENT_REGISTRATION}}

When your client signs in at {{CONNECT_URL}} (the address given for Claude's connector dialog and for other MCP
clients, signing in through {{DOMAIN}}/oauth), three things are kept encrypted (AES-256-GCM, under a key of the
service's own) in {{REGISTRATION_WHERE}}:

- the Microsoft tokens of a sign-in, until your client collects them (at most 60 seconds);
- Microsoft's refresh token, used for as long as your client keeps renewing its access, at most 90 days from the first
  sign-in, and deleted by a sweep after that. It is never given to the client;
- after each renewal, the answer given (an access token and the next refresh token), for at most 60 seconds, so the
  client gets the same answer if it asks again.

A Claude connector added earlier at `/mcp` leaves no refresh token: Claude renews that sign-in with Microsoft itself.
Details: [the sign-in records in the privacy policy](/privacy#sign-in-from-mcp-clients-other-than-claude). Apart from
those sign-in records, the background operations of the editor and of the guided chat on {{DOMAIN}} (2 days), a file downloaded from the editor
(10 minutes) and the guided path's decisions (4 hours), there is no database and no file storage.{{/IF}}{{#IF NO_CLIENT_REGISTRATION}} Claude renews its sign-in with Microsoft itself,
so the service holds no refresh token. There is no database and no file storage.{{/IF}}

Each tool call leaves an anonymous usage record (the tool, how the call ended, how long it took), and the service
writes technical logs. Details: [privacy policy](/privacy).

**Where the answers go.** Hosted or self-hosted, the AI client receives the tools' answers:

{{ACCESS_FLOWS}}

**Server-wide switches.** A server you run yourself (hosted or local) has two settings. Both are off by default:

- `KRUSGRAPH_READ_ONLY=1` leaves out the tools that create or change something in Fabric.
- `KRUSGRAPH_NO_ROW_VALUES=1` leaves out `sample_rows` and removes row values from the other answers. Names and counts
  stay.

A tool that is left out is not in the tool list. `/healthz` names the mode the server runs in.

**Personal data and sensitivity labels.** A column whose name looks like personal data is flagged by one rule per
pattern, from the name alone and never from the values:

- P1, a person's name: `first_name`, `last_name`, and `name` in a table that holds people, such as customers or
  employees;
- P2, e-mail; P3, telephone;
- P4, national identity number, such as `personnummer`;
- P5, address: street, postal code, and the city in a table of addresses or people;
- P6, birth date.

By default `sample_rows` returns these values as `***`, with a notice naming the rule. `answer_query_draft` and
`gold_views_draft` leave the columns out (the key stands in), and the silver notebook masks them in its quarantine
table. `show_personal_data=true` shows them; your own Fabric permissions still decide what you can read.

When Fabric returns a Microsoft Purview sensitivity label on the source item, `sample_rows` and `validate_plan` name
it. Fabric gives only the label's id, and a label covers the whole item, so the column rules still decide what is
masked.

### Cold start, and `min_replicas` if you run it yourself

If the hosted service has been idle, the first request may take longer while Azure starts the container. If that
request times out, try again after a short pause. If the problem continues, check the error message or
[get help](/support).

If you run the server yourself with `deploy/krusgraph.sh`, `min_replicas` in `deploy/krusgraph.json` decides whether it
scales to zero:

- `0` (the default): the server scales to zero when it is idle, so no instance runs while nobody calls it.
- `1`: one instance keeps running, so idle time does not cause a cold start. In exchange, that instance is always on.

A new revision or a restart can still delay a request. The change takes effect with `--update`. A container on a VM or
in Docker does not scale to zero.

### Stop using Krusgraph

For IT: how to take {{PRODUCT}} out of your organisation, what remains in your Fabric afterwards, and what Kruse Consulting AB keeps and how to ask us to delete it.

Each step stands on its own; do the ones that fit. Nothing here needs us, except taking your tenant off the workload's
list. The Microsoft steps below were read on Microsoft Learn on 4 December 2026; Microsoft may change its menus.

#### Revoke consent, or remove the enterprise application

{{PRODUCT}} has two Microsoft Entra apps: the {{PRODUCT}} app that the MCP connector signs in with, and the workload app
of Krusgraph for Fabric. Both appear in your tenant under **Enterprise applications** once someone has consented. Both
ask for delegated permissions only ([What it accesses](/docs/hosting-and-permissions/what-it-accesses)).

- **Revoke the admin consent.** As at least a Cloud Application Administrator, in the
  [Microsoft Entra admin center](https://entra.microsoft.com): **Entra ID → Enterprise apps → All applications**, choose
  the app, **Permissions**, the **Admin consent** tab, then **…** on each permission and **Revoke permission**. Consent
  that single users gave themselves is on the **User consent** tab and is revoked with Microsoft Graph or PowerShell,
  not in the portal. Revoking does not stop someone from consenting again; Microsoft's page links to how to block that.
  Source: [Review permissions granted to enterprise applications](https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/manage-application-permissions),
  read 4 December 2026.
- **Or delete the enterprise application.** Same place: choose the app, **Properties**, **Delete**, **Yes**. Microsoft
  keeps a deleted enterprise application in a suspended state for 30 days, when it can be restored, and then deletes it
  for good. Microsoft suggests deactivating it instead if you may need it again. Source:
  [Delete an enterprise application](https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/delete-application-portal),
  read 4 December 2026.

After either step no new tokens are issued for the app. A token already issued runs out within 60 to 90 minutes
([Security and data](/trust#how-to-revoke-access)). {{PRODUCT}} holds no refresh token from Claude's sign-in, and for
other MCP clients revoking the app ends every renewal ([privacy policy](/privacy)).

#### Remove the {{PRODUCT}} item and the workload from Fabric

- **The {{PRODUCT}} item.** Delete it in its workspace as you delete any Fabric item. Its plan, your decisions and the
  ids of what it built are stored in the item's own definition in your workspace, so they go with it.
- **What it built.** Every item {{PRODUCT}} built is an ordinary Fabric item, and deleting the {{PRODUCT}} item leaves
  them in place. Delete the ones you no longer want yourself, or, before you delete the item, use **Delete from Fabric**
  on its data product page: a dry run lists what it would remove, you type the data product's name, and it removes only
  items that this item built, never a lakehouse, a warehouse or a table.
- **The workload in a capacity.** If someone added the workload to capacities in the Workload Hub, choose
  **Manage capacities**, clear every capacity and choose **Update**. Source:
  [Add a Microsoft Fabric workload](https://learn.microsoft.com/en-us/fabric/workload-development-kit/more-workloads-add),
  section "Add and remove workloads", read 4 December 2026.
- **The workload in the tenant.** A Fabric administrator turns off the tenant settings that let users add and use
  workloads not validated by Microsoft (the same settings [Krusgraph in Microsoft Fabric](/pilot/fabric) asked you to
  turn on); the workload is then hidden. To have your tenant taken off the list the workload was published to, write to
  {{CONTACT}}: the engine stops answering your tenant at once.

#### Disconnect the connector in Claude

Each person removes it in their own client. In Claude: **Customize → Connectors → Yours**, choose {{PRODUCT}}, and
disconnect or remove it. Claude then stops calling {{PRODUCT}}. In VS Code and other MCP clients, delete the
{{PRODUCT}} entry from the client's MCP configuration (for VS Code, `mcp.json`).{{#IF CLIENT_REGISTRATION}} An approval
you gave such a client on {{DOMAIN}} is kept for 180 days; write to {{CONTACT}} to have it withdrawn sooner.{{/IF}}

#### What remains in your Fabric and your repository

- The items {{PRODUCT}} built (notebooks, views, a pipeline, a semantic model, a report, an API for GraphQL, an
  ontology, a data agent) are ordinary Fabric items in your workspace. They keep running without {{PRODUCT}} until you
  delete them.
- Review files from `review_plan` and item files from `export_item_definitions` are in your own repository, if you
  committed them. {{PRODUCT}} sends them to no Git provider and cannot remove them.
- Microsoft Entra keeps its own sign-in logs in your tenant, under your organisation's settings.

#### What Kruse Consulting AB keeps, and how to ask for deletion

From the [privacy policy](/privacy), [Security and data](/trust) and the
[BCDR plan]({{GITHUB}}/blob/main/docs/BCDR.md):

- **Table contents:** none. Sample rows and query results pass through memory to your client and are not kept.
- **Access tokens:** in server memory only, until shortly before they expire; never written to disk or logs.
- **Records in our Azure Table Storage (Sweden Central):** {{#IF CLIENT_REGISTRATION}}sign-ins at `/mcp/connect` (Claude's
  connector dialog and other MCP clients), encrypted (used for 10 minutes to at most 90 days and deleted once used or by a sweep after that; Microsoft's refresh
  token is the one kept longest); approvals of such clients (180 days, your user as a keyed hash); {{/IF}}the background
  operations of the editor and of the guided chat on {{DOMAIN}}, such as a check or a Create (2 days: item, table and column names, states,
  counts and Fabric's messages, you as a hash); a file downloaded from the editor (at most 10 minutes); the decisions of
  the guided path (4 hours). [What is in them, and when they are deleted](/privacy#background-operations-and-the-guided-path).
- **Usage records and technical logs:** a usage record holds the tool, how the call ended and how long it took, with no
  user id and no table contents; what the logs hold and how long they are kept is on
  [For your IT department](/it#stored). Daily totals (calls and errors per tool, and how many organisations and users,
  counted by salted hashes that are dropped after 35 days) are kept 400 days.{{#IF ORG_LOG}}
- **A row per organisation that signs in,** under its Microsoft Entra tenant id: days of first and latest use, the number
  of tool calls, the latest error kind, and people as salted hashes that are deleted after 30 days. The row is deleted
  180 days after the organisation's latest day.{{/IF}}

Each of these expires by itself.{{#IF CLIENT_REGISTRATION}} A refresh token kept for a sign-in at `/mcp/connect` stops
working when your administrator removes the consent or revokes your sessions in Microsoft Entra ID: Microsoft refuses
its next renewal, and the record is deleted then. Disconnecting the connector alone leaves it, encrypted and unused,
until it expires.{{/IF}} To have something deleted sooner, or to ask what we hold about you, write to
{{CONTACT}}; the privacy policy promises an answer within one month. Deleting log lines before they age out is not
yet a stated service ([Security and data](/trust), question 13).

## Tool reference

The status words, then each tool: what it reads, returns or changes.

### Test status

{{PRODUCT}} is a preview service. A tool or item without a word below is available; otherwise one of these plain words
says what to expect:

- **experimental**: unit-tested; use it with care and check what it made.
- **draft**: returns a draft or files and creates nothing in Fabric.
- **available when enabled by the operator**: needs a permission the hosted app does not request. No tool has this
  today: the app has every permission the tools use ([What it accesses](#what-it-accesses)), except the drift
  monitor's schedule (`DataPipeline.Execute.All`), which is why `create_drift_monitor` has `schedule=false` by default.
- **planned**: not available yet, such as the Claude plugin's listing in Anthropic's directory (see *For agents*).

Krusgraph for Fabric, the Krusgraph item, is in public preview: it creates a semantic model, a report, an
ontology, an API for GraphQL, a pipeline, notebooks, a data agent and an App (Rayfin, preview), and its outputs are
covered by unit tests against test doubles of Fabric. {{PRODUCT}} is published in the
[MCP Registry](https://registry.modelcontextprotocol.io/v0.1/servers?search=com.krusgraph%2Fkrusgraph) as
`com.krusgraph/krusgraph`.

### Overview: tools, functions and clients

Each tool, each function outside the hosted tools, and each client, with its status and where it runs: *hosted*
(krusgraph.com), *local* (the stdio server `fabric-backend-mcp` on your machine), *local demo* (`fabric-backend demo`)
or *library* (the Python package in your own scripts or notebooks). Generated from the same source as the tool table
below and the server's instructions.

{{OVERVIEW_TABLE}}

### Tools

Your MCP client may list fewer tools than this table: by default the hosted server lists only the
{{DEFAULT_TOOL_COUNT}} tools of the guided path ({{DEFAULT_TOOLS}}), and every other tool here is still registered,
answers when it is called by name, and is listed when the operator sets `KRUSGRAPH_ADVANCED_TOOLS=1`.
[Example calls](#example-calls) shows one call and part of its answer for each tool that runs on the synthetic shop
sample.

All tools take the workspace by id or display name. `schema` defaults to `dbo`; `keys` overrides a table's key
(`{"order_items": ["order_id", "line_no"]}`), `confirmed` adds relationships the rules did not make
(`[{"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}]`),
`tables` limits what is built. A `confirmed` entry can also name the relationship's two GraphQL fields: `field_name`
on the source (`"address"`: `orders.address`) and `reverse_name` on the target (`"orders"`: `addresses.orders`); without
them the rules name the fields (`ship_to` and `orders_as_ship_to` here). When an API of that name exists, `create_backend`
and `plan_drift` keep the field names it already has for the same relationship (the same columns in the same direction)
unless `confirmed` names them otherwise, and their `keep_with_confirmed` entries carry both names.

| Tool | Status | What it changes | Does | Arguments |
| --- | --- | --- | --- | --- |
| `start` | {{status}} | {{changes}} | Start Krusgraph: where you are on the five steps (Your data, Check, Decide, Dry run, Create; `step` is `data`, `check`, `decide`, `dry_run`, `create` or `done`), what was chosen, and the next step as a call of one of the tools below; writing only after the dry run and a second confirmation of the names; `sample=true` for the synthetic shop; `sync_sql_endpoint=true` at Check syncs a lakehouse's SQL endpoint first, only when asked | `workspace`, `source`, `schema`, `step`, `plan`, `create`, `confirm`, `sample`, `sync_sql_endpoint` |
| `list_workspaces` | {{status}} | {{changes}} | the workspaces the signed-in account can see, with id, name and capacity | — |
| `list_sources` | {{status}} | {{changes}} | lakehouses, warehouses, SQL databases, Snowflake databases, mirrored databases and catalogs in the workspace, plus existing API for GraphQL items | `workspace` |
| `list_tables` | {{status}} | {{changes}} | tables and columns with types in one schema; `tables` narrows to names or patterns (`["sales_*"]`), `detail` is `auto` (full up to 60 tables, then the column count per table), `full` or `summary`; for a lakehouse, `table_gap` names tables the SQL endpoint does not show yet and why, and `sync_sql_endpoint=true` syncs the endpoint before reading, only when asked | `workspace`, `source`, `schema`, `tables`, `detail`, `sync_sql_endpoint` |
| `plan_backend` | {{status}} | {{changes}} | inferred keys and relationships, each with its rule, ambiguous columns, keyless tables, suggested composite keys, the names read through the synonym table (`synonyms`), a Mermaid ER diagram; rule R5 counts code and role columns the names left unlinked against the rows (the first {{R5_SAMPLE}} distinct values per candidate, at most {{R5_MAX_QUERIES}} counting queries; `counted_in_rows` says what it took and what was left); `tables` narrows the answer to names or patterns while the plan is still made from the whole schema, `detail` is `auto` (full up to 60 tables, then one line per key and relationship without field names or diagram), `full` or `summary`, `mermaid=false` leaves the diagram out; every answer stays under 60 000 characters and says when it was cut | `workspace`, `source`, `schema`, `keys`, `confirmed`, `tables`, `detail`, `mermaid`, `drawio`, `csn_path` |
| `validate_plan` | {{status}} | {{changes}} | checks the plan against the rows: is each key unique and free of NULLs, does every reference find its target (orphan count); one small counting query per key and relationship over the whole table, up to `max_items` of them (default {{VALIDATE_MAX_ITEMS}}; the summary says when fewer than the plan has were checked); returns counts and a verdict, no row values; by default a summary (totals, and every failing or not-counted check in full), `detail="full"` for every check; `fixes=true` adds a proposed fix per finding ([Fix data issues](#fix-data-issues)) and applies nothing; `query` checks an agent's SELECT against the plan ([Check SQL from an agent](#check-sql-from-an-agent)); `ossie` takes the text of an Ossie file or a Fabric semantic view and counts the keys and links it declares ([Ossie and Krusgraph](/docs/build-from-a-plan/ossie-and-krusgraph)) | `workspace`, `source`, `schema`, `keys`, `confirmed`, `max_items`, `detail`, `fixes`, `review`, `tables`, `query`, `profile`, `sql_sums`, `resume_from`, `csn_path`, `receipt`, `ossie` |
| `sample_rows` | {{status}} | {{changes}} | the first n rows (at most 20) of one table, long text shortened, to check what a column means; columns that look like personal data come back as `***` with the rule, and the source's sensitivity label is named | `workspace`, `source`, `table`, `schema`, `n`, `show_personal_data` |
| `create_backend` | {{status}} | {{changes}} | creates the API for GraphQL item with nested relationships, or updates the item of that name in place, keeping the field names it has for the same relationships; refuses an update that would drop relationships the API has unless `allow_removals=true`, and names the `confirmed` entries (with `field_name` and `reverse_name`) that keep them; returns the endpoint and the two portal steps; `dry_run=true` (default) returns what would be created or updated instead; it does not run `validate_plan` | `workspace`, `source`, `name`, `schema`, `writable`, `keys`, `confirmed`, `tables`, `allow_removals`, `dry_run`, `check` |
| `describe_backend` | {{status}} | {{changes}} | types, fields and relationships of an existing API for GraphQL item, in the names a query uses, read from its definition (no introspection needed) | `workspace`, `api` |
| `query_graphql` | {{status}} | {{changes}} | runs a read-only GraphQL query against an API (name or id); mutations are refused; with `question`, `tables` and `source` instead of `query` it builds the query `answer_query_draft` suggests, runs it, and shows it beside the result | `workspace`, `api`, `query`, `variables`, `question`, `tables`, `source`, `schema` |
| `rayfin_connector` | {{status}} | {{changes}} | Rayfin (Fabric Apps) connector entity classes and `schema.ts` | `workspace`, `source`, `connector`, `schema`, `keys`, `confirmed`, `tables`, `relationships`, `auth` |
| `ontology_draft` | {{status}} | {{changes}} | the plan as a Fabric IQ ontology (preview) draft: summary, binding checklist, a Turtle file for the portal import, the item definition | `workspace`, `source`, `name`, `schema`, `keys`, `confirmed`, `tables`, `silver_schema` |
| `semantic_model_draft` | {{status}} | {{changes}} | a Power BI semantic model in TMDL (`definition/` files) with suggested measures (the row count of each fact table, sums only where `summarizeBy` sums, each with its reason) and a calendar marked as the date table when fact tables have date columns: one Direct Lake table per source table on the SQL analytics endpoint, relationships with cardinality and one active path per table pair, keyless tables unrelated, `README.generated.md` with every decision to check; unit-tested against Microsoft's sample definitions | `workspace`, `source`, `name`, `schema`, `keys`, `confirmed`, `tables`, `validate`, `silver_schema` |
| `join_path` | {{status}} | {{changes}} | the shortest chain of relationships between two tables with the rule per hop and a ready T-SQL `SELECT … JOIN …`; equally short paths all listed, with `choose` at the top when they mean different things (`role`, words of your question such as "ship to" or "payer", puts the path that carries them first); a pack link that holds only for some rows is walked after the plain ones and marked `conditional`, its condition in the `ON`; a path that goes up to a shared row and down again is marked `fan_out`, and where the plan held back the direct link (VBPA to VBAK) that link leads with its caveat and the fan-out path is not offered; `safest` refers to the first path when it is the same one, and `coverage` covers the two tables and the links on the paths; with no path, which relationship is missing as a `confirmed` entry | `workspace`, `source`, `start`, `end`, `schema`, `keys`, `confirmed`, `role` |
| `data_dictionary` | {{status}} | {{changes}} | hand-over documentation in Markdown: tables, columns and types, keys and relationships with rules, keyless and ambiguous items, the ER diagram, an empty Description column; `validate=true` adds the counts from `validate_plan`; `tables` (names or patterns) documents one part of a large schema at a time, with the roles and subject areas of the whole schema, and an answer over 60 000 characters is cut on a line and says so; `comments=true` returns a notebook draft that sets empty table and column comments in the lakehouse, never overwriting one (docs/DESCRIPTIONS.md) | `workspace`, `source`, `schema`, `keys`, `confirmed`, `validate`, `max_items`, `tables`, `comments` |
| `dbt_schema` | {{status}} | {{changes}} | a dbt `schema.yml` with sources: `unique` and `not_null` on key columns, `relationships` on single-column relationships, in the syntax of the dbt documentation; composite keys noted as comments; `tables` takes names or patterns, an answer over 60 000 characters is cut and says so; `project=true` writes a whole dbt project ([Create a dbt flow](#create-a-dbt-flow)), with `fixes` as staging logic | `workspace`, `source`, `schema`, `source_name`, `keys`, `confirmed`, `tables`, `arguments_block`, `project`, `check_rows`, `quality`, `profile`, `fixes` |
| `domain_draft` | {{status}} | {{changes}} | proposed domains (candidate data products) from the plan's graph: deterministic Leiden-style communities weighted by each relationship's rule, a name and a reason per table, the relationships that cross domains (interfaces), unassigned tables, the tables it asks you to place (`questions`), and one ODCS v3.2.0 contract per domain; `domains` takes your own cut instead (`{"sales": ["orders", "order_lines"]}`), kept as given, with what it leaves open and the links that cross in `cut`; the customer's Fabric admin creates the domains | `workspace`, `source`, `schema`, `confirmed`, `check_rows`, `domains` (inferred keys) |
| `sap_pack_draft` | {{status}} | {{changes}} | which tables the SAP pack recognises (with or without a prefix such as `sap_`), their keys with `MANDT`, the order-to-cash relationships it applies with the public source of each, what it lists but does not apply (`VBFA` is many-to-many), what is missing, and the traps; optionally one export: Krusgraph keys/confirmed, Data API builder config, an extraction list with open-mirroring `keyColumns`, or dbt sources. See [SAP on Fabric](#sap-on-fabric) | `workspace`, `source`, `schema`, `keys`, `confirmed`, `variant`, `export` |
| `plan_drift` | {{status}} | {{changes}} | today's plan against an existing API for GraphQL item: new tables and columns, columns the API still maps that are gone, relationships the plan no longer supports, and whether `create_backend` with that name would change anything | `workspace`, `source`, `api`, `schema`, `keys`, `confirmed`, `tables`, `writable` |
| `create_semantic_model` | {{status}} | {{changes}} | creates a Power BI semantic model item from the TMDL draft (Direct Lake on the SQL analytics endpoint) or updates the one of that name in place; it reads two counts first (read-only): the first and last date of the columns the date table relates to, so the calendar spans the data's whole years, and whether a quantity column of a decimal type holds whole numbers, so its sum is formatted `#,0` like a row count (`read_from_rows` says what was read); `dry_run=true` (default) returns the parts and the REST call only, and when a model of that name exists, a `diff` against it (read with getDefinition): tables, columns, relationships and measures added, changed and removed, what the update removes from outside the plan called out, `diff_summary` in one line and `changes_nothing` when they match; `diff: null` with "new item" when none exists, "not compared" with the reason when it cannot be read; needs `SemanticModel.ReadWrite.All` or `Item.ReadWrite.All` | `workspace`, `source`, `name`, `schema`, `keys`, `confirmed`, `tables`, `dry_run`, `refresh`, `check`, `silver_schema`, `pipeline`, `target_lakehouse`, `roles`, `preview` |
| `create_report` | {{status}} | {{changes}} | creates a Power BI report item bound to an existing semantic model, with one page drawn from the model's own measures and columns (a PBIR definition built from the model's TMDL): cards for the row counts of business tables and the units, a clustered column chart by the date table's Year Month (or Month), a clustered bar chart by the most-referenced dimension and a table of the nearest dimension sorted by a measure with a total row; plain titles ("Orders", "Units by category"; other measures keep their names), a grid over 1280 × 720, a page title and a dated footnote, data labels, month and category slicers when those fields exist, and the Krusgraph theme (round n151); a plain SUM of a column the model does not sum, or of a header amount copied onto lines, is never drawn (`left_out` says why), and when nothing can be drawn the page is left blank; `empty_page=true` creates one blank page through Fabric's `creationPayload` and reads nothing of the model; a report of that name is left alone and the call answers `kind: already_exists`; `dry_run=true` (default) returns the REST call only; needs `Report.ReadWrite.All` or `Item.ReadWrite.All`, and `SemanticModel.ReadWrite.All` to read the model; the page with visuals was created in Fabric on 7 November 2026; its look is checked against Microsoft's published PBIR schemas | `workspace`, `model`, `name`, `empty_page`, `dry_run`, `check` |
| `create_views` | {{status}} | {{changes}} | `CREATE OR ALTER VIEW` in a schema of its own (default `krusgraph`, created if missing) on the source's SQL analytics endpoint or warehouse: one wide view per fact table with its dimensions, one per header table (`vw_orders`: each order with its customer and, once `orders.ship_to_id` is confirmed, its ship-to address), one per hard-to-read relationship; `dry_run=true` returns the SQL; needs the SQL right to create objects (Contributor) | `workspace`, `source`, `schema`, `views_schema`, `keys`, `confirmed`, `dry_run` |
| `create_data_agent` | {{status}} | {{changes}} | creates or updates a Fabric data agent through the staging REST API: the plan as instructions, the source as data source with the plan's tables selected, 5–10 question/T-SQL examples, then publishes; columns that look like personal data are left out of the instructions and the examples unless `show_personal_data=true` (the key stands in); `dry_run=true` returns instructions, examples and the calls; Agent Guard reads every example against the plan first and drops one with a doubled total or a join the plan does not cover, naming it under `agent_guard` ([How do I create a Fabric data agent from my tables?](/docs/answers/how-do-i-create-a-fabric-data-agent-from-my-tables)); `ontology=` adds an ontology of the workspace as another data source (a Fabric preview); needs `Item.ReadWrite.All` | `workspace`, `source`, `name`, `schema`, `keys`, `confirmed`, `publish`, `show_personal_data`, `ontology`, `dry_run`, `validate`, `test_questions`, `layer`, `silver_schema`, `gold_schema`, `pipeline`, `requirements`, `target_lakehouse`, `gold_lakehouse` |
| `create_ontology` | {{status}} | {{changes}} | creates a Fabric IQ ontology (preview) item from the plan or updates the one of that name in place: entity types with keys and properties, relationship types and Direct Lake-style bindings in the item's generation-2 definition; `dry_run=true` (default) returns the parts and the REST call only; needs `Item.ReadWrite.All` and Contributor on the workspace (`POST /workspaces/{id}/ontologies`, `updateDefinition`; fabric-rest-api-specs read 26 October 2026) | `workspace`, `source`, `name`, `schema`, `keys`, `confirmed`, `tables`, `dry_run`, `check`, `silver_schema`, `pipeline`, `target_lakehouse` |
| `app_starter` | {{status}} | {{changes}} | from an existing API's definition: a Lovable prompt with the data model and main views, a connection description, five GraphQL queries walking the relationships, the portal checklist, and the backend an app needs so that no secret reaches the browser: a Supabase edge function (service principal, client credentials, secrets as Supabase secrets), the frontend helper, and the per-user alternative | `workspace`, `api` |
| `app_readiness` | {{status}} | {{changes}} | what an app still needs on an existing API: types without a key, types in no relationship, write access (from the definition), whether introspection is on (one introspection query to the endpoint), and "unknown" with the portal path for what the Fabric API cannot read (permissions, the tenant setting for service principals); a next step per item | `workspace`, `api`, `semantic_model` |
| `analyze_schema` | {{status}} | {{changes}} | the plan as a graph, metadata only (`tables` and `detail` as in `plan_backend`; the summary groups tables by role and keeps the central tables, the areas by size and counts): table roles (fact, dimension, bridge, isolated) with the numbers behind them, the ten most central tables (degree, betweenness, PageRank), subject areas, cycles and table pairs with more than one path, and which relationships can be active at once | `workspace`, `source`, `schema`, `keys`, `confirmed`, `tables`, `detail` |
| `lineage` | {{status}} | {{changes}} | which objects in the workspace build on the source's tables: GraphQL APIs (from their definition), semantic models (from their TMDL definition), views on the SQL analytics endpoint (`INFORMATION_SCHEMA.VIEW_TABLE_USAGE`), data agents (named in their definition, marked as not certain); a graph of tables and objects, the objects per table, the tables used by nothing, the items that could not be read; with `table`, what a change to it reaches | `workspace`, `source`, `schema`, `table`, `format`, `runs` |
| `silver_notebook_draft` | {{status}} | {{changes}} | a Fabric notebook (PySpark) that builds silver tables from a lakehouse's tables: de-duplicated on each table's key (the latest row by `order_by` wins), every relationship checked with the rows whose reference is missing put in `krusgraph_quarantine` with the reason, Delta tables written only in `silver_schema`, each step commented with its rule; re-runnable; `fixes` applies the fixes accepted from `validate_plan(fixes=true)` and adds a table of counts per fix. The steps and the notebook source | `workspace`, `source`, `schema`, `silver_schema`, `order_by`, `keys`, `confirmed`, `tables`, `fixes`, `show_personal_data` |
| `create_silver_notebook` | {{status}} | {{changes}} | creates that notebook in the workspace, attached to the lakehouse, or updates the one of that name; creating runs nothing; `dry_run=true` (default) returns the notebook and the call; needs `Notebook.ReadWrite.All` or `Item.ReadWrite.All` (fabric-rest-api-specs `notebook/swagger.json`) | `workspace`, `source`, `name`, `schema`, `silver_schema`, `order_by`, `keys`, `confirmed`, `tables`, `fixes`, `dry_run`, `show_personal_data`, `target_lakehouse` |
| `drift_monitor_draft` | {{status}} | {{changes}} | a notebook and a pipeline that every night read the lakehouse's schema, compare the plan with the last saved one (the `plan_drift` and `lineage` logic as a library), save the new plan in `krusgraph.plans`, and, when something changed, have the pipeline's Office 365 Outlook activity e-mail a short summary to `alert_email` (default: your own address from your sign-in; `"off"` for none; your Fabric sends it, {{PRODUCT}} never does), with a webhook (Teams or Power Automate) as an option; plus the daily schedule; the notebook installs the library at the tag of the server's version unless `library_ref` names another tag, a commit or `main` | `workspace`, `source`, `schema`, `name`, `at`, `time_zone`, `library_ref`, `alert_email` |
| `create_drift_monitor` | {{status}} | {{changes}} | creates or updates that notebook and pipeline and, with `schedule=true`, adds the daily schedule unless one at that time exists (`schedule=false` is the default, as the hosted app does not request `DataPipeline.Execute.All`); no secret anywhere and no e-mail sent when it builds (the Outlook activity is created Inactive until you choose its connection, unless `alert_connection` names one); `dry_run=true` (default) returns the items and the calls; needs `Notebook.ReadWrite.All` and `DataPipeline.ReadWrite.All` (or `Item.ReadWrite.All`), and `DataPipeline.Execute.All` (or `Item.Execute.All`) for the schedule | `workspace`, `source`, `name`, `schema`, `at`, `time_zone`, `library_ref`, `schedule`, `dry_run`, `health_model`, `product`, `plan_id`, `alert_email`, `alert_connection` |
| `answer_query_draft` | {{status}} | {{changes}} | a question in Swedish or English about the given tables as T-SQL over the safest join path (each step with its rule), and with `api` as GraphQL in that API's field names, or why GraphQL cannot answer it; reads counts, sums, averages, "per"/"för varje" groupings, top N and "latest", and lists what it assumed; runs nothing; columns that look like personal data are left out unless `show_personal_data=true` (the key stands in) | `workspace`, `source`, `question`, `tables`, `schema`, `api`, `keys`, `confirmed`, `show_personal_data` |
| `verify_build` | {{status}} | {{changes}} | what was built, read back and compared with the dry run, by rules, not by AI (read-only): each item named in `items` is read back with getDefinition and compared with its dry run, built again from the same plan: a semantic model's tables, columns (combined key columns among them), relationships (active or inactive, cardinality) and measures with the table each sits on; a report's visuals; an ontology's entity types, keys, relationship types and data bindings; an API for GraphQL's types, fields and relationships; a pipeline's steps and its three notebooks. A report's cards are counted again from the rows with one SQL statement each and put beside the model's own number (a DAX query, when Power BI answers; otherwise the figure is shown and the line says not checked). Flags a header's amount summed once per line (a doubled total), a model never refreshed, a pipeline never run, an ontology without a graph item and an App still empty, each with the one action that fixes it. One line per item: verified, differs, or not checked with the reason; never "verified" for what it could not read; within the call's time budget. A source in another workspace than the build: `workspace` is where the items are, `source_workspace` where the source is; silver and gold are read in the build workspace's lakehouse the notebooks are attached to in the Model editor, else its first by name, as Create chose. A semantic model whose tables read the gold schema is compared with the dry run of a build with gold views (the model on the gold views), not with the model on the source. A pipeline's activities are compared with the dry run also when its notebooks' dry run cannot be rebuilt. When Power BI refuses the refresh history or a DAX query for a missing permission, the answer carries `consent` (kind consent, scope `Dataset.Read.All`, the Entra steps in docs/SCOPES.md) | `workspace`, `source`, `items`, `schema`, `keys`, `confirmed`, `tables`, `silver_schema`, `source_workspace` |
| `publish_catalog` | {{status}} | {{changes}} | a OneLake catalog entry for each data product the plan proves (CA1): a product card with a plain description, the owner you name, the proposed domain, tags, the ODCS contract, glossary terms from the ontology's entity names, the row-check evidence ("6 of 6 keys unique, 0 orphan rows, checked 17 Nov 2026") and the quality rules that follow from it; then the diff of what it would write as you (Update Item descriptions on items Krusgraph built or with none; existing tags added, never removed) with a confirm value and the undo calls, and handover files for what needs a Fabric admin (tags, domains), a workspace admin (assign the workspace to a domain), a Purview steward (being retired by Microsoft) or a reviewer (endorsement: never set by Krusgraph). Dry run by default; writes only with the confirm and in a workspace the operator allows (`docs/CATALOG-ACCELERATOR.md`) | `workspace`, `source`, `schema`, `items`, `owner`, `check_rows`, `dry_run`, `confirm` |
| `suggest_relationships` | {{status}} | {{changes}} | columns that could point at another table's key but are in no relationship, ranked by name, type and triangular closure, the best `check` counted against the data (inclusion share, distinct values); each with a ready `confirmed` entry; suggests only, never applies | `workspace`, `source`, `schema`, `keys`, `confirmed`, `check` |
| `compare_semantic_model` | {{status}} | {{changes}} | an existing semantic model (name or id) against the plan: relationships the model lacks, ones a rule or the data contradicts (with the rule or the count), other cardinality, filters in both directions, active against inactive, links the plan lacks (with a `confirmed` entry), columns summed that the `summarizeBy` rule would not sum, suggested measures it lacks; reads the model's TMDL through Fabric's getDefinition (needs `SemanticModel.ReadWrite.All` or `Item.ReadWrite.All`), or `tmdl` from a PBIP folder or Git, which needs nothing; `check_data=true` counts against the rows | `workspace`, `source`, `model`, `schema`, `keys`, `confirmed`, `check_data`, `max_items`, `tmdl` |
| `directlake_move_draft` | {{status}} | {{changes}} | what blocks moving an Import semantic model to Direct Lake on the source: each table straight over, to redo (a calculated column, a calculated table that reads model tables, a Power Query transformation, an auto date/time table, a binary column, a column the source table lacks) or missing from the lakehouse, each reason with its Microsoft Learn rule; relationships with a date-part join or differing data types; measures listed unchanged and flagged when they use a table being redone. Reads the model's TMDL as `compare_semantic_model` does; no rows, and it changes neither the model nor its reports | `workspace`, `source`, `model`, `schema`, `tmdl` |
| `gold_views_draft` | {{status}} | {{changes}} | materialized lake views in Spark SQL for a lakehouse with schemas: one wide view per fact table in `gold_schema` over the silver tables, joined over the safest many-to-one paths, with a `CONSTRAINT … CHECK … ON MISMATCH DROP` rule for the fact's key and the relationships' rules in the SELECT's WHERE, each commented with its rule; each join key appears once, under the referencing column's name; personal-data columns left out unless `show_personal_data=true`; the notebook that creates them | `workspace`, `source`, `schema`, `silver_schema`, `gold_schema`, `keys`, `confirmed`, `tables`, `show_personal_data` |
| `create_gold_views` | {{status}} | {{changes}} | creates that notebook in the workspace, attached to the lakehouse, or updates the one of that name; the views are created when the notebook runs, and it stops before a source table, a silver table or any table it did not create; `dry_run=true` (default) returns the views, the notebook and the call; needs `Notebook.ReadWrite.All` or `Item.ReadWrite.All` | `workspace`, `source`, `name`, `schema`, `silver_schema`, `gold_schema`, `keys`, `confirmed`, `tables`, `show_personal_data`, `dry_run`, `target_lakehouse`, `gold_lakehouse` |
| `create_pipeline` | {{status}} | {{changes}} | creates or updates the silver and gold notebooks, a check notebook and a data pipeline that runs them in that order and stops on a failed check, as `export_item_definitions` drafts it with `items=["pipeline"]`; it neither runs nor schedules the pipeline; `dry_run=true` (default) returns the definitions and the calls; needs `Notebook.ReadWrite.All` and `DataPipeline.ReadWrite.All` (or `Item.ReadWrite.All`) | `workspace`, `source`, `name`, `schema`, `silver_schema`, `gold_schema`, `silver_name`, `gold_name`, `keys`, `confirmed`, `tables`, `show_personal_data`, `dry_run`, `run_once`, `schedule`, `confirm_jobs`, `target_lakehouse`, `gold_lakehouse` |
| `export_item_definitions` | {{status}} | {{changes}} | what `create_backend`, `create_semantic_model`, `create_silver_notebook`, `create_drift_monitor` and `create_gold_views` would create, as folders in Fabric's Git format (`<name>.<type>` with `.platform` and the definition files), plus `create_views`' T-SQL as a script (Fabric's Git integration does not carry SQL analytics endpoint views) and a README; for your own repository, so that Fabric's Git integration or a deployment pipeline makes the change; calls no Git provider | `workspace`, `source`, `schema`, `items`, `names`, `keys`, `confirmed`, `tables`, `silver_schema`, `gold_schema`, `views_schema`, `writable`, `show_personal_data`, `check_rows` |
| `review_plan` | {{status}} | {{changes}} | the plan with the decisions made about it and its checks as one JSON file for your own repository, plus a short Markdown report and what needs attention: each key and relationship with a review status (proposed, accepted, rejected, open, with a reason) and, apart from it, a check status (not checked, passed, failed, stale); `validate=true` records `validate_plan`'s counts with the time; `previous` takes an earlier file, applies its corrections again, lists what changed in the schema and marks checks on changed tables stale; `ossie=true` gives the plan as an Ossie file instead; names, types, rules, decisions and counts only, never row values or credentials | `workspace`, `source`, `schema`, `keys`, `confirmed`, `decisions`, `previous`, `validate`, `tables`, `max_items`, `ossie` |
| `qlik_plan` | {{status}} | {{changes}} | a Qlik load script, given as text, read as tables, keys and associations by fixed rules: which table each association points at, each synthetic key in one of five cases (one field links, a combined key, two facts sharing dimensions, a person decides, not decided), circular references, a proposed star schema, and `plan.keys` and `plan.confirmed` to pass to the planning and building tools; every statement not read is listed with its line; with `workspace` and `source` the keys and links are counted in the landed tables, otherwise nothing is counted and nothing in Fabric is read; no connection to Qlik, no AI model, the script is not run and not kept after the call; unit-tested on synthetic and public load scripts | `script`, `workspace`, `source`, `schema`, `tables`, `detail` |
| `qlik_measures_draft` | {{status}} | {{changes}} | Qlik master measures or chart expressions as DAX drafts by fixed rules, each labelled `translated`, `suggested` (with the case where the number may differ from Qlik) or `not_translated` (with the reason): Sum, Min, Max, Avg, Count, Count DISTINCT, arithmetic and If are translated; set modifiers with literal values, `TOTAL` and `{1}` are suggestions; Aggr, `P()`, `E()`, searches, alternate states and dollar-sign expansion computed at run time are not translated; `script` says which table holds each field; runs no Qlik and no DAX | `measures`, `script`, `tables`, `tmdl` |
| `qlik_reconcile_draft` | {{status}} | {{changes}} | one T-SQL statement per KPI that holds the values exported from the Qlik app, computes the same KPI on the migrated tables at the same grain and returns the comparison (`qlik_value`, `new_value`, `difference`, `status`); it runs nothing: you run the statement on the SQL analytics endpoint, and with `results` (the rows it returned) the comparison is filled in; a KPI no rule covers gets no SQL and the reason, and a difference is listed as open, never explained by a guess | `script`, `kpis`, `schema`, `tolerance`, `results`, `tables`, `confirmed` |
| `analysis_plan` | {{status}} | {{changes}} | which of ten SAP order-to-cash analyses (forecasting, RFM, ABC/XYZ, cohorts, margin, DSO, OTIF, price, credit risk, returns) the schema's data supports, by deterministic rules over the plan and counts of the rows (never a value; no AI): per analysis readiness (ready, partial, missing), a score, "Recommended because …", what is missing, the tables and columns it uses and the next step; `land_next` names the tables that would unlock the most | `schema`, `profile`, `weights`, `document_types`, `max_items`, `keys`, `confirmed`, `workspace`, `source` |
| `analysis_notebook_draft` | {{status}} | {{changes}} | a PySpark notebook for A7 (forecasting), A8 (RFM segmentation) or A3 (ABC/XYZ), wired to the tables `analysis_plan` found: its reason, a data check against the plan's counts, and the analysis with Fabric Data Science's features (MLflow experiments, AutoML for A7, k-means for A8); it writes one table in `output_schema` when you run it. Creates nothing and runs nothing | `analysis`, `schema`, `output_schema`, `weights`, `document_types`, `keys`, `confirmed`, `workspace`, `source` |
| `semantic_view_draft` | {{status}} | {{changes}} | the plan as a Fabric semantic view (preview): one YAML file for the lakehouse folder `Context/Semantic Views/<name>/` with a dataset per table, the semantic model draft's active relationships whose one side `validate_plan` counted unique (one column per side; the rule and the counts as comments) and the row count of each fact table as a DAX metric; links on composite keys are listed under `needs_key_column` with the silver column that fixes each; with `silver=true` the datasets are the silver tables and those links relate on the combined key columns the silver step writes, so the silver notebook must run before the view is published. Writes nothing to OneLake and publishes nothing; docs/SEMANTIC-VIEWS.md | `workspace`, `source`, `name`, `schema`, `tables`, `validate`, `show_personal_data`, `silver` |
| `requirements_draft` | {{status}} | {{changes}} | a pasted requirements list (for example the list Copilot summarised in a Copilot Workspace; nothing is read from the Workspace) matched to the SAP order-to-cash tables, joins and measures by fixed word lists and the SAP pack's names (no AI): per requirement answerable now, answerable with a trap (a header amount that repeats on every line, a join with rows that point at nothing), missing data (which table or field) or unclear (one question), with the counted evidence and a T-SQL query per answerable one, each with its id; the ids travel to `create_data_agent` (`requirements=`, as example queries) and the tables to `gold_views_draft` and `semantic_model_draft`. On a plan with no SAP table, general rules write a count, a sum or an average per table, column, day, month or year over `answer_query_draft`'s join path. Each word no rule reads (a budget, last year, why, a forecast ...) is named on a line "not read: ...", and that requirement gets no query. `sample=true` runs it on the synthetic SAP demo, offline. `source_plan=true` adds the source plan: the SAP objects the list needs (key, columns, delta and personal-data columns, a proposed load type, the requirement or SAP rule that needs each, and CDS views only where the SAP pack names one), each landed, partial or missing, and with `validate=true` a fulfilment check from the counted rows: per requirement and per SAP rule ready or blocked, with the gap that blocks it; and landing drafts the customer runs: an SAP Datasphere checklist with the documented command-line commands for a replication flow into ADLS Gen2 (no flow definition file: its schema is not publicly documented), and a table list for any extraction tool with `keyColumns`, delta and personal-data columns; experimental, tested on synthetic data. Never a row value; docs/REQUIREMENTS-TO-FABRIC.md | `requirements`, `workspace`, `source`, `schema`, `validate`, `sample`, `source_plan` |
{{#IF MATCH_RECORDS_ON}}| `match_records` | {{status}} | {{changes}} | the same records (customers) in two or three tables, in one lakehouse or in lakehouses and warehouses of one workspace, counted on a key normalised by rules N1-N4: matched, only in one side, duplicated within a side, and conflicts on the compare columns you name, per pair and for all sides, each count with its SQL and a few masked example keys; nothing is merged, fuzzy-matched or written. `sample=true` runs it on the synthetic CRM, ERP and MDM customers, offline; [Match records across systems](#match-records-across-systems) | `sides`, `workspace`, `entity`, `sample`, `show_personal_data` |
{{/IF}}{{#IF REPO_HINTS_ON}}| `analyze_repo` | {{status}} | {{changes}} | a repository's dbt schema files (`unique`, `not_null`, `relationships`, `accepted_values`, sources, exposures) and TMDL relationships, passed as text, read for the keys and links they declare, each with its file and line; with `workspace` and `source` the names are matched to the source's tables; the answer is hints for `plan_backend`; it runs nothing, renders no Jinja and keeps nothing, and the answer holds names and line numbers, never the files' text; [Tools an operator switch registers](#tools-an-operator-switch-registers) | `files`, `workspace`, `source`, `schema` |
{{/IF}}{{#IF MIGRATION_TOOLS_ON}}| `migration_plan` | {{status}} | {{changes}} | a Snowflake or Databricks schema's metadata export (the CSV files of docs/MIGRATE-DATABRICKS-SNOWFLAKE.md section 2), passed as text, planned for Fabric: per table and view the target and how it can land, the column types and security that do not carry over, each view's SQL against Fabric T-SQL by fixed rules, and the declared keys and links as candidates, declared and not counted; the answer holds the counting query to run in the source and the next steps; it reads nothing in Fabric and creates nothing; [Tools an operator switch registers](#tools-an-operator-switch-registers) | `export`, `source_system`, `source_schema`, `target`, `detail` |
{{/IF}}{{#IF MIGRATION_TOOLS_ON}}| `migration_compare` | {{status}} | {{changes}} | the source's counts before a migration (the result of `migration_plan`'s counting query, passed as CSV) next to the same counts on the landed tables in Fabric, read with your own sign-in: rows, the key's distinct values and NULLs, totals of number columns, orphans per declared link, and `validate_plan`'s checks of the declared keys and links; the answer lists the differences; only counts and sums, never row values, and equal counts do not prove equal values; [Tools an operator switch registers](#tools-an-operator-switch-registers) | `workspace`, `source`, `export`, `source_system`, `before`, `schema`, `source_schema`, `detail` |
{{/IF}}{{#IF CHANGES_ON}}| `propose_change` | {{status}} | {{changes}} | checks one change to a data product (a key, a link, a column) by rules and answers a question, a refusal with its reason, or the diff: the plan, the items it would change with a unified diff each, the numbers, and a `confirm` value for `apply_change`; it writes nothing; [Tools an operator switch registers](#tools-an-operator-switch-registers) | `workspace`, `source`, `change`, `schema`, `applied`, `confirmed` |
{{/IF}}{{#IF CHANGES_ON}}| `apply_change` | {{status}} | {{changes}} | applies a change `propose_change` showed: it proposes the change again and, with `dry_run=false` and the proposal's `confirm`, updates in place only the items the diff marks (notebooks, the pipeline, run once when rows change, and the semantic model, then a refresh), then compares what it wrote with the diff by rules; `dry_run=true` (default) returns the diff and the calls; it never deletes and writes only items {{PRODUCT}} made; [Tools an operator switch registers](#tools-an-operator-switch-registers) | `workspace`, `source`, `change`, `schema`, `applied`, `confirmed`, `confirm`, `dry_run` |
{{/IF}}{{#IF INGEST_PLAN_ON}}| `ingest_plan_draft` | {{status}} | {{changes}} | a plan to get the data a need reads into Fabric: per system the objects and keys, the route by rules I1-I8 with its reason, who does what first and the credentials the customer creates; it calls no system and creates nothing; [Tools an operator switch registers](#tools-an-operator-switch-registers) | `need`, `systems`, `has`, `landed` |
{{/IF}}{{#IF SWEEP_ON}}| `cost_sweep` | {{status}} | {{changes}} | what runs in a workspace with no use {{PRODUCT}} can see, as one list ranked by evidence: schedules, runs, refreshes and who queries its SQL endpoints; with `source`, that one endpoint in detail; [Tools an operator switch registers](#tools-an-operator-switch-registers) | `workspace`, `source`, `days` |
{{/IF}}{{#IF SWEEP_APPLY_ON}}| `sweep_apply` | {{status}} | {{changes}} | switches off a schedule `cost_sweep` found, or back on from its receipt; `dry_run=true` (default) shows each item's change and its confirm code, and a schedule changes only with `dry_run=false` and that code in `confirmed`; [Tools an operator switch registers](#tools-an-operator-switch-registers) | `workspace`, `switch_off`, `switch_on`, `dry_run`, `confirmed` |
{{/IF}}
When a call cannot be completed, the tool answers with three fields instead of a bare failure: `error` (what
happened, in plain words), `kind` (a stable code such as `not_found`, `no_access`, `capacity`, `sign_in`,
`consent`, `schema_not_found`, `table_not_found`, `bad_input`, `timeout`, or `rate_limited` with `retry_after` in seconds when
an account or organisation makes too many calls in a short time) and `hint` (what to do next). Tokens, request
headers and stack traces never appear in these answers. A query result too large for one answer comes back as valid
JSON with every list cut to its first items and a `truncated` note saying so; page with `first:`/`after` for the rest.

**What two tool names say.** `validate_plan` counts: whether each key is unique and filled, and how many references
find no target. It does not say that the data is right. `verify_build` reads back what was built and compares it with
the dry run. The state `verified` means no difference was found in what it read; it does not say that the data or the
plan is right.
In the text a person reads, that state is said as "matches the dry run" for an item and "agrees with the rows" for a
figure. The fields a program reads keep its name: `state` is `verified` and `counts.verified` counts it. An operator who
sets `KRUSGRAPH_PLAIN_STATES=0` gets the state's name in the text too.

#### Tools an operator switch registers

The table above holds the tools the server registers as it is set by default. The tools below are registered only
when the person who runs the server sets their switch; each switch is off by default. Each of them is experimental. A
tool registered this way answers when it is called by name and is listed with `KRUSGRAPH_ADVANCED_TOOLS=1`, or after the guided path's tools
where its entry says so. The read-only address `/mcp/read` serves only the ones marked so below.

{{#IF NO_SWITCH_TOOLS}}None of these switches is set on this server, so no such tool is described here. What each switch adds is in the
repository's [table of switches]({{GITHUB}}/blob/main/docs/SWITCHES.md).

{{/IF}}{{#IF MATCH_RECORDS_ON}}- **`match_records`** (switch `KRUSGRAPH_MATCH_RECORDS=1`). Listed after the guided path's tools
  once set. Reads two or three tables that hold the same records (customers) and counts them on a key normalised by rules
  N1-N4: matched, only on one side, duplicated within a side, and conflicts on the compare columns you name, each count
  with its SQL and a few masked example keys. Creates nothing: nothing is merged or written. Served at `/mcp/read`,
  without `show_personal_data`. Example: `match_records(sample=true)`, the synthetic CRM, ERP and MDM customers, offline.
{{/IF}}{{#IF REPO_HINTS_ON}}- **`analyze_repo`** (switch `KRUSGRAPH_REPO_HINTS=1`). Reads the dbt schema files and TMDL you pass and lists the keys
  and links they declare, each with its file and line, as hints for `plan_backend`; it runs nothing and renders no Jinja.
  Creates nothing. Served at `/mcp/read`. Example: `analyze_repo(files={"models/schema.yml": "<the file's text>"},
  workspace="demo", source="shop_lh", schema="shop")`.
{{/IF}}{{#IF MIGRATION_TOOLS_ON}}- **`migration_plan`** (switch `KRUSGRAPH_MIGRATION_TOOLS=1`). Reads a Snowflake or Databricks schema's metadata
  export that you pass as text and plans its move to Fabric: target and landing per object, what does not carry over, view
  SQL by fixed rules, and the declared keys and links as candidates, declared and not counted. It reads nothing in Fabric.
  Creates nothing. Served at `/mcp/read`. Example: `migration_plan(export={"tables.csv": "<the file's text>",
  "columns.csv": "<the file's text>"}, source_system="snowflake", source_schema="SALES")`.
{{/IF}}{{#IF MIGRATION_TOOLS_ON}}- **`migration_compare`** (switch `KRUSGRAPH_MIGRATION_TOOLS=1`). Counts the landed tables in Fabric with your
  own sign-in and compares them with the source's counts from before (`migration_plan`'s counting query, saved as CSV):
  rows, distinct keys, NULLs, totals and orphans. Only counts and sums; equal counts do not prove equal values. Creates
  nothing. Served at `/mcp/read`. Example: `migration_compare(workspace="demo", source="shop_lh", schema="sales",
  export={"tables.csv": "<the file's text>", "columns.csv": "<the file's text>"}, source_system="snowflake",
  before="metric,value\nrows|orders,4")`.
{{/IF}}{{#IF INGEST_PLAN_ON}}- **`ingest_plan_draft`** (switch `KRUSGRAPH_INGEST_PLAN=1`). Drafts a plan to get the data a need reads into Fabric:
  per system the objects and keys, the route by rules I1-I8 with its reason, who does what first and the credentials the
  customer creates. It reads nothing from Fabric or from any system. Creates nothing. Served at `/mcp/read`. Example:
  `ingest_plan_draft(need="unpaid invoices per customer", systems=["sql_server"], has=["sql_azure"])`.
{{/IF}}{{#IF SWEEP_ON}}- **`cost_sweep`** (switch `KRUSGRAPH_SWEEP=1`). Reads what runs in a workspace with no use {{PRODUCT}} can see:
  schedules, runs, refreshes and who queries its SQL endpoints, as one list ranked by evidence; with `source`, one
  endpoint in detail. Creates nothing. Served at `/mcp/read`, where each sign-in name is replaced by a number (user 1).
  Example: `cost_sweep(workspace="demo", days=30)`.
{{/IF}}{{#IF SWEEP_APPLY_ON}}- **`sweep_apply`** (switch `KRUSGRAPH_SWEEP_APPLY=1`). Switches off a schedule `cost_sweep` found, or back on from its
  receipt. It changes Fabric: it answers with a dry run and changes a schedule only with `dry_run=false` and the
  schedule's confirm code in `confirmed`; it never deletes. Not served at `/mcp/read`. Example:
  `sweep_apply(workspace="demo", switch_off=["<item id>/<schedule id>"])`, a dry run.
{{/IF}}{{#IF CHANGES_ON}}- **`propose_change`** (switch `KRUSGRAPH_CHANGES=1`). Listed after the guided path's tools
  once set. Checks one change to a data product by rules and answers a question, a denial, or the diff of the plan and the
  items with a confirm value. Creates nothing. Served at `/mcp/read`. Example: `propose_change(workspace="demo",
  source="shop_lh", schema="shop", change={"type": "add_link", "from": {"table": "orders", "columns": ["ship_to_id"]},
  "to": {"table": "addresses", "columns": ["address_id"]}})`.
{{/IF}}{{#IF CHANGES_ON}}- **`apply_change`** (switch `KRUSGRAPH_CHANGES=1`). Listed after the guided path's tools
  once set. Applies a change `propose_change` showed: it updates in place the notebooks, the pipeline and the semantic
  model its diff marks, runs the pipeline once when rows change and refreshes the model. It changes Fabric: it answers
  with a dry run and changes Fabric only with `dry_run=false` and the proposal's `confirm`; it never deletes and writes
  only items {{PRODUCT}} made. Not served at `/mcp/read`. Example: `apply_change(workspace="demo", source="shop_lh",
  schema="shop", change={"type": "add_link", "from": {"table": "orders", "columns": ["ship_to_id"]}, "to": {"table":
  "addresses", "columns": ["address_id"]}})`, a dry run.
{{/IF}}

### Example calls

{{TOOL_EXAMPLES}}

### For agents

A Markdown version of these docs is at [/docs.md](/docs.md); [/llms.txt](/llms.txt) lists the rest and
[/llms-full.txt](/llms-full.txt) has every page in one file. MCP clients can read the server's identity and transport
from its Server Card at `{{MCP_URL}}/server-card`, and the OAuth metadata at `/.well-known/oauth-protected-resource`.
Claude Code: {{CLAUDE_CODE_CONNECT}}
A Claude plugin that bundles this connector with [thirteen jobs for report builders](/docs/get-started/work-in-claude), a skill
for the whole workflow and the commands `/krusgraph:plan`, `/krusgraph:document` and `/krusgraph:explain-schema` is in the
repository (`plugin/krusgraph`). In
Claude Code it can be added from there: `/plugin marketplace add Krusmaster/fabric-backend`, then
`/plugin install krusgraph@krusgraph`. A listing in Anthropic's plugin directory is planned and not published yet.

### With Microsoft's Fabric MCP servers

Microsoft publishes its own MCP servers for Fabric and Power BI. They manage workspaces and items, read files and run
queries; {{PRODUCT}} works out how your tables relate, with the rule behind every link, counts the checks you run against
the rows, and builds from that plan. Both can be added to the same client, each doing its own part:

- **Workspaces, items and OneLake files:** the local [Fabric MCP Server](https://github.com/microsoft/mcp/blob/main/servers/Fabric.Mcp.Server/README.md)
  ([Learn](https://learn.microsoft.com/fabric/onelake/onelake-local-mcp)) and the remote Fabric Core MCP server
  ([tools reference](https://learn.microsoft.com/rest/api/fabric/articles/mcp-servers/core-remote/tools-core-mcp-server)).
- **Questions to a Power BI semantic model or report:** [Fabric IQ MCP](https://learn.microsoft.com/fabric/iq/connectors/fabric-iq-mcp),
  read-only, with DAX queries under your own permissions.
- **Editing a semantic model:** the [Power BI Modeling MCP server](https://github.com/microsoft/powerbi-modeling-mcp).
- **T-SQL on a warehouse:** the [Fabric Data Warehouse MCP server](https://learn.microsoft.com/fabric/data-warehouse/data-warehouse-mcp-server) (preview).
- **Eventhouse and real-time data:** [Real-Time Intelligence MCP](https://learn.microsoft.com/fabric/real-time-intelligence/mcp-overview).
- **{{PRODUCT}}:** the plan (keys and relationships with their rules, and the checks you run against the rows) and what is built from it:
  the GraphQL API, the semantic model, views, silver and gold layers, drift monitoring, the item files for Git, and a
  check of an existing model against the plan.

A typical pairing: Microsoft's server finds the workspace and the lakehouse; {{PRODUCT}} plans it and drafts the model;
Fabric IQ MCP then answers questions on the model once it exists. {{PRODUCT}} is an independent open-source project of
Kruse Consulting AB and is not affiliated with Microsoft.

### Glossary

The words these docs use, each in one or two plain sentences, with the page that says more. For readers who are not technical.

#### Where your data lives

- **OneLake:** the one storage that Microsoft Fabric keeps for a whole organisation. Lakehouses and warehouses keep
  their tables in it. [What it accesses](/docs/hosting-and-permissions/what-it-accesses)
- **Workspace:** a shared folder in Fabric where a team keeps its items, with roles that decide who may read or
  change them. [Connect](/docs/get-started/connect)
- **Capacity:** the computing power a Fabric workspace runs on. When it is paused, nothing in the workspace answers.
  [First-time errors](/docs/get-started/first-time-errors)
- **Lakehouse:** a Fabric item that holds tables and files, often the data copied in from other systems.
  [Sources](/docs/concepts/sources)
- **Warehouse:** a Fabric item that holds tables you query with SQL; unlike a lakehouse, it can declare its keys.
  [Sources](/docs/concepts/sources)
- **SQL analytics endpoint:** the read-only SQL door into a lakehouse or a mirrored database. {{PRODUCT}} reads names and
  counts rows through it. [Sources](/docs/concepts/sources)
- **Table, column and row:** a table is a list of one kind of thing, such as orders; each row is one of them, one order;
  each column is one fact about it, such as its date. [The short version](/docs/concepts/the-short-version)

#### How tables connect

- **Key (primary key):** the column, or columns, whose value is different on every row, such as an order number. It
  says which row is which. [Keys in a lakehouse](/docs/answers/how-do-i-find-primary-and-foreign-keys-in-a-fabric-lakehouse)
- **Link or relationship (foreign key):** a column in one table that holds another table's key, such as the customer
  number on an order. It says which customer the order belongs to. [Keys in a lakehouse](/docs/answers/how-do-i-find-primary-and-foreign-keys-in-a-fabric-lakehouse)
- **Join:** putting two tables side by side along a link, so that each order row also shows its customer's name.
  [Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled)
- **Doubled total:** a sum that comes out too high because a join repeated a number, for example an order's total
  repeated on each of its lines. [Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled)
- **Rule (K0–K6, R0–R6):** the named reason behind each key (K) and each link (R) {{PRODUCT}} proposes, such as "a column
  named after another table's key". K0–K5 and R0–R4 read names only; R5, K6 and R6 count the rows.
  [How relationships are inferred](/docs/concepts/how-relationships-are-inferred)
- **Plan:** the keys and links {{PRODUCT}} proposes for a set of tables, each with its rule. Making a plan reads names and
  changes nothing. [Review, check, then create](/docs/explore-and-check/review-check-then-create)
- **Check (`validate_plan`):** three counts on your rows: is each key unique, is it free of NULLs, and does each link
  find the row it points at (a row that does not is an orphan). It returns counts and a verdict, not the rows.
  [Review, check, then create](/docs/explore-and-check/review-check-then-create)
- **Dry run:** what a creating step would create or change, shown before anything is written. Nothing is created until
  you say yes. [Review, check, then create](/docs/explore-and-check/review-check-then-create)
- **Review file:** one file with the plan, your decisions and the checks, for your own repository, so the next person
  can see why. [Review file and data dictionary (draft)](/docs/items/review-file-and-data-dictionary-draft)

#### {{PRODUCT}}'s own words

- **Source:** the Fabric item whose tables {{PRODUCT}} reads, such as a lakehouse, a warehouse or a mirrored database.
  `list_sources` shows the ones in a workspace. [Sources](/docs/concepts/sources)
- **SAP pack:** {{PRODUCT}}'s list of known SAP tables with their keys and links, such as `VBAK` and `VBAP`, each with the
  public SAP page it rests on. On SAP tables it is read before the name rules, and the plan shows it as the rule
  `SAP pack`. [SAP on Fabric](/docs/concepts/sap-on-fabric)
- **Ambiguous column:** a column whose name could point at two or more tables. The plan reports it with its candidates
  and links nothing until a person says which table is meant. [A worked example](/docs/concepts/worked-example#what-an-ambiguous-column-looks-like)
- **Decisions:** what the plan leaves to a person, such as accepting or rejecting a link no rule could settle.
  `review_plan` keeps each decision with its reason in a file. [Keep your review](/docs/explore-and-check/keep-your-review)
- **Fan-out:** a join that gives more rows than it started with, because one row meets several on the other side. A sum
  over those rows counts the same number several times, which is how a total doubles.
  [Check SQL from an agent](/docs/explore-and-check/check-sql-from-an-agent)
- **Bridge table:** a table with one row for each pair of two other tables, such as which product is on which order.
  Rule K4 finds one when no column names a key and the table starts with two or more reference columns. [When does a many-to-many relationship need a bridge table?](/docs/answers/bridge-table-many-to-many)
- **Read-back (`verify_build`):** after a create, each built item is read back and compared with its dry run, by rules,
  not by AI. Each line says that the item matches the dry run, differs, or was not checked. [Tools](/docs/reference/tools)
- **Drift:** what happens when the source's tables or columns change after something was built from the plan, so the
  built item no longer fits. `plan_drift` compares today's plan with an existing API, and the drift monitor compares
  each night's plan with the last one. [Drift monitor](/docs/items/drift-monitor)
- **Drift monitor:** a notebook and a pipeline that {{PRODUCT}} can build in your workspace. When you schedule it, it
  compares each night's plan with the one saved last time and, when something changed, has your Fabric e-mail a short
  summary. [Drift monitor](/docs/items/drift-monitor)
- **Lineage (`lineage`):** what builds on a source's tables: APIs, semantic models and views, and data agents marked as
  not certain. Run it before you change or remove a table. [Tools](/docs/reference/tools)
- **Gate:** a note in a dry run that the build would be of little use as the plan stands, for example a model whose
  links cannot be expressed. It says why and names the step that comes first; you can still create. [Choosing what to build](/docs/items)
- **`confirm_token`:** with the switch `KRUSGRAPH_CONFIRM_WRITES` set, a code that a dry run carries. A call with
  `dry_run=false` must send it back, so that what is written is the dry run the user said yes to. [What it accesses](/docs/hosting-and-permissions/what-it-accesses)
- **Kind:** the stable code in an answer that could not be completed, such as `not_found` or `consent`, next to `error`
  (what happened, in plain words) and `hint` (what fixes it). How a client treats each kind is in
  [Tool errors in the repository]({{GITHUB}}/blob/main/docs/TOOL-ERRORS.md). [When a call fails](/docs/reference/when-a-call-fails)
- **Switch (operator setting):** a setting named `KRUSGRAPH_…` that the person who runs the server sets. Each one below
  changes nothing until it is set, except where its line says that it is on by default. [What it accesses](/docs/hosting-and-permissions/what-it-accesses)

#### The rules, one by one

Each key and each link in a plan carries one of these codes. The line is the engine's own text for the rule, without
its examples; the linked page has the whole text. K6, R5 and R6 count the rows, and the rest read names only.

{{GLOSSARY_RULES}}

#### The switches, by name

| Switch | What it does when the operator sets it | Says more |
| --- | --- | --- |
| `KRUSGRAPH_READ_ONLY` | leaves out the tools that create or change something in Fabric | [What it accesses](/docs/hosting-and-permissions/what-it-accesses) |
| `KRUSGRAPH_NO_ROW_VALUES` | leaves out `sample_rows` and removes row values from the other answers, keeping names and counts | [What it accesses](/docs/hosting-and-permissions/what-it-accesses) |
| `KRUSGRAPH_ADVANCED_TOOLS` | the MCP client lists the tools outside the guided path as well | [Tools](/docs/reference/tools) |
| `KRUSGRAPH_PLAIN_STATES` | on by default: `verify_build`'s text says "matches the dry run" and "agrees with the rows"; `0` says the state's name in their place, and the fields are the same | [Tools](/docs/reference/tools) |
| `KRUSGRAPH_ONTOLOGY_HONEST_CHECK` | the honest check: `verify_build` reports an ontology with no graph item, or a graph matched on its name alone, as `not checked` | [Shared ontology](/docs/build-from-a-plan/shared-ontology) |
| `KRUSGRAPH_DLK1` | the dry run and `verify_build` also say whether a semantic model still runs in Direct Lake | [Power BI semantic model (Direct Lake)](/docs/items/power-bi-semantic-model-direct-lake) |
| `KRUSGRAPH_MATCH_RECORDS` | registers the tool `match_records`, which reads and counts only | [Match records across systems](/docs/explore-and-check/match-records-across-systems) |
| `KRUSGRAPH_JOIN_TREE` | `join_path` over three or more tables gives the smallest join tree | [What's new, week by week](/docs/whats-new) |
| `KRUSGRAPH_AUDIT` | turns on the data audit in the app | [What's new, week by week](/docs/whats-new) |
| `KRUSGRAPH_APP_DOWNLOADS` | after a dry run in the app, the data dictionary, the gold views' SQL and dbt's sources file can be downloaded | [Review file and data dictionary](/docs/items/review-file-and-data-dictionary-draft) |
| `KRUSGRAPH_APP_OSSIE` | in the app, an Ossie file or a Fabric semantic view is counted against the rows, and the plan can be downloaded as an Ossie file | [Ossie and Krusgraph](/docs/build-from-a-plan/ossie-and-krusgraph) |
| `KRUSGRAPH_CONFIRM_WRITES` | `dry_run=false` on a creating tool needs a yes tied to a dry run: a form, or the dry run's `confirm_token` | [What it accesses](/docs/hosting-and-permissions/what-it-accesses) |
| `KRUSGRAPH_CATALOG_WRITE_WORKSPACES` | lists the workspaces where `publish_catalog` may write; empty means none | [Published catalog entry](/docs/items/published-catalog-entry) |

#### What can be built from the plan

- **Notebook:** a page of code in Fabric that prepares data when it runs. [One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)
- **Pipeline:** a Fabric item that runs steps in order, such as notebooks and a check, and stops when a step fails.
  [Pipeline](/docs/items/pipeline)
- **Silver and gold:** two layers of tables. Silver is the source cleaned up, with duplicates removed and broken links
  set aside; gold is tables shaped for reports. [Choosing what to build](/docs/items)
- **Medallion (bronze, silver and gold):** three layers of tables, from bronze, the data as it arrived, through silver
  to gold, which Microsoft Learn calls the [medallion architecture](https://learn.microsoft.com/fabric/onelake/onelake-medallion-lakehouse-architecture).
  {{PRODUCT}} reads bronze as it is and can build silver and gold from the plan. [Choosing what to build](/docs/items)
- **Semantic model:** the layer Power BI reports read: the tables, how they relate, and the measures such as "total
  sales". [One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)
- **Direct Lake:** a way for a semantic model to read the tables in OneLake directly instead of keeping its own copy.
  [Power BI semantic model (Direct Lake)](/docs/items/power-bi-semantic-model-direct-lake)
- **Report:** a Power BI page of charts and figures on top of a semantic model. [Power BI report](/docs/items/power-bi-report)
- **Ontology (Fabric IQ):** the business things (customer, order, product) and how they relate, described once for
  Fabric. A preview feature of Fabric. [Fabric IQ: the same graph as an ontology](/docs/build-from-a-plan/fabric-iq-the-same-graph-as-an-ontology)
- **Data agent:** a Fabric item that answers questions in plain words about your data, with Fabric's own AI.
  [One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces)
- **API for GraphQL:** a Fabric item that lets an app ask for data along the links, such as a customer with their
  orders. [App access](/docs/build-from-a-plan/app-access)

#### How you connect

- **MCP (Model Context Protocol):** an open standard that lets an AI assistant use outside tools. {{PRODUCT}} is such a
  tool server. [What is an MCP server for Microsoft Fabric?](/docs/answers/what-is-an-mcp-server-for-microsoft-fabric)
- **MCP client:** the assistant or editor that calls those tools, such as Claude or VS Code. [Connect](/docs/get-started/connect)
- **Workload:** an addition to Fabric from another publisher, with its own item type. Krusgraph for Fabric is one,
  in public preview. [Krusgraph for Fabric](/docs/krusgraph-for-fabric)
- **Consent:** an administrator's one-time yes in Microsoft Entra that lets an app act for the people who sign in to it.
  It can be taken back. [Stop using Krusgraph](/docs/hosting-and-permissions/stop-using-krusgraph)
- **OBO sign-in (on-behalf-of):** {{PRODUCT}} exchanges your sign-in for Fabric and SQL tokens that are still yours,
  with Microsoft Entra's [on-behalf-of flow](https://learn.microsoft.com/entra/identity-platform/v2-oauth2-on-behalf-of-flow),
  so each call reaches only what you can reach. The tokens are held in memory only. [Hosting and permissions](/docs/hosting-and-permissions)
- **Delegated permissions:** permissions an app uses only on behalf of the signed-in person, so it can reach nothing
  that person cannot. [What it accesses](/docs/hosting-and-permissions/what-it-accesses)

### Known limitations

The limits of {{PRODUCT}} today, gathered from the pages that state them. Each limit has its number and the place in
the code that sets it.

The numbers for the check and for rule R5 are read from the code each time the page is served, so they always match
it. The source files named are in the [repository]({{GITHUB}}).

#### Checks and counting

- **The check counts up to {{VALIDATE_MAX_ITEMS}} keys and links per call by default.** `validate_plan` takes
  `max_items` up to 200, counts keys first, and lists what it did not count. Source: the default and the cap of
  `max_items` in `fabric_backend/server.py`. [Tools](/docs/reference/tools)
- **Rule R5 samples.** For code and role columns the names leave unlinked, R5 reads the first {{R5_SAMPLE}} distinct
  values of a candidate column and runs at most {{R5_MAX_QUERIES}} counting queries per call; `counted_in_rows` in the
  answer says what it took and what was left. Source: `R5_SAMPLE` and `R5_MAX_QUERIES` in `fabric_backend/server.py`. [What it accesses](/docs/hosting-and-permissions/what-it-accesses)
- **45 seconds per reading call.** A call that reads has one time budget; when it runs out, the check returns what it
  counted and a `resume_from` to go on with. A creating call is not cut short. Source: `CALL_SECONDS` in
  `fabric_backend/budget.py`.
- **Sample rows:** at most 20 rows of one table per call. Source: `sample_rows` in `fabric_backend/server.py`.
- **Answer size:** a planning answer stays under 60 000 characters and says when it was cut; `tables` narrows it.
  Source: `MAX_RESULT_CHARS` in `fabric_backend/server.py`. [Tools](/docs/reference/tools)
- **Personal data is spotted by column name only,** never by the values, so a column with an unusual name is not
  masked. [What it accesses](/docs/hosting-and-permissions/what-it-accesses)

#### Sources

- **Lakehouses are the tested source.** Warehouses and Fabric SQL databases are experimental, and so are mirrored
  databases, Snowflake database items and mirrored catalogs. [Sources](/docs/concepts/sources)
- **Databricks is draft only,** in the local server; the hosted service reads Fabric only.
  [Databricks (Draft only)](/docs/build-from-a-plan/databricks-draft-only)
- **The SAP pack** covers named SAP tables (order-to-cash, procure-to-pay, finance) with raw ECC and S/4HANA names. [SAP
  on Fabric](/docs/concepts/sap-on-fabric)
- **Choosing analyses covers SAP order-to-cash only, and so do the requirement rules for traps and missing fields:**
  `analysis_plan` and `requirements_draft` know its words and fields in English and Swedish. On other plans
  `requirements_draft` has general rules only: a count, a sum or an average per table, column, day, month or year,
  and every word no rule reads is named as not read.
  [Intent-driven design](/docs/concepts/intent-driven-design)

#### What it builds

- **Nothing is deleted by {{PRODUCT}}'s tools.** A creating tool creates or updates only the item it names, after a
  dry run. In Krusgraph for Fabric, only **Delete from Fabric** on the data product page removes items: only items that
  item built, after a dry run and the data product's name typed by you. [What it accesses](/docs/hosting-and-permissions/what-it-accesses)
- **The data agent is experimental.** Creating it uses Fabric's staging API, and `verify_build` does not read it back.
  [Test status](/docs/reference/test-status)
- **The API for GraphQL has no row-level security of its own,** and {{PRODUCT}} creates no security policies. Restrict
  rows at the source. [App access](/docs/build-from-a-plan/app-access)
- **Two steps stay manual** in the Fabric portal: turning on introspection on the API, and granting other apps
  access to it. [Two steps stay manual](/docs/build-from-a-plan/two-steps-stay-manual)
- **Nothing is run or scheduled for you** unless you ask: notebooks and pipelines are created, not started. The drift
  monitor's daily schedule is off by default, because the hosted app does not ask for the permission a schedule needs.
  [Test status](/docs/reference/test-status)
- **The ontology is a Fabric preview** and needs its tenant setting on. [Fabric IQ](/docs/build-from-a-plan/fabric-iq-the-same-graph-as-an-ontology)

#### Where it runs and who can use it

- **One Azure region, Sweden Central,** with up to two copies of the service and no second region or standby. There is a written recovery plan. Source: `docs/BCDR.md`. [Where it runs](/docs/concepts/where-it-runs)
- **Krusgraph for Fabric is in public preview.** The name Krusgraph.Modeler is registered with Microsoft; it is
  published to an organisation's tenant on request, in up to 20 tenants while it is not in the Workload
  Hub. It needs a Fabric capacity and is blocked where Private Link is on. [Add it to your Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)
- **Fair-use limits** on the hosted service: 30 tool calls a minute and 600 an hour per person, and 120 a minute and
  3000 an hour per organisation. A call over the limit answers `rate_limited` with `retry_after`. Source:
  `DEFAULT_USER` and `DEFAULT_ORG` in `fabric_backend/limits.py`. [Troubleshooting](/docs/troubleshooting)
- **No service level agreement and no certification.** Support is by e-mail, best effort, from one person.
  [Security and data](/trust)

#### Clients and assistants

- **There is no route from SAP Joule:** Microsoft Learn describes none to an agent built in Copilot Studio, and so none on
  to {{PRODUCT}}. [Copilot Studio, Joule and Krusgraph](/docs/get-started/copilot-studio-joule-and-krusgraph)
- **The status of each MCP client** (tested end to end or experimental) is in
  [Overview: tools, functions and clients](/docs/reference/overview-tools-functions-and-clients).
- **The Claude plugin** is not in Anthropic's plugin directory; Claude Code can add it from the repository. [For agents](/docs/reference/for-agents)

### When a call fails

Every error kind a tool can answer with, when it happens, what fixes it, and an example answer.

A tool call that cannot be completed answers with JSON that has three fields: `error` (what happened, in plain
words), `kind` (a stable code) and `hint` (what fixes it). Some kinds add fields, such as `retry_after` or `started`;
they are named below. No token, request header or stack trace is in an answer. This page has one section per `kind`.
The list is compared with the code by a test (`tests/test_trouble1_kinds.py` in the [repository]({{GITHUB}})), so a
kind added to the code without a section here fails that test. The kinds that only the {{PRODUCT}} app and the
Krusgraph item in Fabric answer with are not on this page.

The steps for the kinds a new user meets first are on [First-time errors](/docs/get-started/first-time-errors). What to
do in the Krusgraph item in Fabric is on [Troubleshooting](/docs/troubleshooting). The example answers use invented
names (`Sales`, `shop`, `orders`) and ids; the `hint` texts are the ones the code answers with. An example may leave out
the added fields its section names.

With `KRUSGRAPH_TOOL_IS_ERROR=1` on the server, a failure also comes back with `isError: true`. Which kinds count as
failures, and what a client does with each: [Tool errors in the repository]({{GITHUB}}/blob/main/docs/TOOL-ERRORS.md).

- **Sign-in and access:** [`sign_in`](#sign-in), [`mfa`](#mfa), [`consent`](#consent), [`no_access`](#no-access),
  [`sql_sign_in`](#sql-sign-in), [`tenant_not_allowed`](#tenant-not-allowed), [`upgrade`](#upgrade)
- **The workspace and its capacity:** [`capacity`](#capacity), [`capacity_starting`](#capacity-starting),
  [`feature_disabled`](#feature-disabled)
- **Something was not found:** [`not_found`](#not-found), [`source_not_ready`](#source-not-ready),
  [`schema_not_found`](#schema-not-found), [`schema_ambiguous`](#schema-ambiguous),
  [`table_not_found`](#table-not-found), [`column_not_found`](#column-not-found)
- **Waiting and limits:** [`timeout`](#timeout), [`time_limit`](#time-limit), [`rate_limited`](#rate-limited),
  [`throttled`](#throttled), [`unreachable`](#unreachable), [`fabric_unavailable`](#fabric-unavailable),
  [`network`](#network)
- **What the call asked for:** [`bad_input`](#bad-input), [`bad_request`](#bad-request),
  [`unsupported`](#unsupported), [`invalid_query`](#invalid-query), [`read_only`](#read-only),
  [`not_understood`](#not-understood), [`cross_workspace`](#cross-workspace), [`cross_source`](#cross-source),
  [`too_large`](#too-large), [`nothing_named`](#nothing-named), [`too_many`](#too-many),
  [`not_available_here`](#not-available-here)
- **A create that stopped before writing:** [`already_exists`](#already-exists), [`would_remove`](#would-remove),
  [`needs_confirmation`](#needs-confirmation), [`not_allowed`](#not-allowed), [`not_yet`](#not-yet),
  [`stale`](#stale), [`switched_off`](#switched-off), [`outside_organisation`](#outside-organisation)
- **Fabric, SQL and the server:** [`fabric_refused`](#fabric-refused), [`fabric_error`](#fabric-error),
  [`fabric_failed`](#fabric-failed), [`sql_error`](#sql-error), [`server_config`](#server-config),
  [`unexpected`](#unexpected)

#### `sign_in`

**When:** the request has no sign-in the server can use: Fabric answered HTTP 401, the sign-in expired or was revoked,
or it could not be exchanged for a Fabric token.

**What to do:** sign in again in your MCP client. In Claude: **Customize → Connectors → Yours → Reconnect**. The steps
are on [First-time errors](/docs/get-started/first-time-errors).

```json
{
  "error": "Fabric did not accept the sign-in for workspace 'Sales', source 'shop' (HTTP 401).",
  "kind": "sign_in",
  "hint": "Sign in again in your MCP client (in Claude: Customize → Connectors → Yours → Reconnect). The sign-in has expired or was rejected. Step by step: https://krusgraph.com/docs/get-started/first-time-errors"
}
```

#### `mfa`

**When:** your organisation's sign-in policy stopped the token exchange: Microsoft Entra asked for multi-factor
authentication (AADSTS50074, 50076 or 50079), or a Conditional Access policy blocked the sign-in (AADSTS53000 to 53003
or 530032).

**What to do:** for multi-factor authentication, sign in again in your MCP client and complete the extra step. For a
Conditional Access block the `hint` says that signing in again does not change it by itself: ask your Microsoft Entra
administrator which policy applies to {{PRODUCT}}, then sign in again.

```json
{
  "error": "Your organisation's sign-in policy blocked the token exchange (Entra AADSTS50076).",
  "kind": "mfa",
  "hint": "Your organisation requires multi-factor authentication for this app. Sign in again in your MCP client and complete it. Step by step: https://krusgraph.com/docs/get-started/first-time-errors"
}
```

#### `consent`

**When:** your Microsoft Entra organisation has not approved the app (AADSTS65001), or Fabric refused a creating
or reading call because the token lacks a delegated permission. In the second case the answer has `scope` with the
permission's name.

**What to do:** an administrator of your organisation approves the app once, at the address in `approval_link`, then you
sign in again. `message_to_admin` is a text to send to them ([the whole text](/docs/get-started/first-time-errors#the-text-for-your-administrator)),
and `help` the address to write to if you would like help. A server without an Entra app of its own leaves these three
out. When the answer
names a `scope`, the operator adds that permission to the Entra app and an administrator consents; the dry run still
works without it. See [First-time errors](/docs/get-started/first-time-errors).

```json
{
  "error": "Your organisation has not approved Krusgraph yet (Entra AADSTS65001). You are signed in, but Microsoft lets Krusgraph act as you in Fabric only after that approval.",
  "kind": "consent",
  "hint": "A Microsoft Entra administrator can approve the app once for everyone. Then sign in again (in Claude: Customize → Connectors → Yours → Reconnect). Approve here: https://login.microsoftonline.com/organizations/adminconsent?client_id=… (Microsoft's page). Step by step: https://krusgraph.com/docs/get-started/first-time-errors",
  "approval_link": "https://login.microsoftonline.com/organizations/adminconsent?client_id=…",
  "message_to_admin": "Hi, could you approve Krusgraph for our Microsoft Entra tenant? …",
  "help": "If you would like help with this, you can write to hello@krusgraph.com. Nothing is sent automatically."
}
```

#### `no_access`

**When:** you are signed in, but Fabric answered HTTP 403: the workspace or item is not shared with your account, or
your role in the workspace is not enough for a create.

**What to do:** ask for a role on the workspace. Viewer is enough to plan, Contributor to create. Then try again.

```json
{
  "error": "The signed-in account has no access to workspace 'Sales', source 'shop' (HTTP 403).",
  "kind": "no_access",
  "hint": "The signed-in account cannot open it. Ask for access to the workspace (Viewer is enough to plan, Contributor to create), then try again. Step by step: https://krusgraph.com/docs/get-started/first-time-errors"
}
```

#### `sql_sign_in`

**When:** the SQL analytics endpoint refused the sign-in (login failed, SQLSTATE 28000 or error 18456).

**What to do:** sign in again in your MCP client. If it persists, the account lacks access to the item itself: share
the lakehouse or warehouse, not only the workspace.

```json
{
  "error": "The SQL analytics endpoint refused the sign-in for workspace 'Sales', source 'shop'.",
  "kind": "sql_sign_in",
  "hint": "The SQL analytics endpoint refused the sign-in. Sign in again in your MCP client; if it persists, the account lacks access to the item. Step by step: https://krusgraph.com/docs/get-started/first-time-errors"
}
```

#### `tenant_not_allowed`

**When:** the operator has turned {{PRODUCT}} off for your organisation, and the call would create or change
something. The answer adds `reason`, `tenant` (your tenant id), `steps` and `pilot_page`. This check runs only on a
server whose operator has set `KRUSGRAPH_INVOICES=1`.

**What to do:** your administrator writes to the operator with the tenant id in the answer. Nothing was created or
changed.

```json
{
  "error": "Krusgraph is turned off for your organisation.",
  "kind": "tenant_not_allowed",
  "reason": "revoked",
  "tenant": "00000000-0000-0000-0000-000000000000",
  "hint": "Access for an organisation has three steps: 1. Admin consent: an administrator of your organisation grants admin consent for the Krusgraph workload app once. The address and what it allows are on https://krusgraph.com/pilot/fabric. 2. Trial or access: your administrator asks at krusgraph.com with your tenant id, and we turn on a trial or access for your organisation and reply when it is done. 3. Purchase: to keep using Krusgraph after the trial, an administrator or purchaser in your organisation subscribes once for everyone through Microsoft Marketplace. Microsoft bills. Access stays on while the subscription is active. What to do next: your administrator asks at krusgraph.com, with your tenant id, 00000000-0000-0000-0000-000000000000. Nothing was created or changed."
}
```

#### `upgrade`

**When:** the call needs a paid feature (creating items in Fabric, lineage across the workspace, or the nightly drift
monitor) and your organisation does not have it on this server. The answer adds `feature`. The check is off unless
the operator has set `KRUSGRAPH_ENTITLEMENTS=1` or `KRUSGRAPH_TRIAL=1`.

**What to do:** open the address in the `hint`. The dry run (`dry_run=true`), planning, the check and the drafts stay
free.

```json
{
  "error": "Creating items in Fabric is part of the paid plan, and your organisation does not have it on this server.",
  "kind": "upgrade",
  "feature": "create",
  "hint": "See https://krusgraph.com/pricing for the plans. The dry run (dry_run=true) is free and shows exactly what would be created. Planning, validation and the drafts stay free."
}
```

#### `capacity`

**When:** the workspace has no active Fabric capacity. `capacity_case` says which: `not_active` (the workspace is on
a capacity that is paused or suspended), `no_capacity` (it is on none) or `unknown`.

**What to do:** the answer's `fixes` list each fix with who does it, the click path and the Microsoft Learn link. An
administrator of the capacity resumes it in the Azure portal (resuming also resumes billing), or a workspace admin
assigns the workspace to an active capacity under **Workspace settings → Workspace type → Edit**. A trial capacity is
fine. {{PRODUCT}} never resumes or assigns a capacity for you. Sources:
[Pause and resume your capacity](https://learn.microsoft.com/fabric/enterprise/pause-resume) and
[Reassign a workspace to a different capacity](https://learn.microsoft.com/fabric/fundamentals/create-workspaces#reassign-a-workspace-to-a-different-capacity)
on Microsoft Learn.

```json
{
  "error": "The workspace is not assigned to any Fabric capacity, so nothing can run in it. Fabric said: WorkspaceNotOnCapacity.",
  "kind": "capacity",
  "hint": "Assign the workspace to an active capacity (a workspace admin who is also admin or contributor on that capacity: Workspace settings → Workspace type → Edit, or the call in fixes); a trial capacity is fine. Krusgraph never assigns a capacity for you. Step by step: https://krusgraph.com/docs/get-started/first-time-errors",
  "capacity_case": "no_capacity",
  "fixes": [
    {
      "fix": "Assign the workspace to a capacity that is active",
      "who": "A workspace admin who is also admin or contributor on the active capacity"
    }
  ]
}
```

#### `capacity_starting`

**When:** only on a server with a demo capacity (`KRUSGRAPH_DEMO_CAPACITY_ID` set by the operator): the demo
workspace's capacity was asleep and this call started it. The answer adds `retry_after` (60 seconds) and
`capacity_state`.

**What to do:** wait the seconds in `retry_after` and call the same tool again. Nothing was read or changed.

```json
{
  "error": "Fabric is starting for the demo; try again in about a minute.",
  "kind": "capacity_starting",
  "retry_after": 60,
  "hint": "The demo workspace's Fabric capacity sleeps when nobody uses it and was started by this call. Wait the seconds in retry_after and call the same tool again; nothing was read or changed.",
  "capacity_state": "Resuming"
}
```

#### `feature_disabled`

**When:** Fabric refused a create and its answer says the item type is turned off in the tenant's settings.

**What to do:** a Fabric administrator enables the item type in the admin portal's tenant settings, for the whole
organisation or a security group you are in. The token's permissions are not the problem.

```json
{
  "error": "Fabric refused creating the ontology 'shop' (HTTP 403): the feature looks turned off in the tenant's settings.",
  "kind": "feature_disabled",
  "hint": "A Fabric administrator enables the item type in the admin portal's tenant settings (items in preview are often off by default), for the whole organisation or a security group the user is in. The token's permissions are not the problem."
}
```

#### `not_found`

**When:** Fabric answered HTTP 404, or the workspace, source, API for GraphQL or semantic model named in the call is
not among those the signed-in account can see.

**What to do:** check the workspace id and the name. `list_sources` shows what the signed-in account can see.

```json
{
  "error": "Workspace 'Sales', source 'shop' was not found (HTTP 404).",
  "kind": "not_found",
  "hint": "Check the workspace id and the source name: list_sources shows what the signed-in account can see."
}
```

#### `source_not_ready`

**When:** the source has no SQL analytics endpoint yet, none of its tables is visible through the endpoint yet, or
Fabric could not give a definition or OneLake path that was created moments ago.

**What to do:** wait a minute and try again. When no table is visible, the `hint` says to call `list_tables` with
`sync_sql_endpoint=true`, or to sync the endpoint in Fabric, and then plan again.

```json
{
  "error": "lakehouse has no SQL analytics endpoint yet (provisioningStatus=InProgress)",
  "kind": "source_not_ready",
  "hint": "Fabric is still provisioning the SQL analytics endpoint for this source. Wait a minute and try again."
}
```

#### `schema_not_found`

**When:** the schema has no tables for this sign-in: it does not exist in the source, or its tables are not in the
SQL analytics endpoint yet.

**What to do:** call `list_tables` with another schema. A lakehouse's default schema is `dbo` unless it was created
with schemas. For tables created minutes ago, open the SQL analytics endpoint in Fabric and refresh its metadata.

```json
{
  "error": "Schema 'sales' has no tables in 'shop' (workspace Sales); it may not exist in this source.",
  "kind": "schema_not_found",
  "hint": "list_tables with another schema shows that schema's tables; a lakehouse's default schema is 'dbo' unless it was created with schemas. Tables created minutes ago may not be in the SQL analytics endpoint yet: open the endpoint in Fabric and refresh its metadata. Step by step: https://krusgraph.com/docs/get-started/first-time-errors"
}
```

#### `schema_ambiguous`

**When:** the schema name in the call matches two or more schemas that differ only by case, such as `Shop` and
`shop`. The answer adds `schemas` with their names.

**What to do:** call again with `schema` spelled exactly as one of the names in `schemas`. Nothing was read from the
tables or changed.

```json
{
  "error": "schema 'SHOP' matches 2 schemas that differ only by case: 'Shop', 'shop'. Which one is meant?",
  "kind": "schema_ambiguous",
  "schemas": ["Shop", "shop"],
  "hint": "Ask the user which schema they mean, then call again with schema spelled exactly as one of these. Nothing was read from the tables or changed."
}
```

#### `table_not_found`

**When:** the table named in the call is not in the schema, or the SQL analytics endpoint has no such object
(SQLSTATE 42S02).

**What to do:** check the table name; `list_tables` shows the tables in a schema. A table created minutes ago may not
be in the endpoint yet: open the endpoint in Fabric, refresh its metadata, then try again.

```json
{
  "error": "The SQL analytics endpoint has no such table for workspace 'Sales', source 'shop': [42S02] Invalid object name 'dbo.orders'",
  "kind": "table_not_found",
  "hint": "Check the table name in the SQL analytics endpoint. A table created minutes ago may not be exposed there yet: open the endpoint in Fabric and refresh its metadata, then try again."
}
```

#### `column_not_found`

**When:** the SQL analytics endpoint has no such column (SQLSTATE 42S22), for example a key column passed in `keys`
that is not in the table.

**What to do:** check the column names against `list_tables`.

```json
{
  "error": "The SQL analytics endpoint has no such column for workspace 'Sales', source 'shop': [42S22] Invalid column name 'customer_id'",
  "kind": "column_not_found",
  "hint": "Check the column names: the keys you passed must exist in the table."
}
```

#### `timeout`

**When:** Fabric or the SQL analytics endpoint did not answer before the call ended. After a create that was sent,
the answer adds `started` with the item's `name`, the `operation` id and the value to pass as `check`.

**What to do:** with `started`: do not run the create again. It was sent once and Fabric is working on it. Call the
same tool with the same arguments and `check` set to the value under `started`; that only reads and says how it went.
Without `started`: try again; a paused capacity or a cold SQL endpoint can cause it.

```json
{
  "error": "Fabric is still working on 'shop_api'; the operation did not finish before this answer.",
  "kind": "timeout",
  "started": {
    "name": "shop_api",
    "operation": "11111111-2222-3333-4444-555555555555",
    "check": "11111111-2222-3333-4444-555555555555"
  },
  "hint": "Do not run the create again: it was sent once and Fabric is working on it. To see how it went, call create_backend with the same arguments and check='11111111-2222-3333-4444-555555555555'; that only reads."
}
```

Without `started`:

```json
{
  "error": "Fabric did not answer in time for workspace 'Sales', source 'shop'.",
  "kind": "timeout",
  "hint": "Fabric or the SQL endpoint did not answer in time. Try again; a paused capacity or a cold SQL endpoint can cause this."
}
```

#### `time_limit`

**When:** the call's own time budget ran out before it was done. The budget for a reading call is on
[Known limitations](/docs/reference/known-limitations).

**What to do:** narrow the call with `tables`, or a schema with fewer tables, or call again. A check (`validate_plan`)
returns what it counted and a `resume_from` to go on from instead of this answer.

```json
{
  "error": "the time budget of 45 s for this call ran out",
  "kind": "time_limit",
  "hint": "Nothing more was read after the budget ran out. Narrow the call (tables=[...], a schema with fewer tables) or call again; a check (validate_plan) returns what it counted and a resume_from instead."
}
```

#### `rate_limited`

**When:** your account or your organisation made more calls than this server's limit in a short span. The answer adds
`retry_after` in seconds. The limits are on [Known limitations](/docs/reference/known-limitations).

**What to do:** wait the seconds in `retry_after`, then call again. Nothing was run for this call. If the work needs
more, ask the operator about higher limits.

```json
{
  "error": "Too many calls from your account in a short time: the limit is 30 calls per minute for your account on this server.",
  "kind": "rate_limited",
  "retry_after": 21,
  "hint": "Try again in 21 seconds. Nothing was run for this call. If your work needs more, ask the operator about higher limits."
}
```

#### `throttled`

**When:** Fabric itself is limiting requests (HTTP 429, or a throttling code in its answer) because the capacity is
busy.

**What to do:** wait a little and try again. The Capacity Metrics app shows what uses the capacity
([Microsoft Learn](https://learn.microsoft.com/fabric/enterprise/metrics-app)).

```json
{
  "error": "Fabric is throttling workspace 'Sales', source 'shop' (HTTP 429).",
  "kind": "throttled",
  "hint": "Fabric is rate-limiting requests: the capacity is busy. Wait a little and try again; the Capacity Metrics app shows what uses it (https://learn.microsoft.com/fabric/enterprise/metrics-app)."
}
```

#### `unreachable`

**When:** the server could not open a connection to Fabric or to the SQL analytics endpoint.

**What to do:** try again in a moment.

```json
{
  "error": "The server could not reach Fabric for workspace 'Sales', source 'shop'.",
  "kind": "unreachable",
  "hint": "The server could not reach Fabric. Try again in a moment."
}
```

#### `fabric_unavailable`

**When:** Fabric answered with a server error (HTTP 500 or higher).

**What to do:** wait, then try again. The `hint` says how long.

```json
{
  "error": "Fabric answered HTTP 503 for workspace 'Sales', source 'shop'.",
  "kind": "fabric_unavailable",
  "hint": "Fabric answered with a server error. Try again in a few minutes."
}
```

#### `network`

**When:** `list_tables` or `start` was called with `sync_sql_endpoint=true`, and the request that asks Fabric to sync
the SQL analytics endpoint could not be sent. The kind is inside the answer's `sql_endpoint_sync`, with
`state` `failed`; the tables were still read, as they are now.

**What to do:** try again.

```json
{
  "state": "failed",
  "kind": "network",
  "error": "The sync could not be sent (ConnectionError).",
  "hint": "Try again."
}
```

#### `bad_input`

**When:** an argument does not fit the plan: a table or column name that is not in the schema, a table in the wrong
role, or a review file that cannot be read.

**What to do:** check the names against `list_tables` (case does not matter). The `hint` names the argument when the
code knows which one it is, such as `tables`, `silver_schema` or the review file.

```json
{
  "error": "tables: not in the schema: 'order'",
  "kind": "bad_input",
  "hint": "Check the keys and confirmed you passed: table and column names must match list_tables (case does not matter)."
}
```

#### `bad_request`

**When:** an argument has a value the tool does not take, such as a `layer` other than `source`, `silver` or `gold`,
a schedule that cannot be read, or a target lakehouse from another workspace.

**What to do:** follow the `hint`: it names the argument and the value to use or leave out.

```json
{
  "error": "layer is \"source\", \"silver\" or \"gold\"; got 'bronze'.",
  "kind": "bad_request",
  "hint": "Leave it out for the source tables."
}
```

#### `unsupported`

**When:** the item or the request is of a type the tool does not handle: a source that is not a lakehouse, warehouse,
SQL database or mirrored database; a tool that writes with Spark pointed at an item that is not a lakehouse; a
question with no GraphQL form; or a tool for another platform than the one this server reads.

**What to do:** choose a lakehouse, warehouse, SQL database or mirrored database as the source. For the other cases
the `hint` names the alternative, such as adding the tables to a lakehouse as OneLake shortcuts.

```json
{
  "error": "cannot expose item type Notebook",
  "kind": "unsupported",
  "hint": "Choose a lakehouse, warehouse, SQL database or mirrored database as the source."
}
```

#### `invalid_query`

**When:** `query_graphql` got text that is not valid GraphQL, more than one operation, or a query that Fabric's API
for GraphQL refused.

**What to do:** fix the query. `describe_backend` lists the API's types, fields and relationships by their exact
names. Split several operations into separate calls.

```json
{
  "error": "Send exactly one GraphQL query operation (fragments are allowed).",
  "kind": "invalid_query",
  "hint": "Split several operations into separate calls."
}
```

#### `read_only`

**When:** `query_graphql` got a mutation or a subscription. The tool only reads.

**What to do:** send a query instead. Changes to data belong in Fabric itself, or in an app that uses the API with
its own permissions.

```json
{
  "error": "Mutations and subscriptions are not allowed through this tool; it only reads.",
  "kind": "read_only",
  "hint": "Ask a question instead (a query). Changes to data belong in Fabric itself or in an app that uses the API with its own permissions."
}
```

#### `not_understood`

**When:** `query_graphql` got a question in words, and part of it could not be turned into a query. Nothing was run.
The answer adds `not_understood`, `understood` and `tsql`.

**What to do:** rephrase without the part named in `not_understood`, or take the T-SQL from `answer_query_draft` and
add the condition yourself. No {{PRODUCT}} tool runs T-SQL: the `hint` says where to run it.

```json
{
  "error": "Part of the question was not understood, so nothing was run: last year: a condition (date, amount or filter) in the question that the query does not apply; add a WHERE",
  "kind": "not_understood",
  "hint": "Rephrase without it, or take the T-SQL from answer_query_draft and add the condition. No Krusgraph tool runs T-SQL. Run it in the Fabric portal's SQL query editor on the source's SQL analytics endpoint (open the lakehouse or warehouse, then SQL analytics endpoint, New SQL query), or in SSMS, VS Code (mssql) or another SQL client connected to that endpoint."
}
```

#### `cross_workspace`

**When:** `match_records` was given sides in different workspaces. Nothing was read or counted.

**What to do:** create a OneLake shortcut to the other workspace's table in a lakehouse of this workspace
(**Lakehouse → Tables → New shortcut → Microsoft OneLake**), then name that lakehouse as the side's source.

```json
{
  "error": "The sides are in different workspaces; nothing was read or counted.",
  "kind": "cross_workspace",
  "hint": "match_records counts all sides in one T-SQL query over one SQL connection, and one query cannot read two workspaces. Create a OneLake shortcut to the other workspace's table in a lakehouse of this workspace (Lakehouse, Tables, New shortcut, Microsoft OneLake), then name that lakehouse as the side's source."
}
```

#### `cross_source`

**When:** `match_records` was given sources that do not share one SQL endpoint host (a Fabric SQL database has its
own). The answer adds `sources`. Nothing was read or counted.

**What to do:** create a OneLake shortcut to the table in a lakehouse of the workspace, or mirror the database, then
name that lakehouse as the side's source.

```json
{
  "error": "The sources do not share one SQL endpoint host; nothing was read or counted.",
  "kind": "cross_source",
  "hint": "These sources have different SQL endpoint hosts (a Fabric SQL database has its own), so one T-SQL query cannot read them together. Create a OneLake shortcut to the table in a lakehouse of the workspace, or mirror the database, then name that lakehouse as the side's source."
}
```

#### `too_large`

**When:** `compare_semantic_model` or `directlake_move_draft` got TMDL files, passed in `tmdl` or read from the model,
that hold more characters than the tool reads in one call. The answer adds `limit_chars`. The bound is 2,000,000
characters unless the operator has set `KRUSGRAPH_MAX_TMDL_CHARS`. Nothing was read.

**What to do:** pass the TMDL files of the tables you want checked as `tmdl`, with `relationships.tmdl`. If you
already passed `tmdl`, pass fewer files.

```json
{
  "error": "The model's TMDL files hold 2400000 characters, more than the 2000000 this tool reads in one call; nothing was read.",
  "kind": "too_large",
  "limit_chars": 2000000,
  "hint": "Pass fewer TMDL files in `tmdl`: the files of the tables you want checked and relationships.tmdl."
}
```

#### `nothing_named`

**When:** `sweep_apply` was called with neither `switch_off` nor `switch_on`. The tool is listed only on a server
whose operator has set `KRUSGRAPH_SWEEP_APPLY=1`.

**What to do:** run `cost_sweep` on the workspace. Each R2 or R3 finding carries the `switch_off` ids to send. To
switch a schedule back on, send the receipt of the earlier switch-off as `switch_on`.

```json
{
  "error": "Nothing to switch: give switch_off (ids from cost_sweep's findings R2 and R3) or switch_on (the receipts of earlier switch-offs).",
  "kind": "nothing_named",
  "hint": "Run cost_sweep on the workspace; each R2 or R3 finding carries the switch_off ids to send here."
}
```

#### `too_many`

**When:** `sweep_apply` was called with more than 10 schedules in `switch_off` and `switch_on` together. Nothing was
read or changed.

**What to do:** send them in smaller groups, each with its own dry run.

```json
{
  "error": "At most 10 schedules in one call; 14 were named.",
  "kind": "too_many",
  "hint": "Send them in smaller groups, each with its own dry run."
}
```

#### `not_available_here`

**When:** only at the read-only address, `/mcp/read`: the call named a tool that address does not serve (a creating
tool, `sample_rows` or `query_graphql`), a `start` step that leads to creating, or an option that returns row values
or personal-data columns, such as `show_personal_data=true`. For a creating tool the answer adds `place` with the
workspace, source and schema the call named, and `open_in_app` where this server offers the {{PRODUCT}} app. See
[Read-only address for agents you build yourself](#read-only-address-for-agents-you-build-yourself).

**What to do:** for a create, open the {{PRODUCT}} app, pick the same workspace, source and schema, and run the dry
run there, or use an MCP client at `{{MCP_URL}}` that asks before each tool call. For an option, call the tool
without it. `tools/list` at the address shows the tools it offers.

```json
{
  "error": "create_backend is not available at /mcp/read: this address is read-only and nothing here creates or changes anything in Fabric.",
  "kind": "not_available_here",
  "hint": "Creating is done by a person, from the Krusgraph app or from an MCP client at /mcp that asks before each tool call; this address only reads and drafts.",
  "place": {
    "workspace": "Sales",
    "source": "shop",
    "schema": "dbo"
  }
}
```

#### `already_exists`

**When:** an item of that name is already in the workspace, and the tool does not update or delete it. From
`create_report` the answer adds `existing` and `next_steps`. From `create_semantic_model` with `metrics`: the model has a
measure with a metric's name and other DAX, listed under `same_name`, or the model could not be read. Nothing was sent.

**What to do:** choose another name, or open the existing item. For a measure, put its name in `metrics.replace` (the
file's metric takes its place) or `metrics.skip` (the metric is left out), and make the dry run again.

```json
{
  "error": "A report named 'Shop overview' already exists in workspace Sales (id 11111111-2222-3333-4444-555555555555); nothing was created.",
  "kind": "already_exists",
  "hint": "Choose another name, or open the existing report. This tool never updates or deletes a report."
}
```

#### `would_remove`

**When:** running `create_backend` again on an existing API for GraphQL would remove relationships the API has today.
Nothing was written. The answer adds `relationships_lost` and `keep_with_confirmed`.

**What to do:** run `create_backend` again with `confirmed` set to the value of `keep_with_confirmed`, added to any
`confirmed` you already pass, and the relationships are kept. To drop them on purpose, call it with
`allow_removals=true`.

```json
{
  "error": "updating 'shop_api' would remove 1 relationship(s) the API has today; nothing was written.",
  "kind": "would_remove",
  "hint": "They are kept when create_backend runs again with confirmed=keep_with_confirmed (added to any confirmed you already pass). To drop them on purpose, call it with allow_removals=true."
}
```

#### `needs_confirmation`

**When:** `create_pipeline` was called with `run_once` or `schedule`, and `confirm_jobs` is missing or does not match
those jobs. Nothing was created, run or scheduled. The answer adds `jobs`.

**What to do:** run the dry run with the same `run_once` and `schedule`, show the person `jobs.words`, and after
their yes pass `jobs.confirm` as `confirm_jobs`.

```json
{
  "error": "Run once and Schedule start only after a dry run that shows them and the person's confirmation; confirm_jobs is missing. Nothing was created, run or scheduled.",
  "kind": "needs_confirmation",
  "hint": "Run the dry run with the same run_once and schedule, show jobs.words, and on a yes pass jobs.confirm as confirm_jobs."
}
```

#### `not_allowed`

**When:** `publish_catalog` was asked to write, and its guard refused: the `confirm` value of the dry run is missing
or belongs to another dry run, the items changed since the dry run, or writing to the catalog is not switched on for
the workspace.

**What to do:** run the dry run again and send back its `confirm` value. For a workspace that is not switched on,
the operator decides. Nothing was written; the dry run's diff and handover files can still be used.

```json
{
  "error": "send back the confirm value of the dry run, so what is written is what you saw",
  "kind": "not_allowed",
  "hint": "Nothing was written. The dry run's diff and handover files stay yours to use."
}
```

#### `not_yet`

**When:** a build over two sources combined by an accepted match asks for a part that is not there yet: the combined
semantic model is a dry run in this version, and the shared ontology needs the conformed gold tables first. Nothing
was created.

**What to do:** follow the `hint`. For the ontology: run `create_pipeline` with the same workspace, source and schema
(dry run first), and call `create_ontology` again when its run has succeeded.

```json
{
  "error": "The combined model is a dry run in this version: its conformed gold is not built by the pipeline yet.",
  "kind": "not_yet",
  "hint": "Run the gold SQL of the dry run in the product lakehouse first, or build each source apart (reject the match)."
}
```

#### `stale`

**When:** a match between two sources that you accepted earlier is no longer found by the rules on the rows as they
are now, so nothing is combined or shared.

**What to do:** open **Decide** on the start card again and decide on the match as it is now.

```json
{
  "error": "The match you accepted is no longer found by the rules on these rows, so nothing is combined.",
  "kind": "stale",
  "hint": "Open Decide on the start card again."
}
```

#### `switched_off`

**When:** the operator has switched off a group of tools on this server: `KRUSGRAPH_READ_ONLY=1` (no tools that
create or change something in Fabric) or `KRUSGRAPH_NO_ROW_VALUES=1` (no tools that return row values).

**What to do:** the operator of the server decides this setting. `tools/list` shows the tools the server offers.

```json
{
  "error": "create_backend is switched off on this server (KRUSGRAPH_READ_ONLY=1: no tools that create or change something in Fabric).",
  "kind": "switched_off",
  "hint": "The operator of this server decides this setting; tools/list shows the tools it offers."
}
```

#### `outside_organisation`

**When:** only on a server whose operator has set `KRUSGRAPH_ALERT_GUARD=1`: `create_drift_monitor` was called with
`dry_run=false` and an `alert_email` that names an address outside your organisation's domains. The answer adds
`outside_organisation` with those addresses. Nothing was sent to Fabric. The dry run names the same addresses under
`alert`.

**What to do:** use an address in your own domain, or leave `alert_email` out so that the mail goes to you. The
operator can name more domains in `KRUSGRAPH_ALERT_DOMAINS`.

```json
{
  "error": "alert_email names an address outside your organisation; nothing was sent to Fabric.",
  "kind": "outside_organisation",
  "hint": "Use an address in your own domain, leave alert_email out (the mail goes to you), or ask the operator to add the domain to KRUSGRAPH_ALERT_DOMAINS.",
  "outside_organisation": ["hello@example.org"]
}
```

#### `fabric_refused`

**When:** Fabric refused a create with an error code this server does not know. The answer quotes the code.

**What to do:** the cause is not known to the server. Check that the token has the permission the `hint` names, that
the account is Contributor on the workspace, and the tenant settings for the item type.

```json
{
  "error": "Fabric refused creating the ontology 'shop' (HTTP 403) with an error code this server does not know: SomeNewCode.",
  "kind": "fabric_refused",
  "hint": "The cause is unknown here: it may be a missing permission in the token, the workspace role, or a tenant setting. Check that the token has Item.ReadWrite.All, that the account is Contributor on the workspace, and the tenant settings for this item type."
}
```

#### `fabric_error`

**When:** Fabric answered with an error that fits none of the kinds above, an answer from Fabric lacked a field, or a
create ended as failed.

**What to do:** read the message from Fabric in `error`. `list_sources` and `list_tables` show what the account can
see. After a failed create, run the dry run again and read what it says before creating.

```json
{
  "error": "Fabric answered HTTP 400 for workspace 'Sales', source 'shop': The request is invalid.",
  "kind": "fabric_error",
  "hint": "Check the message from Fabric above; list_sources and list_tables show what the account can see."
}
```

#### `fabric_failed`

**When:** `list_tables` or `start` was called with `sync_sql_endpoint=true`, and Fabric's sync of the SQL analytics
endpoint ended in a state other than done. The kind is inside the answer's `sql_endpoint_sync`, with
`state` `failed`; the tables were still read, as they are now.

**What to do:** open the SQL analytics endpoint in Fabric and choose **Refresh**, or try again later.

```json
{
  "state": "failed",
  "kind": "fabric_failed",
  "error": "Fabric's sync of the SQL analytics endpoint ended as Failed.",
  "hint": "Open the SQL analytics endpoint in Fabric and choose Refresh, or try again later."
}
```

#### `sql_error`

**When:** the SQL analytics endpoint answered with an error that is not a missing table or column, a refused sign-in,
a timeout or a lost connection.

**What to do:** read the endpoint's message in `error`.

```json
{
  "error": "The SQL analytics endpoint answered with an error for workspace 'Sales', source 'shop': [42000] Incorrect syntax near 'FROM'",
  "kind": "sql_error",
  "hint": "Check the message from the SQL analytics endpoint above."
}
```

#### `server_config`

**When:** the connector itself is set up wrongly: its own Entra registration was rejected, it could not read its
sign-in secret, the SQL driver is not installed, or it has no sign-in configured.

**What to do:** nothing is wrong with your account. Contact the operator of the server.

```json
{
  "error": "The SQL driver is not installed on this server.",
  "kind": "server_config",
  "hint": "This is a configuration problem on the connector itself, not with your account. Contact the operator."
}
```

#### `unexpected`

**When:** the tool failed in a way the server has no kind for.

**What to do:** try again. If it keeps failing, report the `kind` and the `error` text to the operator, or through
[Support](/docs/support).

```json
{
  "error": "ValueError while handling workspace 'Sales', source 'shop': boom",
  "kind": "unexpected",
  "hint": "Try again. If it keeps failing, report the kind and the message to the operator."
}
```

### What's new

What changed for you in {{PRODUCT}} in the last three months, in plain words. Only what is live on {{DOMAIN}} is listed.

The full technical log is [CHANGELOG.md on GitHub]({{GITHUB}}/blob/main/CHANGELOG.md). The changes merged each week are on
[What's new, week by week](/docs/whats-new). Krusgraph for Fabric is in public preview: the name Krusgraph.Modeler is
registered, and it is published to an organisation's tenant on request ([Add it to your
Fabric](/docs/krusgraph-for-fabric/add-it-to-your-fabric)).

#### December 2026

- New pages for business readers: [Business value](/docs/why/business-value), [Business first](/docs/why/business-first)
  and [Intent-driven design](/docs/concepts/intent-driven-design), which says what is built and what is planned.
- New pages on {{PRODUCT}} beside other products, each saying which part is whose: [Copilot Studio, Joule and
  Krusgraph](/docs/get-started/copilot-studio-joule-and-krusgraph), with the steps to add Krusgraph to an agent in
  [Copilot Studio](/docs/get-started/krusgraph-in-copilot-studio) as Microsoft documents them, [Business Process
  Solutions](/docs/concepts/business-process-solutions-and-krusgraph), [Monitor
  ERP](/docs/concepts/monitor-erp-and-krusgraph) and [Measure
  Killer](/docs/build-from-a-plan/measure-killer-and-krusgraph).
- A [Videos](/docs/get-started/videos) page: the tutorials and the Fabric films, each with captions and a transcript.
- New pages: [Two ways in, one plan](/docs/get-started/two-ways-in-one-plan),
  [In a move to Microsoft Fabric](/docs/concepts/in-a-move-to-microsoft-fabric), with the early Qlik to Power BI drafts,
  [One source for dashboards, board tools and agents](/docs/build-from-a-plan/one-source-for-dashboards-board-tools-and-agents),
  [Krusgraph as a tree](/docs/concepts/krusgraph-as-a-tree) and
  [SAP business rules: where they live and what Krusgraph checks](/docs/concepts/sap-business-rules), which says what
  is built, what is designed and what Krusgraph does not do.
  After a purchase in Microsoft Marketplace, the subscription page shows a short getting-started list (approve the
  app, choose your way in, check your own tables), which stays at `/marketplace/welcome` for later; without a purchase,
  the same list is at `/welcome`. What each administrator does (Entra, Fabric, capacity and workspace), with each
  setting's name and where to click, is at `/welcome/admin-steps`; signed in, it shows only what is left. After an
  administrator approves the app from that list, the page Microsoft returns
  to marks the step done and leads on to your AI assistant, with Microsoft Fabric as the step after; when Microsoft did
  not grant the consent, the page says so, with its code and a way to try again. While the subscription is active,
  Krusgraph for Fabric answers your organisation without a manual step on our side; we still publish the workload to
  your tenant. The [pricing page](/pricing#plan-terms) names the two terms of each plan: the
  one-year term, paid monthly, is the usual choice and a 12-month commitment, and the one-month term is the flexible
  one. The [privacy policy](/privacy) describes the activity dates per organisation that the
  service can keep once they are switched on.
{{#IF CLIENT_REGISTRATION}}- Opening the connector address in a browser now shows a short guide to connecting an app or an assistant.
{{/IF}}- In the Krusgraph item: several schemas of one lakehouse can be ticked and planned as one. Lakehouses apart can be
  brought together too: after a dry run you confirm, **Create the shortcuts** makes one schema shortcut per lakehouse in
  one lakehouse with schemas (never overwriting or deleting one) and plans them as one. **Verify what was built** reads
  each shortcut back and says whether it is there and points where the dry run said, and the Data product page lists the
  shortcuts the product reads. It needs the OneLake permission an administrator grants first. Links between the ticked
  schemas (an order in one, its customer in another) are now proposed by name and counted on the rows; Accept is offered
  only where 95 % of the values are found and the key is unique, and only the links you accept are built. A column whose
  name does not follow the other table's (`kund_nr` for a customer, `ship_to_id` for an address) can be proposed too; it
  needs 10 or more values found as well. Tested on synthetic tables. A lakehouse added from another workspace than the
  item's now lists its schemas: Krusgraph looks for it where it is, says that it joins only through a schema shortcut, and
  says in plain words when your sign-in cannot find or open it. A plan made on the silver tables Krusgraph wrote reads
  their combined key columns (`MANDT_KUNNR_key`) as the tables' keys and links, instead of listing them as unlinked
  references.
- Dataverse tables that Link to Microsoft Fabric landed now get the Dynamics 365 knowledge pack's keys and links even
  when every table name is an ordinary word such as `account` or `contact`: the columns Link to Fabric adds
  (`IsDelete`, `SinkCreatedOn`) show where they came from, and the plan says so. Tested on synthetic tables only.
- In the Krusgraph item: the links between the customer lists of different systems are found and counted, and after
  you accept them, Create builds one shared customer table in gold.
- The dry run of an update of a semantic model now shows a diff against the model in Fabric: what would be added,
  changed and removed, with what was added outside the plan (a measure made by hand, for example) called out. The Data
  product page's **Update** lists the same. When you come back to a source with a saved plan, the Data product page and
  the Check step of *Start Krusgraph* first say what has changed since then (new and removed tables and columns, keys
  that no longer hold, checks that now fail), with a dry run of the update.

#### November 2026

- **Start Krusgraph:** type *start Krusgraph* and Claude leads you one step at a time, from the workspace to a dry run.
  It also runs on a synthetic sample shop, without Fabric.
- `verify_build` reads back what was built and compares it with the dry run, by rules; after each Create the answer
  says what is still missing.
- `create_report` draws a first report page from the semantic model's own measures.
- Krusgraph for Fabric: {{PRODUCT}} as an item inside Fabric, clicked through in Fabric's own editor, with no AI model.
- [Which Krusgraph should I use?](/choose) compares the ways to use {{PRODUCT}}.
- New drafts: `requirements_draft` (a pasted list of business requirements matched to SAP order-to-cash data) and
  `semantic_view_draft` (the plan as a Fabric semantic view).
- Lakehouses created without schemas are read, planned and built from like those with schemas.
- The docs in six groups, with films on their pages and short [Answers](/docs/answers) to common questions.

#### October 2026

- {{PRODUCT}} as a remote MCP server for Claude: you sign in with your Microsoft work account and every call runs with
  your own Fabric permissions.
- When a call cannot be completed, the answer says what happened, a stable `kind` and what to do next.
- Drafts from the same plan: a Power BI semantic model, a Fabric IQ ontology, join paths, a data dictionary and dbt tests.
- Creating tools for the semantic model and the ontology, each with a dry run first.
- Silver notebooks, a drift monitor that compares today's plan with the last one, and lineage (what builds on a table).
{{#IF CLIENT_REGISTRATION}}- Other MCP clients, such as VS Code, sign in at `/mcp/connect`.
{{/IF}}- [Check my tables](/check): drop CSV or Excel files and see the keys and links, in your browser; the files are not uploaded.
- Published in the MCP Registry as `com.krusgraph/krusgraph`.

### What's new, week by week

What changed in the docs, the guided app, the tools and on the site, one week per section, with the newest week first.

Each week lists what a reader or a user can see in the changes merged that week. A line that names an operator switch is
about something that is off by default, unless the line says otherwise; an operator turns it on. Each line links the change on GitHub. What is live on
{{DOMAIN}}, month by month, is on [What's new](/docs/reference/what-s-new).

#### 28 December 2026

**The guided app and the tools**

- What `verify_build` and its cards say about an item with no difference is "matches the dry run", and about a figure
  that is the same in the model and in the source rows "agrees with the rows". Until now the text said the state's name.
  The words say what was compared, and with what; they do not say that the data or the plan is right. The fields a
  program reads are the same: `state`, `counts` and their values. `KRUSGRAPH_PLAIN_STATES=0` gives the earlier text
  ([#722](https://github.com/Krusmaster/fabric-backend/pull/722)).

#### 26 December 2026

Merged on 26 December, up to the early afternoon (UTC).

**New docs pages**

- [Frequently asked questions](/docs/faq): ten questions asked before a first try, each answered in a few sentences
  with a link to the docs page that states the answer. Where the answer is "not yet", the page says so
  ([#614](https://github.com/Krusmaster/fabric-backend/pull/614)).

**Corrected texts**

- The server's instructions, `plan_backend`'s description and the files made from a plan (the ontology, the silver
  notebook, the semantic model's README) name the rule IDs as K0–K6 and R0–R6, the rules the engine has; they
  left out K6 and R6. Only the wording changes, no answer. The
  [Glossary](/docs/reference/glossary#the-rules-one-by-one) has each rule in one line
  ([#617](https://github.com/Krusmaster/fabric-backend/pull/617)).
- The security questionnaire on [/trust](/trust) says that no backup of {{PRODUCT}}'s own records is taken today. The
  row's status is "Planned" in place of "Today, partly": a daily copy to a second region is built, and it starts only
  when the operator sets it up. Two documents in the repository say the same
  ([#618](https://github.com/Krusmaster/fabric-backend/pull/618)).

**Repository maintenance**

Nothing in this group changes a page, a tool or an answer.

- A test holds every docs page to the three places a reader or an agent finds it: `/llms.txt`, the sitemap and the
  docs menu, with client registration off and on. It found no page missing
  ([#611](https://github.com/Krusmaster/fabric-backend/pull/611)).
- Every job of the checks that run with a change has a limit on how long it may run, so a job on a runner that hangs
  is cancelled at its own limit ([#613](https://github.com/Krusmaster/fabric-backend/pull/613),
  [#615](https://github.com/Krusmaster/fabric-backend/pull/615)).
- Those checks leave the film sources out of their copy of the repository; no job reads them. The films on the docs
  pages are as before ([#616](https://github.com/Krusmaster/fabric-backend/pull/616)).
- The site keeps the heading ids of a docs page for each text, in place of rendering the page again to read them.
  Every address the site serves answers byte for byte as before
  ([#619](https://github.com/Krusmaster/fabric-backend/pull/619)).
- A test that is skipped needs a reason from a list kept with the tests, so a skip nobody listed fails. Two checks
  of the repository itself that were skipped without git history now run without it
  ([#620](https://github.com/Krusmaster/fabric-backend/pull/620)).
- The tool that builds the workload package, run with `--previous-ref`, reads the manifest folder at that commit and
  nothing outside it. The package it builds is the same
  ([#621](https://github.com/Krusmaster/fabric-backend/pull/621)).

#### 25 December 2026

Merged on 25 December, after the week below was written.

**New docs pages**

- [When a call fails](/docs/reference/when-a-call-fails): one section for each of the 49 error kinds a tool call can
  answer with, saying when it happens and what fixes it, with an example answer. A test compares the page with the
  code, so a kind added to the code without a section fails
  ([#603](https://github.com/Krusmaster/fabric-backend/pull/603),
  [#605](https://github.com/Krusmaster/fabric-backend/pull/605)).
- [Example calls](/docs/reference/example-calls): one call and part of its answer for each of the 34 tools that run on
  the synthetic shop sample. A creating tool shows its dry run. The examples are made by the tools, not written by
  hand, and a test fails when an answer moves away from the page
  ([#608](https://github.com/Krusmaster/fabric-backend/pull/608)).
- The [Glossary](/docs/reference/glossary) explains nine more of {{PRODUCT}}'s own words, such as SAP pack, fan-out
  and drift. It has [each rule K0–K6 and R0–R6 in one line](/docs/reference/glossary#the-rules-one-by-one), taken from
  the code, and [the operator switches by name](/docs/reference/glossary#the-switches-by-name)
  ([#606](https://github.com/Krusmaster/fabric-backend/pull/606)).
- [SAP on Fabric](/docs/concepts/sap-on-fabric#what-the-sap-pack-recognises) lists what the SAP pack recognises: each
  of its 79 tables with its plain name, key columns and variant (ECC, S/4HANA or both), and each of its 189 links, 173
  applied to a plan and 16 listed only. Under the list the page says what the pack does not cover. The list is made
  from the pack's files, and a test fails when the two differ
  ([#610](https://github.com/Krusmaster/fabric-backend/pull/610)).

**Wording that says what has been tested**

- Ten claims on the docs pages are reworded to say what has been tried or tested and no more. The shop sample's
  numbers say what each one counts: 272 rows in the seven tables, 232 in the six tables with a key. A test follows
  every internal link and anchor on every docs page
  ([#600](https://github.com/Krusmaster/fabric-backend/pull/600)).
- The same rewording outside the docs pages, in the texts on [/start](/start) and in tool answers: the note in
  `create_report`'s answer says its look is checked against Microsoft's published PBIR schemas in the tests
  ([#601](https://github.com/Krusmaster/fabric-backend/pull/601)).
- The check that runs with every change reads the whole list of claim words on every page of the site, with client
  registration off and on ([#602](https://github.com/Krusmaster/fabric-backend/pull/602)).

**Accessibility**

- On [/start](/start), the connector address wraps on a phone instead of scrolling sideways. Scrolling tables have
  names of their own for a screen reader, and headings on the connect and source pages no longer skip a level
  ([#604](https://github.com/Krusmaster/fabric-backend/pull/604)).
- A film's heading on a docs page has the level its place on the page gives it, so the headings of a page come in
  order ([#607](https://github.com/Krusmaster/fabric-backend/pull/607)).

**The tools and the hosted service**

- [Shared ontology](/docs/build-from-a-plan/shared-ontology) says that an ontology's graph is optional, as
  [Microsoft Learn](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph) does.
  `verify_build` says the same behind `KRUSGRAPH_ONTOLOGY_HONEST_CHECK`: off by default; an operator turns it on. With
  it on, an ontology with no graph item is `not checked` in place of `differs`, and a graph item matched on its name
  alone is `not checked` in place of `verified` ([#589](https://github.com/Krusmaster/fabric-backend/pull/589)).
- With `KRUSGRAPH_ONTOLOGY_HONEST_CHECK` on, `verify_build` also takes a graph item for an ontology's own only by its
  whole name: the ontology's name, or that name followed by `graph` or `graphmodel`. So `shop_ontology` does not take the
  graph of `shop_ontology_2`. Off by default; with it off the answers are as before
  ([#597](https://github.com/Krusmaster/fabric-backend/pull/597)).
- A sweep on a timer for expired sign-in records, behind `KRUSGRAPH_TOKEN_SWEEP_TIMER`: off by default; an operator
  turns it on. With it off, expired records are deleted when a new sign-in record is written, as before
  ([#598](https://github.com/Krusmaster/fabric-backend/pull/598)).
{{#IF CLIENT_REGISTRATION}}  The records belong to clients that sign in at `/mcp/connect` (client registration, itself off by default).
{{/IF}}- `review_plan` reads the moment it stamps on its checks from one clock, once for each answer, so every check of one
  review carries the same stamp. No answer changes ([#583](https://github.com/Krusmaster/fabric-backend/pull/583)).

**The site**

- Five sketches on the docs pages: three on [A worked example](/docs/concepts/worked-example) (the seven tables, names
  first and rows second, the total that would double), one on
  [What is an MCP server for Microsoft Fabric?](/docs/answers/what-is-an-mcp-server-for-microsoft-fabric) and one in a
  new section, [How it runs](/docs/concepts/architecture#how-it-runs), on Architecture. Each has a
  version for a narrow screen and a description in words
  ([#585](https://github.com/Krusmaster/fabric-backend/pull/585)).
- Each docs page has a description of its own for search results and link previews: at most 160 characters, taken
  from the page's first paragraph. `/llms.txt` links eleven public pages it had left out
  ([#590](https://github.com/Krusmaster/fabric-backend/pull/590)).
- A quotation mark in a docs page's first paragraph no longer cuts that description short
  ([#593](https://github.com/Krusmaster/fabric-backend/pull/593)).

#### 18–25 December 2026

**New docs pages**

- [A worked example: from seven tables to a checked plan](/docs/concepts/worked-example): the synthetic shop, from the
  plan by names to the check against the rows and the total that would double
  ([#580](https://github.com/Krusmaster/fabric-backend/pull/580)).
- [A worked example on SAP tables: from seventeen tables to a checked plan](/docs/concepts/sap-worked-example): the
  same steps on synthetic SAP-shaped tables, with the SAP pack's keys and links
  ([#592](https://github.com/Krusmaster/fabric-backend/pull/592)).
- [The mathematics behind the rules and checks](/docs/concepts/mathematics): the formulas behind the key and link
  rules and the checks, with worked examples ([#568](https://github.com/Krusmaster/fabric-backend/pull/568)).
- [When you do not need {{PRODUCT}}](/docs/concepts/when-you-do-not-need-krusgraph): seven cases where something you
  already have is enough ([#577](https://github.com/Krusmaster/fabric-backend/pull/577)).
- [Choosing what to build](/docs/items): one page per item {{PRODUCT}} builds or drafts, each with the need it fills,
  pros and cons, and how to build, check and remove it ([#572](https://github.com/Krusmaster/fabric-backend/pull/572)).
- Three answers to questions people ask:
  [When does a many-to-many relationship need a bridge table?](/docs/answers/bridge-table-many-to-many),
  [Why does a merge give duplicate rows?](/docs/answers/merge-gives-duplicates) and
  [Why is the total not the sum of the rows?](/docs/answers/total-is-not-the-sum-of-the-rows)
  ([#586](https://github.com/Krusmaster/fabric-backend/pull/586)).
- [First-time errors](/docs/get-started/first-time-errors) and [Connect](/docs/get-started/connect) say what a person
  who is not an Entra admin does, and the docs overview starts with "Try it first"
  ([#575](https://github.com/Krusmaster/fabric-backend/pull/575)).

<!-- figure:worked-example-tables -->
The sketch from [A worked example](/docs/concepts/worked-example#the-column-no-naming-rule-places), now in the site's
own colours: the seven tables of the synthetic shop, each key with the id of its rule, and an arrow from each column
that refers to another table to the key it points at. That page describes it in full.
<!-- /figure -->

**The guided app and the tools**

- [The {{PRODUCT}} app](/ways) is open to every signed-in Microsoft work account
  ([#508](https://github.com/Krusmaster/fabric-backend/pull/508)).
- When Microsoft Entra stops the sign-in to the app for want of an admin's approval, the app says so and shows what the
  admin does ([#501](https://github.com/Krusmaster/fabric-backend/pull/501)).
- After "Skip for now" at Decide, the app's dry run and Create leave that link out until you decide, as the option says
  ([#540](https://github.com/Krusmaster/fabric-backend/pull/540)).
- When a lakehouse's SQL analytics endpoint does not show some of its tables, `list_tables`, `plan_backend` and `start`
  name those tables and the likely cause. `sync_sql_endpoint=true` syncs the endpoint first, only when you ask
  ([#514](https://github.com/Krusmaster/fabric-backend/pull/514)).
- `start` says why at step 1 when your account sees no workspace, or no workspace with a capacity, and offers the
  sample first. A sign-in stopped by Conditional Access gets its own hint
  ([#576](https://github.com/Krusmaster/fabric-backend/pull/576)).
- In the {{PRODUCT}} item's editor, the Create step shows what will be written and asks before it writes; reopening an
  item never starts a write without a click ([#542](https://github.com/Krusmaster/fabric-backend/pull/542),
  [#543](https://github.com/Krusmaster/fabric-backend/pull/543)).
- [Check](/check) also links a column named after a table, such as `Customer`, to that table's key when the names and
  types fit, and no longer says
  "Enough to start" while links are missing ([#507](https://github.com/Krusmaster/fabric-backend/pull/507)).
- The data audit in the app, behind `KRUSGRAPH_AUDIT`: off by default; an operator turns it on
  ([#524](https://github.com/Krusmaster/fabric-backend/pull/524)).
- `join_path` over three or more tables, the smallest join tree, behind `KRUSGRAPH_JOIN_TREE`: off by default; an
  operator turns it on ([#569](https://github.com/Krusmaster/fabric-backend/pull/569)).
- `verify_build`'s states in plain words, such as "matches the dry run", behind `KRUSGRAPH_PLAIN_STATES`: off by
  default that week, on by default since [28 December](#28-december-2026) ([#587](https://github.com/Krusmaster/fabric-backend/pull/587)).

**The read-only address /mcp/read**

- A second address, `/mcp/read`, for agents you build yourself: the same sign-in, with only the tools that read and
  draft. Nothing there creates anything in Fabric, and answers carry no row values.
  [Read-only address for agents you build yourself](/docs/get-started/read-only-address-for-agents-you-build-yourself)
  has the details ([#528](https://github.com/Krusmaster/fabric-backend/pull/528)).
- `/mcp/read` refuses a `show_personal_data` value other than false, and never passes on a parameter its list of tools
  leaves out ([#571](https://github.com/Krusmaster/fabric-backend/pull/571)).

**Stored sign-in tokens: the texts match the code**

- Access tokens, and the tokens exchanged for Fabric and SQL, are held in memory only.
{{#IF CLIENT_REGISTRATION}}- For a client that signs in at `/mcp/connect` (client registration, off by default; an operator turns it on),
  Microsoft's refresh token is kept encrypted. It is used for at most 90 days from the first sign-in, and a sweep for
  expired records deletes it after that.
{{/IF}}- The [privacy policy](/privacy), [Security and data](/trust), [For your IT department](/it) and the docs now say the
  same ([#584](https://github.com/Krusmaster/fabric-backend/pull/584),
  [#595](https://github.com/Krusmaster/fabric-backend/pull/595)).

**The site**

- The sketches "How {{PRODUCT}} runs" and "What MCP is" are drawn in the site's own colours, with Microsoft's Fabric
  item icons and labels beside Lakehouse, Warehouse and SQL database
  ([#594](https://github.com/Krusmaster/fabric-backend/pull/594)). The worked example's three sketches use the site's
  colours too ([#596](https://github.com/Krusmaster/fabric-backend/pull/596)).
- `/healthz` names the git commit the running image was built from
  ([#582](https://github.com/Krusmaster/fabric-backend/pull/582)).
- A docs address with a trailing slash, such as `/docs/whats-new/`, redirects to the address without it
  ([#591](https://github.com/Krusmaster/fabric-backend/pull/591)).
- Accessibility: the "On this page" links on the docs pages are larger, at least 24 px high
  ([#588](https://github.com/Krusmaster/fabric-backend/pull/588)).

<!-- figure:worked-example-doubled-total -->
The sketch from [A worked example](/docs/concepts/worked-example#the-total-that-would-double), now in the site's own
colours: the same column summed at two levels, with the two bars drawn to scale, and the total that came out too large
in coral. That page describes it in full. The redrawn sketch with the Fabric item icons is on
[Architecture](/docs/concepts/architecture#how-it-runs).
<!-- /figure -->

## Support

[Get help](/support): email the founder at {{CONTACT}} with the `error`, `kind` and `hint` from the tool's answer (there is no
promised response time), or report a bug or a plan that came out wrong on
[GitHub Issues](https://github.com/Krusmaster/fabric-backend/issues). Source (MIT): https://github.com/Krusmaster/fabric-backend

## Troubleshooting

What to do when something goes wrong, first in the Krusgraph item in Fabric, then in Claude or another MCP client.

**In the Krusgraph item in Fabric:**

| You see | What to do |
| --- | --- |
| Krusgraph keeps loading, or `ERR_SSL_VERSION_OR_CIPHER_MISMATCH` for `workload.krusgraph.com` | A web filter blocks a domain it does not know yet. Ask IT to allow the two [network hosts](/docs/krusgraph-for-fabric/network-hosts), then reload the Fabric tab. |
| Krusgraph is not under + New item | The workload has not been published to your organisation's tenant, the tenant setting for workloads not validated by Microsoft is off for you, or the workspace is not on a capacity. [Krusgraph in Microsoft Fabric](/pilot/fabric) has the steps. |
| "{{PRODUCT}} is not turned on for your organisation yet." | Your tenant id is not on the list of organisations the workload has been published to. Nothing was read or changed. Write to us with the tenant id it shows. |
| A card says `consent` | Your sign-in lacks the permission the card names. Your administrator adds it to the workload's Entra app and consents; the card lists the steps. Then reload the Fabric tab. |
| The schema list is empty, or a schema shows "no tables" | The lakehouse has no tables in that schema, or you cannot read its SQL endpoint. Choose a schema with tables; when the list cannot be read, the editor says why and lets you type the name. |
| `schema_ambiguous` | Two schemas differ only by case (`Shop` and `shop`). Type the one you mean exactly as listed. |
| A card says "no answer yet" after Create | Fabric may still be creating it. Reopen the item in a minute and choose Create again: what was built is skipped. |
| `already_exists` on a card | An item of that name exists and this Krusgraph item did not build it. Choose another name. |

**In Claude or another MCP client:** a call that cannot be completed answers with `error`, `kind` and `hint`. The
`kind` you see, and what to do. [First-time errors](/docs/get-started/first-time-errors) has the full steps for the
first ones a new user meets.

| You see | What to do |
| --- | --- |
{{#IF CLIENT_REGISTRATION}}| Claude's connector dialog says "Automatic client registration isn't supported", or the sign-in is refused before Microsoft's page | Add the connector with `{{CONNECT_URL}}` and keep **Register automatically** selected. Claude's dialog registers itself as a client, and `/mcp/connect` is the address that accepts that; connectors added earlier with `{{MCP_URL}}` keep working. |
{{/IF}}| The sign-in loops, or `sign_in` | Reconnect the connector and finish the Microsoft sign-in; a loop usually means multi-factor authentication is waiting. Steps: [First-time errors](/docs/get-started/first-time-errors). |
| `consent` | Your organisation has not consented to the app, or a creating tool needs a permission the app lacks; the answer names it. The dry run still works. Steps: [First-time errors](/docs/get-started/first-time-errors). |
| `no_access` | The workspace or item is not shared with you. Ask its owner for Viewer to read and plan, Contributor to create. Steps: [First-time errors](/docs/get-started/first-time-errors). |
| `capacity` | The workspace's capacity is paused, not assigned or an expired trial. Its administrator resumes it, or a workspace admin assigns the workspace to an active capacity under **Workspace settings → Workspace type → Edit**; wait a minute, then try again. Steps: [First-time errors](/docs/get-started/first-time-errors). |
| `schema_not_found` | That schema has no tables for your sign-in. Try `dbo`, or the schema's exact name; tables created minutes ago need the SQL analytics endpoint's metadata refreshed. Steps: [First-time errors](/docs/get-started/first-time-errors). |
| `timeout` with `started` | A create was sent once and Fabric is still working on it. Do not run the create again. Call the same tool with the same arguments and `check` set to the value under `started` (an operation id, or `name`); that only reads and says how it went. |
| `timeout` without `started` | Fabric or the SQL endpoint did not answer in time. Try again; a paused capacity or a cold SQL endpoint can cause it. |
| `time_limit` | The call's time budget ran out before it was done. Narrow it with `tables`, or call again; a check returns what it counted and a `resume_from` to go on from. |
| `rate_limited` | Too many calls in a short time from you or your organisation. Wait the seconds in `retry_after`, then call again. The limits are on [Known limitations](/docs/reference/known-limitations). |
| `throttled` | Fabric itself is limiting requests because the capacity is busy. Wait a little and try again. |

Every `kind` a tool can answer with, each with an example answer, is on [When a call fails](/docs/reference/when-a-call-fails).

## Answers

Short answers to questions people ask about tables, Power BI and Microsoft Fabric, one question per page, with the steps and how far each part has been tested.

Each page answers its question in a short answer first, then shows it on a small synthetic example with the SQL or lists the steps, says what {{PRODUCT}} does about it and how far each part has been tested, and links to the longer pages. The numbers on these pages come from running that SQL on the synthetic rows shown (in SQLite, in the repository's tests), not from a Fabric workspace.

### {{PRODUCT}} in brief

Facts about {{PRODUCT}} that can be quoted as they are, each with the page it comes from. The test status below is generated from the same record as the tool table, so it changes when a tool is tested.

{{FACTS}}

### Why is my Power BI total doubled?

**Short answer:** the amount you sum belongs to a header row, such as an invoice, but the table you sum it in has one row per line. A join from headers to lines repeats the header amount on every line, so the sum counts each header once per line. Sum the header amount on the header table, or aggregate the lines to one row per header before you join.

<!-- figure:docs-film-why-is-my-power-bi-total-doubled -->
In 42 seconds: three invoices, their lines, and the total that doubles. [Film](/static/media/krusgraph-docs-why-is-my-power-bi-total-doubled.mp4). Made with AI. Synthetic data.
<!-- /figure -->

In Power BI this happens when the header amount sits in a table at line grain: a view or a Power Query merge that joins invoices to their lines, loaded as one table. The report raises no error, so the number looks plausible.

A synthetic example. `invoices` has 3 rows and `invoice_amount` sums to 600. `invoice_lines` has 6 rows: 3 for invoice 1, 1 for invoice 2 and 2 for invoice 3; `line_amount` also sums to 600.

```sql
CREATE TABLE invoices (invoice_id int, customer_id int, invoice_amount decimal(10,2));
INSERT INTO invoices VALUES (1, 1, 200.00), (2, 2, 100.00), (3, 1, 300.00);
CREATE TABLE invoice_lines (invoice_id int, line_no int, line_amount decimal(10,2));
INSERT INTO invoice_lines VALUES (1, 1, 100.00), (1, 2, 50.00), (1, 3, 50.00), (2, 1, 100.00), (3, 1, 200.00), (3, 2, 100.00);
```

The join that doubles (here it more than doubles): it returns 1300, not 600, because invoice 1 is counted 3 times and invoice 3 twice.

```sql
SELECT SUM(i.invoice_amount) AS total
FROM invoices AS i
JOIN invoice_lines AS l ON l.invoice_id = i.invoice_id;
```

To confirm it, compare the rows with the headers across the same join: 6 rows, 3 invoices.

```sql
SELECT COUNT(*) AS join_rows, COUNT(DISTINCT i.invoice_id) AS invoices
FROM invoices AS i
JOIN invoice_lines AS l ON l.invoice_id = i.invoice_id;
```

The fix: sum each amount at its own level. The header amount on `invoices` gives 600; the lines, aggregated to one row per invoice first, give 600 too.

```sql
SELECT SUM(i.invoice_amount) AS total
FROM invoices AS i
JOIN (SELECT invoice_id, SUM(line_amount) AS lines_amount FROM invoice_lines GROUP BY invoice_id) AS l
  ON l.invoice_id = i.invoice_id;
```

In the semantic model, keep `invoices` and `invoice_lines` as two tables with a one-to-many relationship, and put the measure for `invoice_amount` on `invoices`. The longer walk-through is in the article [Why your Fabric totals double when you join orders to order lines](/blog/fabric-totals-double-after-join).

**With {{PRODUCT}}:** `validate_plan` finds this before a report shows it. It reports every header amount that a join with its line rows would repeat, with the line rows per header counted. `semantic_model_draft` puts the sum of such an amount on the header table and does not sum the column by default, with the reason written next to the measure. The [guided demo](/check?example=sample&guide=1) shows the total that doubles on a synthetic shop in your browser.

Why the sum grows by the number of lines per header, as a formula with the shop sample's numbers:
[The total that doubles](/docs/concepts/mathematics#the-total-that-doubles-rows-per-header).

Related questions: [Why is the total not the sum of the rows?](/docs/answers/total-is-not-the-sum-of-the-rows), [Why does a merge give duplicate rows?](/docs/answers/merge-gives-duplicates) and [When does a many-to-many relationship need a bridge table?](/docs/answers/bridge-table-many-to-many)

{{#IF CLIENT_REGISTRATION}}<!-- figure:guide-film-tutorial-doubled-totals -->
Catch a doubled Power BI total, 43 seconds: Start Krusgraph in Claude and let the check show where a join would repeat an amount, before a report does. [Film](/static/media/krusgraph-tutorial-doubled-totals.mp4) · [Captions](/static/media/krusgraph-tutorial-doubled-totals.en.vtt). Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic.
<!-- /figure -->{{/IF}}

### How do I find primary and foreign keys in a Fabric lakehouse?

**Short answer:** a lakehouse has no declared keys, so you find them in two steps. First propose them from the column names (`customer_id` in `customers` is that table's key; `customer_id` in `orders` points at it). Then count the rows: a key must be unique and never NULL, and every value of a foreign key must exist in the key it points at.

A synthetic example: `customers` has 3 rows and `orders` 4, and one order points at a customer that does not exist.

```sql
CREATE TABLE customers (customer_id int, name varchar(50));
INSERT INTO customers VALUES (1, 'Alpha AB'), (2, 'Beta AB'), (3, 'Gamma AB');
CREATE TABLE orders (order_id int, customer_id int, order_total decimal(10,2));
INSERT INTO orders VALUES (10, 1, 120.00), (11, 2, 80.00), (12, 2, 250.00), (13, 4, 80.00);
```

Is `customer_id` a key of `customers`? It is when the rows equal the distinct values and no value is NULL: 3 rows, 3 distinct values, 0 NULLs.

```sql
SELECT COUNT(*) AS row_count, COUNT(DISTINCT customer_id) AS distinct_values,
       SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) AS null_values
FROM customers;
```

Does every `orders.customer_id` exist in `customers`? The orders with no matching customer are the orphans: here 1, order 13.

```sql
SELECT COUNT(*) AS orphans
FROM orders AS o
LEFT JOIN customers AS c ON c.customer_id = o.customer_id
WHERE o.customer_id IS NOT NULL AND c.customer_id IS NULL;
```

A Fabric warehouse can declare keys with `PRIMARY KEY NONCLUSTERED ... NOT ENFORCED`; they are not checked by Fabric, so the same counts apply there.

What a join does on a column that is not a key: [Why does a merge give duplicate rows?](/docs/answers/merge-gives-duplicates)

**With {{PRODUCT}}:** `plan_backend` proposes the keys and relationships by fixed rules and names the rule behind each one: here rule K2 for the key of `customers` and rule R1 for the link from `orders`. A column that could point at two tables is reported, never guessed. `validate_plan` then runs the counts above for every key and relationship and answers with the numbers. The rules are listed on [How relationships are inferred](/docs/concepts/how-relationships-are-inferred).

### How do I create a Fabric IQ ontology from my tables?

**Short answer:** an ontology in Fabric IQ (preview) describes your business as entity types with keys, relationship types between them, and bindings that map each one to a table and its columns. Make the keys and relationships right first, then each table with a key becomes an entity type and each checked relationship a relationship type, bound to the tables they came from.

A synthetic example, with the `customers` and `orders` tables from [How do I find primary and foreign keys in a Fabric lakehouse?](/docs/answers/how-do-i-find-primary-and-foreign-keys-in-a-fabric-lakehouse):

| Ontology part | From the tables |
| --- | --- |
| Entity type `Customer`, key `customer_id` | `customers` (3 rows, 3 distinct keys) |
| Entity type `Order`, key `order_id` | `orders` (4 rows, 4 distinct keys) |
| Relationship type `Order` → `Customer` | `orders.customer_id` = `customers.customer_id` |

Before you bind the relationship, count how many orders find their customer. Here 3 of 4 do; order 13 would be an order with no customer in the ontology.

```sql
SELECT COUNT(*) AS orders, COUNT(c.customer_id) AS with_customer
FROM orders AS o
LEFT JOIN customers AS c ON c.customer_id = o.customer_id;
```

**With {{PRODUCT}}:** `ontology_draft` turns the checked plan into the ontology (entity types, keys, relationship types and bindings) and creates nothing. `create_ontology` answers with a dry run of the same ontology first and creates the Fabric IQ item only when you call it again with `dry_run=false`. More on [Fabric IQ: the same graph as an ontology](/docs/build-from-a-plan/fabric-iq-the-same-graph-as-an-ontology).

### What is an MCP server for Microsoft Fabric?

**Short answer:** MCP, the Model Context Protocol, is an open protocol through which an AI assistant such as Claude or GitHub Copilot in VS Code calls tools on a server. An MCP server for Microsoft Fabric offers Fabric work as such tools: you ask in the chat, the assistant calls a tool, and the tool runs against Fabric with your own sign-in and permissions.

<!-- figure:docs-film-what-is-mcp -->
In 42 seconds: what MCP is, and what an MCP server for Fabric does. [Film](/static/media/krusgraph-docs-what-is-mcp.mp4). Made with AI. Synthetic data.
<!-- /figure -->

<!-- figure:mcp-call -->
Top to bottom. **An AI client:** you ask in plain words, and the client chooses which tool to call. **Named tools on a
server:** each tool has a name, a description and typed inputs; four of {{PRODUCT}}'s are shown, `list_workspaces`,
`plan_backend`, `validate_plan` and `create_semantic_model`. At `/mcp` a creating tool answers with a dry run first;
`/mcp/read` is the [read-only address](/docs/get-started/read-only-address-for-agents-you-build-yourself), with no
creating tools and no row values. **Your own sign-in:** each call runs with your Microsoft sign-in and your
permissions. **Microsoft Fabric:** your tables in a lakehouse, warehouse or SQL database. The Fabric item icons in
the sketch are Microsoft's, shown unchanged beside the names Lakehouse, Warehouse and SQL database.
<!-- /figure -->

An example, on the synthetic tables from [How do I find primary and foreign keys in a Fabric lakehouse?](/docs/answers/how-do-i-find-primary-and-foreign-keys-in-a-fabric-lakehouse). You ask *"How do orders connect to customers, and is the link complete?"*. The assistant calls a tool that finds the join, `orders.customer_id` = `customers.customer_id`, and a tool that counts it: 4 orders, 3 with a customer, 1 orphan. The join it answers with:

```sql
SELECT o.order_id, o.order_total, c.name
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id;
```

Microsoft publishes its own MCP servers for Fabric and Power BI, which manage workspaces and items and run queries; they are listed on [With Microsoft's Fabric MCP servers](/docs/reference/with-microsoft-s-fabric-mcp-servers). Several MCP servers can be added to the same assistant.

**With {{PRODUCT}}:** {{PRODUCT}} is a remote MCP server at `{{CLAUDE_URL}}`. Its tools work out how your tables relate (`plan_backend`, `join_path`), count that against the rows (`validate_plan`) and build Fabric items from the result, each after a dry run. [Connect](/docs/get-started/connect) has the steps for Claude{{#IF CLIENT_REGISTRATION}}, and [Other MCP clients](/docs/get-started/other-mcp-clients) those for VS Code and Cursor, which sign in at `{{CONNECT_URL}}`{{/IF}}.

<!-- figure:docs-film-under-the-hood -->
**Under the hood: a call from Claude.** In 55 seconds: how Claude signs you in, calls a tool and reads the answer, step by step. [Film](/static/media/krusgraph-docs-under-the-hood.mp4). Made with AI. Synthetic data.
<!-- /figure -->

### How do I build a Power BI semantic model from SAP tables in Fabric?

**Short answer:** get the keys and relationships right before the model. Every SAP key starts with the client `MANDT`, and column names such as `VBELN` do not say which document they hold, so name rules alone do not link SAP tables. Plan the links from a list of known SAP keys, count them against the rows, keep header amounts such as `VBAK.NETWR` on the header table, then build the Direct Lake model from that plan.

**Steps:**

1. Land the SAP tables in a lakehouse, mirrored or extracted, with their raw names (`VBAK`, `vbak` or `sap_vbak`).
2. Plan the keys and relationships. For the order-to-cash tables (`VBAK`, `VBAP`, `LIKP`, `LIPS`, `VBRK`, `VBRP`, `KNA1` and others) the keys include `MANDT` and the links come from the SAP pack, each with the rule `SAP pack` and a public SAP source. `VBFA` is listed, not applied, because the document flow is many-to-many.
3. Count the plan against the rows: unique keys, no NULL keys, no references without a match, and the header amounts a join to the items would repeat (`VBAK.NETWR` on every `VBAP` row).
4. Decide. A customised Z table gets no key from the pack; you give it in the review.
5. Build the semantic model from the checked plan, after its dry run, and a report on it.

**With {{PRODUCT}}:** `plan_backend` makes the plan, `validate_plan` counts it and lists the repeated header amounts, and `create_semantic_model` answers with a dry run of the Direct Lake model before it creates anything; the sum of a header amount sits on the header table. `create_report` then draws one page from the model's own measures. Start Krusgraph walks the same path step by step.

**Status:**

- `plan_backend`: built, tested end to end on synthetic data.
- `validate_plan`: built, tested end to end on synthetic data.
- `create_semantic_model`: built, created live on synthetic data and reviewed in Fabric.
- `create_report`: built, created live on synthetic data.
- The SAP pack: draft rules, tested on synthetic SAP-shaped data only; other naming than the raw table names is not
  recognised yet.

**More:** [SAP on Fabric](/docs/concepts/sap-on-fabric), [Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled), the article [From SAP tables to a Power BI report in Fabric](/blog/sap-tables-to-power-bi-report) and [the SAP page](/sap).

### How do I check my lakehouse relationships before building a report?

**Short answer:** count them against the rows. Each key must be unique and never NULL, each reference must find its row, and no header amount may repeat on its line rows. A check that passes shows the data agrees with the relationships today; a person still decides whether each one means the right thing.

**Steps:**

1. Propose the keys and relationships from the table and column names, each with the rule that made it. Columns that could point at two tables are reported, not guessed.
2. Correct what is wrong: a key with `keys`, a missing relationship with `confirmed`.
3. Count: duplicate and NULL key values, references with no matching row (orphans), and header amounts a join would repeat. The answer is counts, never row values.
4. For each finding, decide what to do. `fixes=true` proposes one fix per finding and applies nothing.
5. Keep the review, your decisions and the counts as one file, so the next report starts from them.
6. Build the report only then, and read back what was built.

**With {{PRODUCT}}:** `plan_backend` proposes, `validate_plan` counts (up to 60 keys and relationships per call by default), `review_plan` keeps the file and `verify_build` reads the built items back. In Fabric, the Krusgraph item (public preview) does the same review and check by clicks.

**Status:**

- `plan_backend`: built, tested end to end on synthetic data.
- `validate_plan`: built, tested end to end on synthetic data.
- `review_plan`: built, tested end to end.
- `verify_build`: experimental.
- Proposed fixes (`fixes=true`): experimental.

**More:** [Review, check, then create](/docs/explore-and-check/review-check-then-create), [How do I find primary and foreign keys in a Fabric lakehouse?](/docs/answers/how-do-i-find-primary-and-foreign-keys-in-a-fabric-lakehouse), [Fix data issues](/docs/explore-and-check/fix-data-issues) and [Keep your review](/docs/explore-and-check/keep-your-review).

### How do I create a Fabric data agent from my tables?

**Short answer:** a Fabric data agent answers questions from its instructions, its data source and example queries. Give it joins that were checked: plan the keys and relationships, count them against the rows, then write the plan into the agent's instructions and examples, and create it after a dry run.

**Steps:**

1. Plan the keys and relationships of the tables the agent should answer from.
2. Count the plan against the rows, so the agent is told which joins are safe and which header amounts must not be summed over lines.
3. For SAP order-to-cash data, paste the business questions you have and see which the checked data answers. Each answerable one gets a T-SQL query that can go into the agent as an example.
4. Ask for the data agent. The dry run shows the instructions, the example questions with T-SQL, their sizes against the documented limits and the REST calls. Nothing is created yet.
5. Say yes, and the agent is created or updated in your workspace.

**With {{PRODUCT}}:** `create_data_agent` writes the instructions (business names, safe and unsafe joins, amounts not to sum over lines) and the examples from the plan; only joins `validate=true` counted are called safe. Columns that look like personal data are left out unless you ask for them. `requirements_draft` matches the pasted questions. It needs the delegated permission `Item.ReadWrite.All`; without it the answer names the missing permission, and the dry run still works. The agent is Fabric's own item, and Fabric's AI answers there.

**Agent Guard:** in the dry run, every example query and template `create_data_agent` writes, the requirement examples included, is read against the plan by the same check as [Check SQL from an agent](/docs/explore-and-check/check-sql-from-an-agent). An example that sums or averages a header amount over a one-to-many join, or joins on columns the plan has no relationship for, or on part of a relationship's columns, is dropped before anything is written; the answer's `agent_guard` names each dropped example with the reason, for example "fan-out: SUM(k.NETWR): sap_vbak.NETWR is on sap_vbak, one value per sap_vbak row; the join to sap_vbap repeats it on every sap_vbap row". Nothing is rewritten. An example the check cannot read is kept and named. Gold-view templates are not checked, because the views are not tables of the plan. The agent instructions also list the plan's relationships, under Handling common topics, and tell the agent to join only on them and to ask before any other join.

**Status:**

- `create_data_agent`: experimental.
- `requirements_draft`: experimental.
- In Fabric, the Krusgraph item can build the data agent too, unpublished unless you tick Publish; Krusgraph for Fabric is in public preview.

**More:** [One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces), [Next steps with other workloads](/docs/krusgraph-for-fabric/next-steps-with-other-workloads) and the [tool table](/docs/reference/tools).

### What is a dry run in Krusgraph?

**Short answer:** a dry run is the answer a creating tool gives before it changes anything: what it would create or update in Fabric, with the names, the definitions and the REST calls. Fabric changes only when you say yes and the same tool is called again with `dry_run=false`. No tool deletes an item.

**Steps:**

1. Ask for something to be built, such as a semantic model, a report or an API for GraphQL. The tool answers with its dry run, because `dry_run=true` is the default.
2. Read it: whether an item of that name exists and would be updated, or would be created, and what changes in it. For a semantic model that exists, the dry run lists the diff against the model in Fabric: what would be added, changed and removed, not only the new definition.
3. Say yes. The tool is called again with `dry_run=false` and writes. Start Krusgraph asks once more for the names before it creates.
4. Afterwards, read back what was built and compare it with the dry run.

**With {{PRODUCT}}:** every creating tool works this way (`create_backend`, `create_semantic_model`, `create_report`, `create_ontology`, `create_pipeline`, `create_data_agent`, `publish_catalog` and the others in the tool table). An update that would drop relationships an API has writes nothing and lists them; a report of the same name is left as it is. The dry run of `create_semantic_model` on a model that exists has a `diff` against it, read by rules with getDefinition ("Update would add 2 measures, change 1 relationship, and remove 1 measure added outside the plan: [Margin %]."); without the permission to read it, the dry run says "not compared" and why. A dry run can also state that the build would be of little use yet and which step comes first. `verify_build` compares the built items with their dry runs, by rules, not by AI. In Fabric, the Krusgraph item shows one dry-run card per output before Create.

**Status:**

- The dry run: built, the default of every creating tool. How far each creating tool has been tested is in the [tool table](/docs/reference/tools).
- `verify_build`: experimental.

**More:** [Review, check, then create](/docs/explore-and-check/review-check-then-create), [One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces) and [What the Krusgraph item does](/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does).

### How do I give business users trustworthy numbers in Fabric?

**Short answer:** build every number on links that were counted against the rows, sum each amount at its own level, and keep who decided what. Then build the semantic model, the report and the data agent from that one checked plan, so their numbers agree and each can be traced back to its tables.

**Steps:**

1. Start from the business question, in the business's words, and see which tables and fields answer it.
2. Plan the keys and relationships, each with the rule behind it.
3. Count the plan against the rows, including the header amounts a join would repeat (the total that doubles).
4. Let the person who owns the answer accept or reject each key and relationship, and keep those decisions with the counts.
5. Build the model, the report and the data agent from the same plan, each after a dry run and a yes.
6. Read back what was built, and run the check again when the source changes.

**With {{PRODUCT}}:** `requirements_draft` (SAP order-to-cash), `plan_backend`, `validate_plan`, `review_plan`, the creating tools and `verify_build`, in that order; Start Krusgraph guides through them. `publish_catalog` can write each data product's OneLake catalog entry with the row-check evidence, in a workspace the operator allows. The [Business first](/docs/why/business-first) page describes the goal and what still needs a platform owner today. The examples run on synthetic data.

**Status:**

- `plan_backend`: built, tested end to end on synthetic data.
- `validate_plan`: built, tested end to end on synthetic data.
- `requirements_draft`: experimental.
- `publish_catalog`: experimental.
- `verify_build`: experimental.

**More:** [Business first](/docs/why/business-first), [Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled) and [Keep your review](/docs/explore-and-check/keep-your-review).

### How do I find tables that should join but have no foreign keys?

**Short answer:** propose candidates from the column names, then count the values: how many distinct values of a column are found in another table's key. A high share makes a candidate, not a proof; a person confirms the relationship before anything is built on it.

**Steps:**

1. Let the name rules propose what they can (`customer_id` in `orders` points at `customers`); declared foreign keys, where a warehouse has them, win.
2. For the columns the names left unlinked, count values against the candidate key.
3. Add the relationship you accept as a `confirmed` entry, and count it with the rest.

A synthetic example, with the `customers` and `orders` tables from [How do I find primary and foreign keys in a Fabric lakehouse?](/docs/answers/how-do-i-find-primary-and-foreign-keys-in-a-fabric-lakehouse): of the 3 distinct `customer_id` values in `orders`, 2 are found in `customers`.

```sql
SELECT COUNT(DISTINCT o.customer_id) AS distinct_values, COUNT(DISTINCT c.customer_id) AS found
FROM orders AS o
LEFT JOIN customers AS c ON c.customer_id = o.customer_id;
```

**With {{PRODUCT}}:** `plan_backend` applies the name rules and, with rule R5, counts code and role columns the names left unlinked against the rows. `suggest_relationships` ranks the columns that could point at another table's key and counts the top ones against the data, each with a ready `confirmed` entry; it suggests only. `join_path` shows how two tables connect, with the T-SQL. On the hosted server, `suggest_relationships` and `join_path` are not in the default tool list; the local server has them.

**Status:**

- `plan_backend`: built, tested end to end on synthetic data.
- `suggest_relationships`: built, tested end to end on synthetic data.
- `join_path`: built, tested end to end on synthetic data.

**More:** [How relationships are inferred](/docs/concepts/how-relationships-are-inferred) and [Review, check, then create](/docs/explore-and-check/review-check-then-create).

### How do I keep a semantic model correct when the source changes?

**Short answer:** rebuild it from the plan rather than editing it by hand, and compare it with today's tables whenever they change. Find what a change reaches, count the plan against the rows again, and update the model only after a dry run shows what would change.

**Steps:**

1. Before a change, see which semantic models, APIs, views and data agents build on the table.
2. After the change, plan again and count the plan against the rows. A kept review file marks the checks on changed tables stale.
3. Read the model back and compare it with a dry run built from today's tables.
4. Update the model in place after its dry run. An update replaces the model's definition, so tables, relationships and measures added outside the plan leave it. The dry run lists them: its diff against the model in Fabric says what the update adds, changes and removes, and marks what was added outside the plan.
5. To catch changes you did not hear about, compare the plan every night.

**With {{PRODUCT}}:** `lineage` shows what a change reaches, `validate_plan` and `review_plan` (with `previous`) count and compare, `verify_build` reads the model back, and `create_semantic_model` updates it after a dry run that shows the diff against the live model. `compare_semantic_model` checks a model you already have against the plan, and `create_drift_monitor` makes a nightly notebook and pipeline that compare the plan with the last one; both are not in the hosted server's default tool list.

**Status:**

- `lineage`: built, tested end to end on synthetic data.
- `create_semantic_model`: built, created live on synthetic data and reviewed in Fabric.
- `verify_build`: experimental.
- `compare_semantic_model`: experimental.
- `create_drift_monitor`: built, created live.

**More:** [One plan, five Fabric pieces](/docs/build-from-a-plan/one-plan-five-fabric-pieces), [Keep your review](/docs/explore-and-check/keep-your-review) and the [tool table](/docs/reference/tools).

### When does a many-to-many relationship need a bridge table?

**Short answer:** when a row on one side can match several rows on the other side, and the other way round, as with orders and products or products and tags. A bridge table holds one row for each pair that belongs to each other, and each side relates to the bridge one-to-many. Count the rows per key on both sides first: the need shows in the counts.

**What a bridge table is.** Microsoft's modelling guidance calls it a bridging table: a third table that stores one row for each association between two tables, related to each of them one-to-many. The same guidance advises against relating two dimension tables directly with many-to-many cardinality ([Learn: many-to-many relationship guidance](https://learn.microsoft.com/power-bi/guidance/relationships-many-to-many), read 25 December 2026). A fact table can play the same part: Learn describes a fact table that behaves like a bridging table between two dimension tables ([Learn: bi-directional relationship guidance](https://learn.microsoft.com/power-bi/guidance/relationships-bidirectional-filtering), read the same day).

**An example.** The synthetic shop of [A worked example](/docs/concepts/worked-example) has `orders`, `products` and `order_items`, with one `order_items` row per order line. An order holds several products and a product is in several orders, so `orders` and `products` are many-to-many, and `order_items` is the table between them: 134 rows that pair 60 orders with 8 products.

```sql
SELECT COUNT(*) AS row_count, COUNT(DISTINCT order_id) AS orders, COUNT(DISTINCT product_id) AS products
FROM shop.order_items;
```

**How to spot the need by counting.** Take the pairs you have, in a table or a query, and count the most values one key meets on each side. Here an order holds up to 3 different products, and a product is in up to 25 different orders. More than 1 on both sides is many-to-many, and the pairs need a table of their own. When one of the two numbers is 1, a plain one-to-many relationship does the job and no bridge is needed.

```sql
SELECT
  (SELECT MAX(n) FROM (SELECT COUNT(DISTINCT product_id) AS n FROM shop.order_items GROUP BY order_id) AS o) AS most_products_in_one_order,
  (SELECT MAX(n) FROM (SELECT COUNT(DISTINCT order_id) AS n FROM shop.order_items GROUP BY product_id) AS p) AS most_orders_for_one_product;
```

**Count the pairs before you build on them.** A pair that is in the bridge twice counts everything behind it twice for that pair, and no measure hides that. In the shop, 12 pairs of order and product occur more than once: the 134 rows hold 122 different pairs. For an order line table that is as it should be, because its key is the order and the line number, and one product can be on two lines. For a table that holds nothing but the pairs, each of those rows would be a fault.

```sql
SELECT COUNT(*) AS pairs_more_than_once
FROM (SELECT order_id, product_id FROM shop.order_items GROUP BY order_id, product_id HAVING COUNT(*) > 1) AS d;
```

**In Power BI and Direct Lake.** What Microsoft Learn says, read 25 December 2026:

- The "one" side of a relationship must hold unique values. In an import model a refresh that loads a duplicate into a "one" side column fails ([Learn: model relationships](https://learn.microsoft.com/power-bi/transform-model/desktop-relationships-understand)). In a Direct Lake model queries fail when a one-side column holds duplicates, and the web modelling experience issues no queries to check the cardinality or the cross filter direction you choose ([Learn: Direct Lake overview](https://learn.microsoft.com/fabric/fundamentals/direct-lake-overview)). So in Direct Lake the counting is yours to do before the model is used.
- A filter always passes from the "one" side to the "many" side. To carry it on from the bridge to the other side, one relationship has to filter in both directions. Here the two Learn pages above differ in emphasis: the many-to-many guidance sets one relationship to filter in both directions, and the bi-directional guidance recommends keeping the model's relationships single-direction and turning the second direction on inside the measure that needs it, with the DAX function `CROSSFILTER` ([Learn](https://learn.microsoft.com/dax/crossfilter-function-dax)).
- Across a many-to-many relationship the rows of a visual add up to more than its total, and both are right. [Why is the total not the sum of the rows?](/docs/answers/total-is-not-the-sum-of-the-rows) shows it with the shop's orders.

**With {{PRODUCT}}:** what the plan reports for a bridge, and where it stops.

- `plan_backend` keys a table that has no key column of its own and starts with two or more reference columns by those columns as one key (rule K4, a junction), and makes each of them a relationship to its table. A `product_tags` table with the columns `product_id` and `tag_id`, added to the shop next to a `tags` table, gets the key `product_id` + `tag_id` by K4 and two relationships by R1. An order line table is keyed by its order and line number instead (rule K5): `order_items` by `order_id` + `line_no`.
- `analyze_schema` gives the K4 table the role `bridge`, with the reason "many-to-many pattern: 2 references out and a junction key (K4)". `order_items` gets the role `fact`.
- `validate_plan` counts the key and both references against the rows. For `order_items`: 134 rows, 134 distinct values of `order_id` + `line_no`, and no row without its order or its product. The pair `order_id` + `product_id` is counted only when you give it as the key with `keys`, and then the answer is "not unique: 12 duplicate rows (122 distinct values in 134 rows)".
- `semantic_model_draft` writes the bridge as a table marked with the role bridge and one relationship from the bridge to each side, many to one, with the filter passing from the "one" side.

What it does not do: {{PRODUCT}} does not make a bridge table out of two tables that have none between them, or out of a column that holds a list of values; the pairs must already be a table in the source. The draft never writes a relationship with many-to-many cardinality or with a filter in both directions, and no measure with `CROSSFILTER`; that choice stays with the person who builds the report. One bridge is built by {{PRODUCT}} itself: the table for an accepted link between two systems' documents, described on [Shared ontology](/docs/build-from-a-plan/shared-ontology#links-between-documents-d0-d1).

The numbers on this page are the answers of the SQL above and of the code on the synthetic shop of `fabric_backend/seed.py`, run in SQLite (`tests/test_docs3_forum_pages.py`).

**More:** [How relationships are inferred](/docs/concepts/how-relationships-are-inferred), [Power BI semantic model (Direct Lake)](/docs/items/power-bi-semantic-model-direct-lake) and [Why does a merge give duplicate rows?](/docs/answers/merge-gives-duplicates)

### Why does a merge give duplicate rows?

**Short answer:** because the column you merge on has more than one row per value in the table you bring in. A merge returns one row for every match, so a row with two matches comes out twice, even when neither table holds a duplicate row. Count the rows per key value before you merge, and merge on a column that is unique in the table you look up.

**Why it happens.** In Power Query a left outer merge "keeps all the rows from the left table and brings in any matching rows from the right table" ([Learn: left outer join](https://learn.microsoft.com/power-query/merge-queries-left-outer), read 25 December 2026), and expanding the merged column "expands tables in table[column] into multiple rows and columns" ([Learn: Table.ExpandTableColumn](https://learn.microsoft.com/powerquery-m/table-expandtablecolumn)). The example on the first of those pages looks up a table whose ID is unique, so every row finds at most one match and the row count stays. When the table you look up has two rows for a value, each row that carries that value comes out twice. A join in SQL does the same, and that is why the numbers below can be counted with SQL before the merge is built.

**An example.** In the synthetic shop of [A worked example](/docs/concepts/worked-example), `orders` has 60 rows and `addresses` has 17. Neither table has a duplicate row: `order_id` is unique in `orders` and `address_id` is unique in `addresses`. Both have a `customer_id` column, and a merge on it looks reasonable. It returns 103 rows, not 60.

```sql
SELECT COUNT(*) AS rows_after_merge
FROM shop.orders AS o
LEFT JOIN shop.addresses AS a ON a.customer_id = o.customer_id;
```

**How to count it before you merge.** First ask whether the column is unique in the table you bring in: rows against distinct values. In `addresses` there are 17 rows and 10 distinct values of `customer_id`, so it is not; 7 customers have more than one address.

```sql
SELECT COUNT(*) AS row_count, COUNT(DISTINCT customer_id) AS distinct_values
FROM shop.addresses;
```

Then count the rows the merge will return, without running it: each row of the left table times the rows its value has on the right. Here 103, the number the merge gave. The 43 orders of the customers with two addresses come out twice, and the other 17 once.

```sql
SELECT SUM(a.n) AS rows_after_merge
FROM shop.orders AS o
JOIN (SELECT customer_id, COUNT(*) AS n FROM shop.addresses GROUP BY customer_id) AS a
  ON a.customer_id = o.customer_id;
```

**The fix.** Merge on a column that is unique in the table you look up. An order carries its own address in `ship_to_id`, and `address_id` is unique in `addresses`, so this merge keeps the 60 rows:

```sql
SELECT COUNT(*) AS rows_after_merge
FROM shop.orders AS o
LEFT JOIN shop.addresses AS a ON a.address_id = o.ship_to_id;
```

When no such column exists, bring the table you look up to one row per value first (group it, or keep one row by a stated rule), or leave the two tables apart and relate them in the model. When the duplicates come from a load that appended the same rows again, the merge is not the fault: the table has lost its key, and the same count shows it.

**With {{PRODUCT}}:** `validate_plan` runs that count for every key of the plan and answers with the rows, the distinct values and the NULLs, so a column that cannot be merged on without repeating rows is named before anything is built on it.

- On the shop as it is, all six keys hold: `addresses.address_id` has 17 rows and 17 distinct values. The plan relates `orders` to `addresses` through `ship_to_id` (rule R5, counted in the rows) and never on `customer_id`, because `customer_id` is not the key of `addresses`.
- On the same shop with one fault planted, a second row for one customer (`fabric_backend/shop_faults.py`, described in [PLANTED-FAULTS.md](https://github.com/Krusmaster/fabric-backend/blob/main/docs/PLANTED-FAULTS.md)), the answer for the key of `customers` is "not unique: 1 duplicate rows (10 distinct values in 11 rows)", and every relationship onto it carries "but the target key of customers is not unique, so a row can match more than one". A merge of the 60 orders with those customers returns 68 rows, because the customer with two rows has 8 orders.
- `semantic_model_draft` sets no key on such a table and writes no relationship onto it, with the reason in the draft's README. `validate_plan` with `fixes=true` proposes what to do about the duplicate rows; [Fix data issues](/docs/explore-and-check/fix-data-issues) has the steps.

What it does not do: {{PRODUCT}} reads tables in Fabric, not the steps of a Power Query query, so it does not see a merge inside a dataflow or a semantic model. It counts the keys of the tables the merge reads, and it does not find why a load wrote a row twice.

The numbers on this page are the answers of the SQL above and of the code on the synthetic shop of `fabric_backend/seed.py` and its faulty twin, run in SQLite (`tests/test_docs3_forum_pages.py`).

**More:** [How do I find primary and foreign keys in a Fabric lakehouse?](/docs/answers/how-do-i-find-primary-and-foreign-keys-in-a-fabric-lakehouse), [Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled) and [When does a many-to-many relationship need a bridge table?](/docs/answers/bridge-table-many-to-many)

### Why is the total not the sum of the rows?

**Short answer:** there are three usual causes. A join repeats an amount, so the total is too large. A row belongs to several groups, so the rows add up to more than a total that is right. Or the measure is computed again for the total and is not a sum of the rows shown. The first is a fault in the data model and can be counted; the other two are how the numbers are meant to behave.

The examples use the synthetic shop of [A worked example](/docs/concepts/worked-example).

**1. A join repeats an amount: the total is wrong.** `products` has 8 rows and the values of `products.list_price` sum to 1666.6. Join `products` to `order_items` and sum the same column over the joined rows, and the answer is 22610.9, because each product is counted once per order line: 134 joined rows for 8 products.

```sql
SELECT SUM(list_price) AS price_once FROM shop.products;
```

```sql
SELECT SUM(p.list_price) AS price_over_the_join, COUNT(*) AS joined_rows, COUNT(DISTINCT p.product_id) AS products
FROM shop.products AS p
JOIN shop.order_items AS i ON i.product_id = p.product_id;
```

The sign: more joined rows than rows in the table the amount sits on. The fix is to sum each amount in its own table, or to bring the other table to one row per key before the join. [Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled) walks through it, and [The total that doubles](/docs/concepts/mathematics#the-total-that-doubles-rows-per-header) has the formula.

**2. A row belongs to several groups: the total is right and the rows are right.** Count the orders per product category. An order with a bike and a helmet is in two categories, so the three rows, 39, 22 and 44, add up to 105, and the shop has 60 orders. Nothing is wrong: each row answers "how many orders held something from this category", and the total answers "how many orders".

```sql
SELECT c.name AS category, COUNT(DISTINCT i.order_id) AS orders
FROM shop.order_items AS i
JOIN shop.products AS p ON p.product_id = i.product_id
JOIN shop.categories AS c ON c.id = p.category_id
GROUP BY c.name
ORDER BY c.name;
```

```sql
SELECT COUNT(DISTINCT order_id) AS orders FROM shop.order_items;
```

Microsoft's guidance has the same case with customers and joint accounts, calls such numbers non-additive, and advises telling the readers of the report so ([Learn: many-to-many relationship guidance](https://learn.microsoft.com/power-bi/guidance/relationships-many-to-many), read 25 December 2026). [When does a many-to-many relationship need a bridge table?](/docs/answers/bridge-table-many-to-many) has the counting.

**3. The measure is computed again for the total.** In a Power BI table or matrix, "by default the total row shows the result of evaluating the field across the entire filter context of the report page" ([Learn: tables in Power BI reports](https://learn.microsoft.com/power-bi/visuals/power-bi-visualization-tables), read 25 December 2026). The total is the measure run once more over all the rows behind the visual, and no row shown is added to another. For a plain sum the two agree. For a highest value, an average, a distinct count or a measure with a condition in it they do not. The highest list price per category is 59, 899 and 6.5; the total row shows 899, the highest of all, and not 964.5.

```sql
SELECT c.name AS category, MAX(p.list_price) AS highest_price
FROM shop.products AS p
JOIN shop.categories AS c ON c.id = p.category_id
GROUP BY c.name
ORDER BY c.name;
```

```sql
SELECT MAX(list_price) AS highest_price FROM shop.products;
```

When the total should be the sum of the rows shown, the same Learn page describes custom totals for a table or matrix, and a measure can be written to sum over the groups.

**Filter direction: every row shows the same number.** A related sign is a visual where each row repeats the grand total. Learn's rule is that a filter always passes from the "one" side of a relationship to the "many" side, and the other way only when the relationship filters in both directions ([Learn: model relationships](https://learn.microsoft.com/power-bi/transform-model/desktop-relationships-understand), read 25 December 2026). In the shop a category filters `products`, and `products` filters `order_items`, but `order_items` is on the "many" side of `orders`, so the filter stops there. By that rule a count of the rows of `orders` per category would show all 60 orders on every row. Counting the distinct `order_id` values in `order_items`, as the SQL of cause 2 does, gives 39, 22 and 44. Learn's own example of this is in the many-to-many guidance above, where both customers show the total until one relationship filters in both directions.

**With {{PRODUCT}}:** the first cause is the one it counts.

- `validate_plan` reports every amount that sits on a table other rows point at, with the rows per row counted: for `products.list_price`, 16.75 `order_items` rows for each `products` row on average, between 13 and 27. Its advice for the shop reads "Aggregate list_price on products (one row per products) and join the result, or sum a order_items amount; never SUM(products.list_price) over order_items rows."
- `semantic_model_draft` does not sum such a column by default (`summarizeBy: none` on `products.list_price`) and writes the shop's order amount as quantity times price over the order lines.
- Every relationship in the draft filters one way, from the "one" side. The draft writes no filter in both directions.

What it does not do: {{PRODUCT}} does not read the DAX of your measures and does not look at a report, so it cannot tell which of the three causes is behind a total you see. Causes 2 and 3 are outside its checks. It reports where a join would repeat an amount, and whether a report sums the amount that way is not in the plan.

The numbers on this page are the answers of the SQL above and of the code on the synthetic shop of `fabric_backend/seed.py`, run in SQLite (`tests/test_docs3_forum_pages.py`); the sums 1666.6 and 22610.9 and the rows per product are the ones on [A worked example](/docs/concepts/worked-example).

**More:** [Why is my Power BI total doubled?](/docs/answers/why-is-my-power-bi-total-doubled), [Review, check, then create](/docs/explore-and-check/review-check-then-create), [Why does a merge give duplicate rows?](/docs/answers/merge-gives-duplicates) and [What does "Can't determine relationships between the fields" mean?](/docs/answers/cant-determine-relationships)

### What does "Can't determine relationships between the fields" mean?

**Short answer:** the visual uses columns from two tables that are related only through a third, and Power BI finds no rule for which rows of the one belong with which rows of the other. The keys can be correct and both relationships in place. Group by a column of the table they share, and let a measure add up each of the two on its own. A many-to-many relationship between the two is among Learn's steps against the error, but the rows can then add up to more than the total.

**What it means.** Microsoft Learn describes the case with two fact tables, `Sales` and `Purchases`, that both point at `Product`: the two are "indirectly Many to Many", Power BI "can't infer a default constraint solely based on the relationships", and instead of returning every combination of the two tables it shows the error in the visual ([Learn: create and manage relationships](https://learn.microsoft.com/power-bi/transform-model/desktop-create-and-manage-relationships), under "Relationships between fields can't be determined", read 29 December 2026).

**Why the keys can be fine.** Take three tables. A customer has contacts, and a customer has invoices:

| Contact (contact_info) | belongs to | | Invoice (invoices) | belongs to |
|---|---|---|---|---|
| 1, email | Alpha AB | | 1, amount 100 | Alpha AB |
| 2, phone | Alpha AB | | 2, amount 50 | Alpha AB |
| 3, email | Beta AB | | 3, amount 70 | Beta AB |

`customers.customer_id` is unique, every contact and every invoice finds its customer, and both relationships are one-to-many. Nothing is wrong with them. What the tables do not hold is which contact an invoice belongs to: they only say that both belong to Alpha AB. Put `contact_info[channel]` and `invoices[invoice_id]` in one visual, and that is the question Power BI is asked.

<!-- figure:meet-in-parent -->
- `contact_info` and `invoices` both point at `customers`. No line goes from a contact to an invoice.
- Invoices summed once: 220.
- Invoices summed after both tables are joined through `customers`: 370. The join has 5 pairs of rows, and the two invoices of Alpha AB are read once for each of its two contacts.
<!-- /figure -->

The same three tables in SQL show what goes wrong when the two are joined anyway. The amounts sum to 220:

```sql
SELECT SUM(amount) AS amount FROM invoices;
```

Joined through the customer, they sum to 370:

```sql
SELECT SUM(i.amount) AS amount
FROM customers AS c
JOIN contact_info AS k ON k.customer_id = c.customer_id
JOIN invoices AS i ON i.customer_id = c.customer_id;
```

**What a many-to-many relationship does.** Two pages on Learn point in different directions here, both read 29 December 2026:

- The page about the error lists, among the steps to try, to use "a direct Many to Many relationship" between the two tables ([Learn: create and manage relationships](https://learn.microsoft.com/power-bi/transform-model/desktop-create-and-manage-relationships)).
- The modelling guidance says of two fact tables: "Generally, we don't recommend that you relate two fact tables directly by using many-to-many cardinality", and recommends dimension tables that relate to both, one-to-many ([Learn: many-to-many relationship guidance](https://learn.microsoft.com/power-bi/guidance/relationships-many-to-many)). The same page shows customers with joint accounts whose balances, 75 and 275, stand over a total of 275, and calls such numbers non-additive.

Our conclusion for the example: relate `contact_info` to `invoices` on `customer_id`, with contacts filtering invoices, and the error is gone. A visual of amount per channel then has 220 on the row email and 150 on the row phone. The rows add up to 370 and the total is 220. Each row is right as an answer to "how much was invoiced to customers with this kind of contact", because Alpha AB has both kinds. No row says how much was invoiced through a channel, and the tables cannot say it.

```sql
SELECT k.channel, SUM(i.amount) AS amount
FROM invoices AS i
JOIN (SELECT DISTINCT customer_id, channel FROM contact_info) AS k ON k.customer_id = i.customer_id
GROUP BY k.channel
ORDER BY k.channel;
```

**What to do instead.**

1. **Group by the table they share.** Put `customers[name]` in the visual and one measure for each of the two tables. Learn's guidance above describes it: the visual can group by any column of the dimension table and summarize the columns of any related fact table. Each table is added up on its own, so nothing is repeated: Alpha AB has 2 contacts and 150, Beta AB has 1 contact and 70, and the total is 3 and 220.
2. **Ask the source for the link you miss.** When an invoice does belong to one contact, that is a column on `invoices`, and a relationship of its own.
3. **Know what a measure changes.** Learn's steps also say to add a summarized column or a measure to the visual, and that Power BI then returns the combinations for which it is not blank. That removes the error. It does not move a filter: with both relationships filtering one way, from `customers`, a contact does not filter invoices, and by that rule `SUM(invoices[amount])` shows 220 on every channel. Learn's troubleshooting table names the same sign, "The visual displays the same value for each grouping", and the reason that relationships are not propagating between the tables ([Learn: relationship troubleshooting guidance](https://learn.microsoft.com/power-bi/guidance/relationships-troubleshoot), read 29 December 2026).
4. **When you do want the amount per channel,** let the one measure that needs it filter the other way. Learn recommends that over a relationship that always filters both ways, with the function `CROSSFILTER` ([Learn: bi-directional relationship guidance](https://learn.microsoft.com/power-bi/guidance/relationships-bidirectional-filtering), read 29 December 2026). The measure is below.

Point 1 in SQL, each table brought to one row per customer before the join:

```sql
SELECT c.name, k.contacts, i.amount
FROM customers AS c
LEFT JOIN (SELECT customer_id, COUNT(*) AS contacts FROM contact_info GROUP BY customer_id) AS k ON k.customer_id = c.customer_id
LEFT JOIN (SELECT customer_id, SUM(amount) AS amount FROM invoices GROUP BY customer_id) AS i ON i.customer_id = c.customer_id
ORDER BY c.name;
```

Point 4 as a measure, Learn's pattern written by us for these tables:

```dax
Invoiced to customers with this contact =
CALCULATE(
    SUM(invoices[amount]),
    CROSSFILTER(contact_info[customer_id], customers[customer_id], BOTH)
)
```

It needs both one-to-many relationships in the model, active, on exactly these columns: `CROSSFILTER` uses relationships that exist, and returns an error when the columns are not part of one ([Learn: CROSSFILTER](https://learn.microsoft.com/dax/crossfilter-function-dax), read 29 December 2026). By those rules it gives the 220 and 150 above over a total of 220, so say next to the visual that the rows overlap.

**Leave the relationships filtering one way.** For two tables that share a lookup table, Learn says to avoid the setting Both ([Learn: create and manage relationships](https://learn.microsoft.com/power-bi/transform-model/desktop-create-and-manage-relationships)). In the example a filter on `invoices` would reach `customers` and, through it, `contact_info`: filter to one invoice of Beta AB, and the contacts of Alpha AB are gone from every count on the page.

**With {{PRODUCT}}:** the shape is in the plan, before a visual meets it.

- `join_path` from `contact_info` to `invoices` gives the way through `customers` and says what it does: it "goes up to customers and down again: each contact_info row is joined to every invoices row that shares its customers row, not to one row of its own, and totals can repeat".
- `validate_plan` with `query` set to the second SQL above warns that `invoices` and `contact_info` meet only in `customers`, names the shared key `customers.customer_id`, and says what to do: aggregate each table per customer first and then join, or use `EXISTS` when the other table is only a filter. The SQL under point 1 gets no such warning. A query that groups by `channel` is listed as not judged, because the text does not tell whether a customer has two contacts of the same kind. [Check SQL from an agent](/docs/explore-and-check/check-sql-from-an-agent) has the rules.
- `compare_semantic_model`, for a model you already have, names a relationship that filters both ways, the table that is shared, and the other tables that filter reaches.
- `semantic_model_draft` writes both relationships one-to-many, filtering one way from `customers`, and no many-to-many relationship between the two.
- [/check](/check) in the browser shows the keys and both links of files you drop there. It takes no query, so it does not show this warning.

On the hosted server, `join_path` and `compare_semantic_model` are not in the default tool list; the local server has them.

What it does not do: {{PRODUCT}} does not look at a report and does not read the DAX of your measures, so it does not see the error or which fields caused it. It reads the tables, the plan, a query you give it, and a model's relationships.

The numbers on this page are the answers of the SQL above on the rows shown, run in SQLite (`tests/test_meet1_docs_page.py`). What the visuals show follows from the rules on the Learn pages linked.

**More:** [When does a many-to-many relationship need a bridge table?](/docs/answers/bridge-table-many-to-many), [Why is the total not the sum of the rows?](/docs/answers/total-is-not-the-sum-of-the-rows) and [Check SQL from an agent](/docs/explore-and-check/check-sql-from-an-agent)
