// 2026-12-27, round FILMSYS1. The three films, each in two formats (wide 16:9, tall 9:16). English, no voice.
// Every claim is in the repository on main (27 December 2026); the sources per scene are in ../README.md.
// Coral only in the one problem scene of each film; one mascot per scene at most, none in the problem scene, Builder
// only in build scenes. Invented company names only (the multi-system demo's "Kilo Foods").
(function () {
  const W = KG.WIDE;
  const FILMS = {};

  // ---------------------------------------------------------------- 1. Snowflake or Azure Databricks to Fabric
  FILMS.migration = W ? [
    { intro: true, d: 5, h: 'From Snowflake or Azure Databricks to Microsoft Fabric', sub: 'through Krusgraph', size: 92, m: { pose: 'point', at: 1.4 } },
    { coral: true, d: 9, h: 'Declared is not enforced', el: [{ type: 'cards', items: [
      { t: 'Azure Databricks', s: 'Primary and foreign keys are informational only.', icon: 'cross', tone: 'coral' },
      { t: 'Snowflake, standard tables', s: 'Primary and foreign keys are optional, not enforced.', icon: 'cross', tone: 'coral' }] }],
      cap: 'A key can be declared and still not hold in the rows.' },
    { d: 9, h: "Land it with Microsoft's tools", el: [{ type: 'fan', srcs: [{ t: 'Primary systems', s: 'ERP and CRM' }, { t: 'Snowflake' }, { t: 'Azure Databricks' }],
      mid: { t: ['Mirroring', 'Copy job', 'OneLake shortcuts'], s: 'set up by a person' }, out: { t: 'OneLake', s: 'in your Fabric' } }],
      cap: 'Krusgraph does not move the rows.' },
    { d: 7, h: 'Krusgraph reads two things', el: [{ type: 'cards', row: true, items: [
      { t: 'The metadata export', s: ['declared keys and links,', 'counts from before'], icon: 'dot' },
      { t: 'The landed rows', s: ['in Fabric, with your', 'own Microsoft sign-in'], icon: 'dot' }] }],
      m: { pose: 'explain', at: 1.2 } },
    { d: 8, h: 'Count every declared key', el: [{ type: 'tiles', w: 600, items: [{ n: '3 of 4', l: 'declared keys unique' }, { n: '1 of 3', l: 'declared links without orphans' }] }],
      cap: 'In the sample export, counted after landing.', m: { pose: 'notice', at: 2.0 } },
    { d: 8, h: 'Compare before and after', el: [{ type: 'code', every: .45, w: 1320, file: 'before and after, side by side', lines: [
      'order_lines            rows    6 -> 5    -1', 'order_lines.quantity   total  12 -> 11   -1', 'events                 no count after',
      { s: '# the duplicate key and orphans: there before too', c: true }] }] },
    { d: 7, h: 'Then the migration report', el: [{ type: 'cards', every: .45, w: 1000, items: [
      { t: 'A plan for every object', icon: 'tick' }, { t: 'What mirroring does not carry', icon: 'tick' }, { t: 'Declared keys against the rows', icon: 'tick' }] }],
      m: { pose: 'rest', at: 1.6 } },
    { d: 7, h: 'A dry run first', el: [{ type: 'chat', text: 'Yes, create them.', at: .2, w: 900 }, { type: 'note', at: 1.6, text: 'Nothing is created until you confirm.' }],
      m: { kind: 'thinker', pose: 'think', at: 1.0 } },
    { d: 9, h: 'Built from the same plan', el: [{ type: 'chips', w: 1360, names: ['API for GraphQL', 'Semantic model', 'Report', { t: 'Fabric IQ ontology', tag: 'preview' }, 'Views', 'Notebooks and a pipeline', 'Data agent'] }],
      cap: 'Each one with your own Microsoft sign-in.', m: { kind: 'builder', pose: 'working', at: 1.8 } },
    { d: 8, h: 'And new data products', el: [{ type: 'cards', every: .45, items: [
      { t: 'Customer 360', s: 'one row per customer, system and currency', icon: 'tick', tone: 'sage' },
      { t: 'Quote to cash', s: 'won, ordered and invoiced, per customer and month', icon: 'tick', tone: 'sage' },
      { t: 'Behind an operator switch', s: 'built only after you accept a customer link', icon: 'switch' }] }],
      m: { pose: 'celebrate', at: 1.8 } },
    { end: true, d: 7, h: 'Count the keys before you trust them.', fine: ['The migration tools sit behind an operator switch.',
      { t: 'Not yet tried live on Snowflake, Azure Databricks or Fabric.', ink: true }, 'Not affiliated with Microsoft, Snowflake or Databricks.'] },
  ] : [
    { intro: true, coral: true, d: 3.6, h: 'Declared keys: do they hold?', sub: 'In Snowflake and Databricks they are not enforced.', size: 112 },
    { d: 4.6, h: "Land it with Microsoft's tools", el: [{ type: 'flow', every: .4, steps: [{ t: 'Snowflake or', s: 'Azure Databricks' }, { t: 'Mirroring, Copy job', s: 'or OneLake shortcuts' }, { t: 'OneLake' }] }] },
    { d: 4.6, h: 'Krusgraph counts every declared key', el: [{ type: 'tiles', items: [{ n: '3 of 4', l: 'declared keys unique' }] }, { type: 'note', at: .8, text: 'In the sample export.' }],
      m: { pose: 'notice', at: 1.6, y: 1260 } },
    { d: 4.6, h: 'Before and after', el: [{ type: 'code', every: .4, w: 920, lines: ['order_lines  6 -> 5', 'quantity    12 -> 11', 'events      no count after'] }, { type: 'note', at: 1.4, text: 'Then the migration report.' }] },
    { d: 4.6, h: 'A dry run, then your yes', el: [{ type: 'chat', text: 'Yes, create them.' }, { type: 'note', at: 1.4, text: 'Nothing is created until you confirm.' }],
      m: { kind: 'thinker', pose: 'think', at: 1.0, y: 1250 } },
    { d: 4.8, h: 'Built from the same plan', el: [{ type: 'chips', names: ['API for GraphQL', 'Semantic model', { t: 'Fabric IQ ontology', tag: 'preview' }, 'Data agent'] }],
      m: { kind: 'builder', pose: 'working', at: 1.6, y: 1260 } },
    { d: 4.6, h: 'And new data products', el: [{ type: 'cards', items: [{ t: 'Customer 360', icon: 'tick', tone: 'sage' }, { t: 'Quote to cash', icon: 'tick', tone: 'sage' }] }],
      m: { pose: 'celebrate', at: 1.4, y: 1240 } },
    { end: true, d: 5.4, h: 'Count the keys before you trust them.', fine: ['Behind an operator switch.', { t: 'Not yet tried live.', ink: true }, 'Not affiliated with Microsoft,', 'Snowflake or Databricks.'] },
  ];

  // ---------------------------------------------------------------- 2. One customer, many systems
  FILMS['one-customer'] = W ? [
    { intro: true, d: 5, h: 'One customer, many systems', sub: 'Found by keys, not by names', m: { pose: 'point', at: 1.4 } },
    { coral: true, d: 9, h: 'A name is not a key', el: [{ type: 'pair', w: 500,
      a: { sys: 'ERP · customer', lines: ['Kilo Foods AB', 'Sweden'], mono: false }, b: { sys: 'CRM · account', lines: ['Kilo Foods Ltd', 'United Kingdom'], mono: false },
      link: { t: 'Same name', s: 'two companies', icon: 'cross' } }], cap: 'A join on the name alone would make them one customer.' },
    { d: 9, h: 'Each system lands in OneLake', el: [{ type: 'fan', sw: 560, mw: 560, ow: 300, srcs: [{ t: 'ERP', s: 'SAP, Business Central' }, { t: 'CRM', s: 'Dataverse, Salesforce' }, { t: 'Service desk', s: 'Zendesk' }, { t: 'Files', s: 'Excel, CSV' }],
      mid: { t: ['Mirroring, Copy job,', 'Dataflow Gen2,', 'shortcuts'], s: "Microsoft's routes" }, out: { t: 'OneLake' } }], cap: 'Set up by a person. Krusgraph reads the landed tables.' },
    { d: 9, h: 'Match on keys first', el: [{ type: 'cards', every: .5, items: [
      { t: 'M0 · a declared key', s: "a column that holds the other system's customer number", icon: 'tick' },
      { t: 'M1 · the same identifier', s: 'a VAT id or organisation number on both sides', icon: 'tick' },
      { t: 'A name or a web domain only', s: 'a review item, never joined', icon: 'dot' }] }], m: { pose: 'explain', at: 2.2 } },
    { d: 9, h: 'Check digits before a match', el: [{ type: 'pair', w: 460,
      a: { sys: 'ERP · customer', lines: ['556000-0002'] }, b: { sys: 'CRM · account', lines: ['556000-0002'] },
      link: { t: 'Check digit fails', s: 'a finding, never a match', icon: 'cross' } }],
      cap: ['Organisation numbers, VAT ids, LEI, IBAN and GLN.', 'Behind an operator switch.'] },
    { d: 7, h: 'A person accepts the link', el: [{ type: 'cards', w: 980, items: [{ t: 'M1 · VAT id, one to one', s: 'Accept is offered', icon: 'tick', tone: 'sage' }] },
      { type: 'note', at: 1.0, text: 'Nothing is joined until you accept it.' }], m: { kind: 'thinker', pose: 'think', at: 1.2 } },
    { d: 9, h: 'One customer_key across systems', el: [{ type: 'fan', sw: 580, mw: 440, ow: 440, srcs: [{ t: 'SAP orders', size: 40 }, { t: 'Business Central invoices', size: 40 }, { t: 'Salesforce orders', size: 40 }, { t: 'Dataverse cases', size: 40 }, { t: 'Zendesk tickets', size: 40 }],
      mid: { t: 'customer_key', s: 'from the accepted links' }, out: { t: 'gold.dim_customer', size: 40 } }] },
    { d: 8, h: 'Customer 360', el: [{ type: 'code', every: .35, w: 1300, file: 'gold.customer_360', lines: [
      { s: '# one row per customer, system, table and currency', c: true }, 'documents        orders, invoices, cases', 'open_documents   where the status values were read', 'amount           the table\'s own amount'] }],
      m: { pose: 'celebrate', at: 2.2 } },
    { d: 8, h: 'Quote to cash', el: [{ type: 'flow', w: 400, steps: [{ t: 'Won', s: 'gold.q2c_won' }, { t: 'Ordered', s: 'gold.q2c_ordered' }, { t: 'Invoiced', s: 'gold.q2c_invoiced' }] }],
      cap: 'A row link only where an accepted link joins the documents.' },
    { d: 7, h: 'Never summed across systems', el: [{ type: 'cards', every: .5, w: 1100, items: [
      { t: 'A CRM order and its ERP order', s: 'one sale, held twice', icon: 'dot' }, { t: "Every measure is one system's table", s: 'and one currency at a time', icon: 'dot' }] }] },
    { end: true, d: 7, h: 'Keys first. Names only for review.', fine: ['Customer 360 and quote to cash sit behind an operator switch.', { t: 'Not yet tried live.', ink: true }, 'Not affiliated with Microsoft or the systems shown.'] },
  ] : [
    { intro: true, coral: true, d: 3.6, h: 'Same customer, four systems?', sub: 'Never join on the name alone.', size: 112 },
    { d: 4.8, h: 'Match on keys first', el: [{ type: 'cards', every: .45, items: [{ t: 'M0 · a declared key', icon: 'tick' }, { t: 'M1 · the same VAT id', icon: 'tick' }, { t: 'Name only: for review', icon: 'dot' }] }],
      m: { pose: 'explain', at: 1.6, y: 1260 } },
    { d: 4.8, h: 'Check digits first', el: [{ type: 'code', w: 860, lines: ['556000-0002'] }, { type: 'cards', at: .6, w: 860, items: [{ t: 'Check digit fails', s: 'a finding, never a match', icon: 'cross' }] }] },
    { d: 4.6, h: 'A person accepts the link', el: [{ type: 'cards', items: [{ t: 'M1 · VAT id, one to one', s: 'Accept is offered', icon: 'tick', tone: 'sage' }] }],
      m: { kind: 'thinker', pose: 'think', at: 1.0, y: 1150 } },
    { d: 4.8, h: 'One customer_key', el: [{ type: 'flow', every: .4, steps: [{ t: 'ERP, CRM', s: 'service desk' }, { t: 'customer_key' }, { t: 'gold.dim_customer' }] }] },
    { d: 4.8, h: 'Customer 360 and quote to cash', el: [{ type: 'chips', mono: true, size: 44, names: ['gold.customer_360', 'gold.q2c_won', 'gold.q2c_ordered', 'gold.q2c_invoiced'] }],
      m: { pose: 'celebrate', at: 1.6, y: 1250 } },
    { d: 4.6, h: 'Never summed across systems', el: [{ type: 'cards', items: [{ t: 'One sale, held twice', s: 'a CRM order and its ERP order', icon: 'dot' }] }] },
    { end: true, d: 5.4, h: 'Keys first. Names only for review.', fine: ['Behind an operator switch.', { t: 'Not yet tried live.', ink: true }, 'Not affiliated with Microsoft', 'or the systems shown.'] },
  ];

  // ---------------------------------------------------------------- 3. Systems and integration options
  const WID = [470, 650, 400];
  FILMS.systems = W ? [
    { intro: true, d: 5, h: 'Your systems, into Fabric', sub: 'What Krusgraph knows before it sees your tables', m: { pose: 'point', at: 1.4 } },
    { coral: true, d: 8, h: 'Every system names its keys its own way', el: [{ type: 'chips', mono: true, w: 1400, names: ['KNA1.KUNNR', 'Account.Id', 'account.accountid', 'organizations.id', 'customers.CustomerNumber'] }],
      cap: 'Without knowing the system, a key is a guess.' },
    { d: 8, h: 'Three things Krusgraph can know', el: [{ type: 'cards', every: .45, items: [
      { t: 'A knowledge pack', s: "the keys and links of a known system's tables", icon: 'tick' },
      { t: 'A source card', s: 'which route brings the system into Fabric', icon: 'tick' },
      { t: 'A customer master', s: 'for the match across systems', icon: 'tick' }] }], m: { pose: 'explain', at: 2.0 } },
    { d: 10, h: 'ERP', el: [{ type: 'table', widths: WID, cols: ['System', 'Into Fabric (Microsoft Learn)', 'Krusgraph has'], rows: [
      ['SAP S/4HANA or ECC', ['Mirroring through SAP Datasphere', 'Copy job'], 'pack and card'],
      ['Business Central', ['Its own mirroring (preview)', 'Dataflow Gen2'], 'pack and card'],
      ['Finance and Supply Chain', ['Link to Microsoft Fabric', 'through Dataverse'], 'card'],
      ['Fortnox', ['No connector:', 'a notebook over the API'], 'card']] }] },
    { d: 9, h: 'CRM', el: [{ type: 'table', widths: WID, cols: ['System', 'Into Fabric (Microsoft Learn)', 'Krusgraph has'], rows: [
      ['Dataverse', ['Link to Microsoft Fabric', 'Copy job'], 'pack and card'],
      ['Salesforce', ['Copy job', 'Dataflow Gen2'], 'pack and card'],
      ['HubSpot', ['No connector:', 'a notebook over the API'], 'card']] }] },
    { d: 9, h: 'Service desks', el: [{ type: 'table', widths: WID, cols: ['System', 'Into Fabric (Microsoft Learn)', 'Krusgraph has'], rows: [
      ['Zendesk', ['Dataflow Gen2 with the', 'Zendesk Data connector'], ['pack and card', 'customer master']],
      ['ServiceNow', ['Copy job or a pipeline'], ['card only', 'field names not read']]] }],
      cap: 'Both behind an operator switch.' },
    { d: 9, h: 'Databases, files and data platforms', el: [{ type: 'table', widths: WID, cols: ['Source', 'Into Fabric (Microsoft Learn)', 'Krusgraph has'], rows: [
      ['SQL Server', ['Mirroring', 'Copy job'], 'card'],
      ['Excel or CSV files', ['A shortcut to SharePoint', 'or OneDrive; an upload'], 'card'],
      ['Snowflake, Azure Databricks', ['Mirroring', 'Copy job'], ['migration plan', 'and report (switch)']]] }] },
    { d: 9, h: 'From any one system', el: [{ type: 'chips', w: 1400, names: ['API for GraphQL', 'Semantic model', 'Report', { t: 'Fabric IQ ontology', tag: 'preview' }, 'Views', 'Notebooks', 'Pipeline', 'Data agent', 'Drift monitor'] }],
      cap: 'A dry run first; created after your yes.', m: { kind: 'builder', pose: 'working', at: 2.2 } },
    { d: 8, h: 'With other systems', el: [{ type: 'flow', w: 400, steps: [{ t: 'Shared customer', s: 'accepted links' }, { t: 'Customer 360', tone: 'sage' }, { t: 'Quote to cash', tone: 'sage' }] },
      { type: 'note', at: 1.6, text: 'Products and suppliers across systems too. Behind operator switches.' }], m: { pose: 'celebrate', at: 2.4 } },
    { d: 7, h: 'Coming next', el: [{ type: 'cards', every: .5, w: 1100, items: [
      { t: 'One docs page per system', s: 'in review, not yet published', icon: 'dot' },
      { t: 'The ingest plan tool', s: 'experimental, behind an operator switch', icon: 'switch' }] }], m: { pose: 'rest', at: 1.6 } },
    { end: true, d: 7, h: 'Know the system. Count the rows.', fine: ['Every key and link is still counted on your rows.', { t: 'Not yet tried live end to end.', ink: true }, 'Not affiliated with Microsoft or the systems shown.'] },
  ] : [
    { intro: true, coral: true, d: 3.6, h: 'Which system is it?', sub: 'Every system names its keys its own way.', size: 116 },
    { d: 4.8, h: 'Three things Krusgraph knows', el: [{ type: 'cards', every: .4, items: [{ t: 'A knowledge pack', icon: 'tick' }, { t: 'A source card', icon: 'tick' }, { t: 'A customer master', icon: 'tick' }] }],
      m: { pose: 'explain', at: 1.6, y: 1250 } },
    { d: 4.8, h: 'ERP', el: [{ type: 'cards', every: .4, items: [{ t: 'SAP', s: ['Mirroring through SAP', 'Datasphere, or Copy job'], icon: 'dot' }, { t: 'Business Central', s: 'its own mirroring (preview)', icon: 'dot' }] }] },
    { d: 4.8, h: 'CRM', el: [{ type: 'cards', every: .4, items: [{ t: 'Dataverse', s: 'Link to Microsoft Fabric', icon: 'dot' }, { t: 'Salesforce', s: 'Copy job, Dataflow Gen2', icon: 'dot' }] }] },
    { d: 4.8, h: 'Service desks', el: [{ type: 'cards', every: .4, items: [{ t: 'Zendesk', s: 'Dataflow Gen2', icon: 'dot' }, { t: 'ServiceNow', s: 'Copy job', icon: 'dot' }] }, { type: 'note', at: 1.2, text: 'Behind an operator switch.' }] },
    { d: 4.8, h: 'Databases and files', el: [{ type: 'cards', every: .4, items: [{ t: 'SQL Server', s: 'Mirroring, Copy job', icon: 'dot' }, { t: 'Excel or CSV', s: 'a shortcut or an upload', icon: 'dot' }] }] },
    { d: 4.8, h: 'Then build from the plan', el: [{ type: 'chips', names: ['API for GraphQL', 'Semantic model', { t: 'Fabric IQ ontology', tag: 'preview' }, 'Data agent'] }],
      m: { kind: 'builder', pose: 'working', at: 1.6, y: 1260 } },
    { end: true, d: 5.4, h: 'Know the system. Count the rows.', fine: [{ t: 'Not yet tried live end to end.', ink: true }, 'Not affiliated with Microsoft', 'or the systems shown.'] },
  ];

  if (!FILMS[FILM]) throw new Error('unknown film ' + FILM);
  KG.run({ scenes: FILMS[FILM] });
})();
