/**
 * DPO1: the "About this data product" section of the Data product page (aboutProduct.ts has its rules). Shown only when
 * the server offers it (KRUSGRAPH_DPO1) or the item already keeps an About, so with the switch off and nothing saved
 * the page renders exactly as before. Native elements inside the page's .kg-dp styles; its few extra rules are its own.
 */
import React, { useState } from "react";
import { ABOUT_LIMITS, AboutContract, AboutRecord, AboutRequest, REFRESH_CHOICES, checkWords, refreshWords } from "./aboutProduct";

const ABOUT_CSS = `
.kg-dp .kg-dp-about textarea,.kg-dp .kg-dp-about select{font:inherit;min-height:32px;padding:4px 8px;border:1px solid var(--kg-line);
border-radius:4px;background:var(--kg-bg);color:var(--kg-fg);width:100%;max-width:560px}
.kg-dp .kg-dp-about textarea:focus-visible{outline:2px solid var(--kg-focus);outline-offset:2px}
.kg-dp .kg-dp-about table{border-collapse:collapse;margin:4px 0 8px;max-width:100%}
.kg-dp .kg-dp-about th,.kg-dp .kg-dp-about td{border:1px solid var(--kg-line);padding:2px 8px;text-align:left;vertical-align:top}
@media (max-width:600px),(pointer:coarse){.kg-dp .kg-dp-about select,.kg-dp .kg-dp-about textarea{min-height:44px}}
`;

export interface AboutSectionProps {
  about?: AboutRecord;
  /** the owner the Owner section above keeps (product.owner) */
  owner?: string | null;
  contract: AboutContract;
  busy?: boolean;
  onSave?: (fields: AboutRequest) => void;
}

const OTHER = "other";

function refreshChoice(v: string | undefined): string {
  if (!v) return "";
  return (REFRESH_CHOICES as readonly string[]).includes(v.toLowerCase()) ? v.toLowerCase() : OTHER;
}

export function AboutProductSection(props: AboutSectionProps) {
  const a = props.about ?? {};
  const [purpose, setPurpose] = useState(a.purpose ?? "");
  const [choice, setChoice] = useState(refreshChoice(a.refresh));
  const [own, setOwn] = useState(refreshChoice(a.refresh) === OTHER ? a.refresh ?? "" : "");
  const [contact, setContact] = useState(a.contact ?? "");
  const refresh = choice === OTHER ? own.trim() : choice;
  const changed = purpose.trim() !== (a.purpose ?? "") || refresh !== (a.refresh ?? "") || contact.trim() !== (a.contact ?? "");
  const k = props.contract;
  return (
    <section aria-labelledby="kg-dp-about" className="kg-dp-about">
      <style>{ABOUT_CSS}</style>
      <h3 id="kg-dp-about">About this data product</h3>
      <p className="kg-dp-muted">Who answers for it, what it is for and what it promises. Kept in this item (outputs.json); the
        catalog's contract and handover files carry it once something is typed here.</p>
      <div className="kg-dp-field">
        <label htmlFor="kg-dp-about-purpose">Purpose, in one or two sentences</label>
        <textarea id="kg-dp-about-purpose" rows={2} maxLength={ABOUT_LIMITS.purpose} value={purpose}
          onChange={(e) => setPurpose(e.target.value)} placeholder="What a team can use this data product for" />
      </div>
      <div className="kg-dp-field">
        <label htmlFor="kg-dp-about-refresh">How often it is refreshed, as you state it</label>
        <select id="kg-dp-about-refresh" value={choice} onChange={(e) => setChoice(e.target.value)}>
          <option value="">Not stated</option>
          {REFRESH_CHOICES.map((r) => <option key={r} value={r}>{r[0].toUpperCase() + r.slice(1)}</option>)}
          <option value={OTHER}>In my own words</option>
        </select>
        {choice === OTHER && (
          <input id="kg-dp-about-refresh-own" type="text" aria-label="How often it is refreshed, in your own words"
            maxLength={ABOUT_LIMITS.refresh} value={own} onChange={(e) => setOwn(e.target.value)} placeholder="For example: after month end" />
        )}
      </div>
      <div className="kg-dp-field">
        <label htmlFor="kg-dp-about-contact">Where questions about the data go</label>
        <input id="kg-dp-about-contact" type="text" maxLength={ABOUT_LIMITS.contact} value={contact} autoComplete="off"
          onChange={(e) => setContact(e.target.value)} placeholder="A name, an e-mail address or a channel" />
      </div>
      <div className="kg-dp-actions">
        <button type="button" onClick={() => props.onSave?.({ purpose: purpose.trim(), refresh, contact: contact.trim() })}
          disabled={!!props.busy || !changed}>Save About</button>
      </div>
      <p>Owner: {props.owner ? props.owner : "not chosen yet (the Owner section above)"}.
        {a.refresh ? ` Refreshed ${refreshWords(a.refresh)}; Krusgraph schedules nothing from this line.` : ""}</p>
      <details>
        <summary>The contract: keys, last check, tables and columns</summary>
        <p>{k.checkedOn ? `Keys, last counted ${k.checkedOn}:` : "Keys (not counted yet):"}</p>
        {k.keys.length ? (
          <table>
            <thead><tr><th scope="col">Table</th><th scope="col">Key</th><th scope="col">Rule</th><th scope="col">Last check</th></tr></thead>
            <tbody>{k.keys.map((x) => (
              <tr key={x.table}><td>{x.table}</td><td>{x.columns.join(" + ")}</td><td>{x.rule}</td><td>{checkWords(x.check)}</td></tr>
            ))}</tbody>
          </table>
        ) : <p className="kg-dp-muted">No key in the plan yet.</p>}
        <p>Tables and columns it exposes:</p>
        {k.tables.length ? (
          <table>
            <thead><tr><th scope="col">Table</th><th scope="col">Columns</th></tr></thead>
            <tbody>{k.tables.map((t) => <tr key={t.table}><td>{t.table}</td><td>{t.columns.join(", ")}</td></tr>)}</tbody>
          </table>
        ) : <p className="kg-dp-muted">No review yet.</p>}
      </details>
    </section>
  );
}
