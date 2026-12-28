"""SYSPAGE2 (28 December 2026): a few invented rows per system, in the names its source card gives (a loading step's own
column is said beside it), each with the trap its page in docs/systems/ teaches. Alpha AB, Bravo AB and the rest do not
exist; the organisation numbers begin 9999 and are computed."""
from fabric_backend import id_checks

S, D, T, B = "string", "decimal(18,2)", "datetime", "bit"


def orgnr(n: int) -> str:
    body = f"99990{n:02d}{(n * 53) % 100:02d}"
    return body + str(id_checks.luhn_check_digit(body))


def _t(cols: str, *rows) -> tuple:
    """`name:type` words and the rows: one table for multi_system_demo.sqlite."""
    kinds = {"s": S, "d": D, "t": T, "b": B}
    parts = [c.split(":") for c in cols.split()]
    return [p[0] for p in parts], [kinds[p[1]] for p in parts], list(rows)


# orders.customer_id and line_items.order_id are the loading step's: in the API both lie nested in the order.
SHOPIFY = {
    "customers": _t("id:s orders_count:s verified_email:b tax_exempt:b updated_at:t",
                    ("71", "2", 1, 0, "2026-11-20"), ("72", "1", 1, 0, "2026-11-21"), ("73", "2", 1, 1, "2026-11-22")),
    "orders": _t("id:s name:s customer_id:s currency:s taxes_included:b total_price:d current_total_price:d total_tax:d "
                 "financial_status:s cancelled_at:t test:b updated_at:t",
                 ("501", "#1001", "71", "SEK", 1, 1000, 1000, 200, "paid", None, 0, "2026-11-20"),
                 ("502", "#1002", "71", "SEK", 1, 500, 300, 100, "partially_refunded", None, 0, "2026-11-24"),    # 200 returned
                 ("503", "#1003", "72", "SEK", 1, 250, 0, 50, "refunded", "2026-11-21", 0, "2026-11-21"),        # cancelled
                 ("504", "#1004", "73", "SEK", 0, 800, 800, 0, "paid", None, 0, "2026-11-22"),
                 ("505", "#1005", "73", "SEK", 1, 9999, 9999, 2000, "paid", None, 1, "2026-11-22")),             # a test order
    "line_items": _t("id:s order_id:s variant_id:s sku:s quantity:d",
                     ("9001", "501", "31", "A-1", 2), ("9002", "501", "32", "a-1", 1), ("9003", "502", "31", "A-1", 5),
                     ("9004", "503", "32", "a-1", 1), ("9005", "504", "31", "A-1", 4), ("9006", "504", "32", "a-1", 4),
                     ("9007", "505", "31", "A-1", 1)),
    "variants": _t("id:s product_id:s sku:s barcode:s inventory_item_id:s price:d updated_at:t",
                   ("31", "11", "A-1", None, "81", 200, "2026-11-01"), ("32", "11", "a-1", None, "82", 100, "2026-11-01")),
    "products": _t("id:s title:s status:s updated_at:t", ("11", "Bracket", "active", "2026-11-01")),
    "transactions": _t("id:s order_id:s parent_id:s kind:s status:s amount:d currency:s",
                       ("601", "501", None, "authorization", "success", 1000, "SEK"),
                       ("602", "501", "601", "capture", "success", 1000, "SEK"),
                       ("603", "502", None, "sale", "success", 500, "SEK"),
                       ("604", "502", "603", "refund", "success", 200, "SEK"),
                       ("605", "504", None, "sale", "success", 800, "SEK")),
}

PIPEDRIVE = {
    "organizations": _t("id:s name:s owner_id:s add_time:t update_time:t visible_to:s is_deleted:b website:s",
                        ("1", "Alpha AB", "9", "2026-01-02", "2026-11-02", "3", 0, "alpha.example"),
                        ("2", "Bravo AB", "9", "2026-01-03", "2026-11-03", "3", 0, "bravo.example"),
                        ("3", "Charlie AB", "8", "2026-01-04", "2026-11-04", "3", 0, None)),
    "deals": _t("id:s title:s org_id:s status:s value:d currency:s update_time:t is_archived:b",
                ("101", "Machine", "1", "won", 10000, "SEK", "2026-11-02", 0), ("102", "Service", "1", "open", 4000, "SEK", "2026-11-03", 0),
                ("103", "Spare parts", "2", "won", 5000, "EUR", "2026-11-03", 0), ("104", "Pilot", "3", "lost", 3000, "SEK", "2026-11-04", 0)),
    "deal_products": _t("id:s deal_id:s product_id:s quantity:d item_price:d sum:d tax_method:s currency:s",
                        ("1001", "101", "51", 1, 8000, 8000, "exclusive", "SEK"), ("1002", "101", "52", 4, 500, 2000, "exclusive", "SEK"),
                        ("1003", "102", "52", 8, 500, 4000, "exclusive", "SEK"), ("1004", "103", "51", 1, 5000, 5000, "inclusive", "EUR"),
                        ("1005", "104", "52", 6, 500, 3000, "none", "SEK")),
    "products": _t("id:s name:s code:s is_linkable:b visible_to:s update_time:t",
                   ("51", "Machine", "M-1", 1, "3", "2026-10-01"), ("52", "Service hour", "S-1", 1, "3", "2026-10-01")),
}

