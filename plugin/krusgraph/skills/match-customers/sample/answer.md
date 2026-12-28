# A stored answer: match_records on three invented customer lists

Produced by `match_records(sample=true)`. Invented companies; the numbers say nothing about the user's data.

- Customer keys in CRM, ERP and MDM, normalised by N2: 8 in all 3 once each, 2 in some but not all, 3 in one only, 2 duplicated within a source (cannot match safely); 2 of those 8 differ on a compared field. 1 row has no key. Counted on the rows; nothing merged.
- CRM + ERP: 8 matched, 2 only in CRM, 1 only in ERP, 2 duplicated within a side; 2 of the matched differ on name or country.
- CRM + MDM: 9 matched, 1 only in CRM, 3 only in MDM, 1 duplicated within a side; 1 of the matched differ on name or country.
- ERP + MDM: 10 matched, 0 only in ERP, 3 only in MDM, 1 duplicated within a side; 1 of the matched differ on name or country.
