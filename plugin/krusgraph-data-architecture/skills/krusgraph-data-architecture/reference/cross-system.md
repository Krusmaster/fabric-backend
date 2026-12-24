# Links between systems

## Three ways two systems share a record

A customer, product or order that exists in two systems is linked in one of three ways, from strongest to weakest:

1. **A field that holds the other system's id.** One system keeps the other's record id in a field of its own:
   Younium's account keeps the Salesforce Account id; a Salesforce org can keep the SAP customer number in a custom
   field. The link is as good as the process that fills the field. Count how many rows have a value, and how many of
   those values find a row on the other side.
2. **A shared official identifier.** Both systems keep the same public number: a VAT number, a company registration
   number, a GTIN for a product. Compare the formats first (spaces, country prefixes, leading zeros).
3. **Counted overlap.** Neither side points at the other. A candidate pair of columns is tried and the share of values
   found on the other side is counted. This is a candidate for a person to accept, never a link by itself.

## Rules

- **Names are not identifiers.** Two customers with the same name can be two companies, and one company can be
  spelled three ways. Use a name only to help a person review a candidate.
- **Pick one side as the master** for each kind of record (customers from the ERP, opportunities from the CRM) and
  say which. The other side's copy is checked against it.
- **Most links between systems are the organisation's own.** They run through custom fields and integration tables
  that no public pack can describe. The list below holds only links between standard objects that public
  documentation describes.
- **Count before relying on a link.** Rows with a value, values found, values found more than once.

## Links between standard objects, from the packs

<!-- generated: cross-system begin -->
Today only one pack describes links between two systems' standard objects; the rest of the packs describe one system each.

### Pack `younium_salesforce` (Salesforce and Younium)

**Status: proposed.** The pack is written from public documentation and has not been reviewed by its maintainer. Pack version 0.2.0. No link here has been counted against a real customer system.

- ACCOUNTS.EXTERNAL_CRM_ID -> ACCOUNT.ID · many-to-one · applied · role salesforce_account. Note: Holds for accounts the Salesforce connector created or linked: External CRM Id is filled from the Salesforce Account Id and cannot be mapped otherwise. Accounts created in Younium alone have no value (NULL, not an orphan). Salesforce shows ids with 15 characters and returns 18 through the API; a 15-character value finds nothing against an 18-character ACCOUNT.ID. Sources: `younium_sf_integration`.
- SUBSCRIPTIONS.EXTERNAL_CRM_ID -> OPPORTUNITY.ID · many-to-one · listed, not applied. Condition: The subscription carries an externalCRMId; whether the connector fills it with the Opportunity Id of the opportunity that created the subscription could not be read. Listed, not applied: confirm it against your rows. Sources: `younium_api_subscriptions`, `younium_sf_integration`.

Sources:

- `younium_api_subscriptions`: Younium developer portal: API v2, Subscriptions (versions, account, invoice account, products and charges on a subscription). Younium. https://developer.younium.com/api-s/api-2.0/subscriptions Not opened; cited from public knowledge and unverified. Unverified: not reachable from the writing session (1 November 2026). A web search result of that day quoting the page: GET /Subscriptions/{orderNumber}/versions; each version has a numeric version and isLastVersion; externalERPId and externalCRMId sit on the subscription, on its account and invoiceAccount objects, on each product and on each charge (with chargeNumber).
- `younium_sf_integration`: Younium support: Salesforce Integration (the current connector: Accounts, Opportunities and Opportunity Products to Younium; External CRM Id from the Salesforce Account Id). Younium. https://support.younium.com/hc/en-us/articles/29942644887954 Not opened; cited from public knowledge and unverified. Unverified: support.younium.com could not be reached from the writing session (1 November 2026). A web search result of that day quoting the article: the connector moves Accounts, Opportunities and Opportunity Products from Salesforce to Younium; Younium's External CRM Id is populated from the Salesforce Account Id and cannot be custom mapped; the opportunity's currency maps to its currency code; opportunity status is mapped by hand.
<!-- generated: cross-system end -->