# The names of SuperOffice's own database (its dictionary), not of the API.
SUPEROFFICE = {
    "contact": _t("contact_id:s name:s orgNr:s number1:s updated:t deleted:s",
                  ("1", "Alpha AB", orgnr(1), None, "2026-11-01", "0"), ("2", "Bravo AB", orgnr(2), None, "2026-11-01", "0"),
                  ("3", "Charlie AB", f"SE{orgnr(3)}01", None, "2026-11-01", "0"), ("4", "Bravo AB", orgnr(2), None, "2026-11-01", "1")),
    "sale": _t("sale_id:s contact_id:s heading:s amount:d currency_id:s status:s saledate:t updated:t",
               ("11", "1", "Machine", 9000, "1", "2", "2026-11-05", "2026-11-05"), ("12", "2", "Service", 4000, "1", "1", "2026-12-05", "2026-11-06"),
               ("13", "3", "Spare parts", 2000, "1", "2", "2026-11-07", "2026-11-07")),
    "SaleHist": _t("salehist_id:s sale_id:s contact_id:s amount:d status:s updated:t",
                   ("91", "11", "1", 7000, "1", "2026-10-01"), ("92", "11", "1", 8000, "1", "2026-10-15")),
}

# customerdocument.customer and salesorder.customer hold the customer's number after flattening.
VISMA_NET = {
    "customer": _t("number:s internalId:s name:s corporateId:s vatRegistrationId:s gln:s lastModifiedDateTime:t",
                   ("10001", "501", "Alpha AB", orgnr(1), f"SE{orgnr(1)}01", None, "2026-11-01"),
                   ("10002", "502", "Bravo AB", orgnr(2), f"SE{orgnr(2)}01", None, "2026-11-01")),
    "customerdocument": _t("documentType:s referenceNumber:s customer:s status:s amount:d balance:d currencyId:s",
                           ("Invoice", "20001", "10001", "Open", 1250, 250, "SEK"), ("Payment", "20001", "10001", "Closed", 1000, 0, "SEK"),
                           ("Invoice", "20002", "10002", "Closed", 500, 0, "SEK"), ("CreditNote", "20003", "10002", "Closed", 500, 0, "SEK"),
                           ("Invoice", "20004", "10002", "Hold", 800, 800, "SEK")),
}

SPIRIS = {
    "customers": _t("Id:s CustomerNumber:s CorporateIdentityNumber:s VatNumber:s GLN:s EdiGlnNumber:s Name:s WwwAddress:s "
                    "IsPrivatePerson:b ChangedUtc:t",
                    ("c-1", "1", orgnr(1), f"SE{orgnr(1)}01", None, None, "Alpha AB", "alpha.example", 0, "2026-11-01"),
                    ("c-2", "2", orgnr(2), f"SE{orgnr(2)}01", None, None, "Bravo AB", None, 0, "2026-11-01")),
    "customerinvoices": _t("Id:s CustomerId:s InvoiceNumber:s InvoiceDate:t CurrencyCode:s IsCreditInvoice:b "
                           "TotalAmountInvoiceCurrency:d VatAmountInvoiceCurrency:d RemainingAmountInvoiceCurrency:d ModifiedUtc:t",
                           ("i-1", "c-1", "1001", "2026-11-02", "SEK", 0, 1250, 250, 0, "2026-11-20"),
                           ("i-2", "c-1", "1002", "2026-11-03", "SEK", 0, 2500, 500, 2500, "2026-11-03"),
                           ("i-3", "c-2", "1003", "2026-11-04", "EUR", 0, 100, 0, 100, "2026-11-04")),
}

# Ord.CustNo and OrdLn.Amount are assumed: no source read names the order's customer or a line's amount.
VISMA_BUSINESS = {
    "Actor": _t("CustNo:s SupNo:s Nm:s ChDt:s ChTm:s",
                ("10001", "0", "Alpha AB", "20261101", "900"), ("10002", "50002", "Bravo AB", "20261101", "900"),
                ("0", "50001", "Delta Supply AB", "20261101", "900"), ("0", "50003", "Echo Freight AB", "20261101", "900"),
                ("10003", "0", "Charlie AB", "20261101", "900")),
    "Ord": _t("OrdNo:s CustNo:s TrTp:s", ("1", "10001", "1"), ("2", "10002", "1"), ("3", "0", "2")),
    "OrdLn": _t("OrdNo:s LnNo:s Amount:d", ("1", "1", 700), ("1", "2", 300), ("2", "1", 500), ("3", "1", 900)),
}

# transactionline.transaction (the document's id) and its amount are assumed: the sources read name the table and its flags.
NETSUITE = {
    "customer": _t("id:s companyname:s", ("7", "Alpha AB"), ("8", "Bravo AB")),
    "transaction": _t("id:s tranid:s trandate:t type:s entity:s foreigntotal:d",
                      ("1", "SO1", "2026-11-01", "SalesOrd", "7", 1250), ("2", "INV1", "2026-11-05", "CustInvc", "7", 1250),
                      ("3", "INV2", "2026-11-06", "CustInvc", "8", 500)),
    "transactionline": _t("id:s transaction:s mainline:s taxline:s amount:d",
                          ("1", "2", "T", "F", 1250), ("2", "2", "F", "F", 1000), ("3", "2", "F", "T", 250),
                          ("4", "3", "T", "F", 500), ("5", "3", "F", "F", 500)),
}

SYSTEMS = {"shopify": SHOPIFY, "pipedrive": PIPEDRIVE, "superoffice": SUPEROFFICE, "visma_net": VISMA_NET, "spiris": SPIRIS,
           "visma_business": VISMA_BUSINESS, "netsuite": NETSUITE}
