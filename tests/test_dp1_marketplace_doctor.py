"""DP1 (7 December 2026): --doctor's Marketplace rows (deploy/azure_containerapp.py), so the go-live runbook
(docs/MARKETPLACE-GO-LIVE.md) can check Phase A and Phase B from one table. Against the faked `az` of
tests/test_deploy_doctor.py; nothing here reaches Azure. Every id and name is invented."""
from tests.test_deploy_doctor import CONFIG, NOW, READ_ONLY, FakeCloud, cloud, credential, served  # noqa: F401  (fixtures)

from deploy import azure_containerapp as d

FULFIL = "00000000-0000-4000-8000-0000000000f1"
SIGNIN = "00000000-0000-4000-8000-0000000000f2"
TABLE = "https://stalphaabc123.table.core.windows.net/alphamarketplace"
VAULT = "https://kv-alpha.vault.azure.net/secrets/"

PHASE_A = {"KRUSGRAPH_MARKETPLACE": "1", "KRUSGRAPH_ENTITLEMENTS": "0", "KRUSGRAPH_TRIAL": "0",
           "KRUSGRAPH_MARKETPLACE_TENANT_ID": "00000000-0000-4000-8000-0000000000aa",
           "KRUSGRAPH_MARKETPLACE_CLIENT_ID": FULFIL, "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID": SIGNIN,
           "KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI": VAULT + "marketplace-client-secret",
           "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI": VAULT + "marketplace-signin-secret",
           "KRUSGRAPH_ENTITLEMENTS_SOURCE": "table", "KRUSGRAPH_ENTITLEMENTS_TABLE": TABLE}


class MarketplaceCloud(FakeCloud):
    def __init__(self, extra, refs=(), by_app=None, **kw):
        super().__init__(**kw)
        self.extra, self.refs, self.by_app = extra, refs, by_app or {}

    def app(self):
        app = super().app()
        env = app["properties"]["template"]["containers"][0]["env"]
        env += [{"name": k, "value": v} for k, v in self.extra.items()]
        env += [{"name": k, "secretRef": s} for k, s in self.refs]
        return app

    def answer(self, args):
        if args[:4] == ("ad", "app", "credential", "list"):
            app_id = args[args.index("--id") + 1]
            if app_id in self.by_app:
                return self.by_app[app_id]
        return super().answer(args)


def rows_of(fake):
    return {check: (status, detail) for check, status, detail in d.doctor(d.Azure(CONFIG), CONFIG, now=NOW)}


def test_no_marketplace_rows_while_the_switch_is_off(cloud, served):
    fake = cloud(MarketplaceCloud({"KRUSGRAPH_MARKETPLACE": "0", "KRUSGRAPH_MARKETPLACE_CLIENT_ID": FULFIL}))
    rows = rows_of(fake)
    assert not any(check.startswith(("Marketplace", "Fulfilment", "Inloggningsapp")) for check in rows)
    assert all(call[:5] != ("ad", "app", "credential", "list", "--id") or call[5] == CONFIG["client_id"] for call in fake.calls)


def test_phase_a_is_ok_with_the_licence_check_off_and_reads_both_apps_secrets(cloud, served):
    fake = cloud(MarketplaceCloud(PHASE_A, by_app={FULFIL: [credential(300, "f")], SIGNIN: [credential(20, "s")]}))
    rows = rows_of(fake)
    for call in fake.calls:
        assert any(call[:len(prefix)] == prefix for prefix in READ_ONLY), call
    status, detail = rows["Marketplace"]
    assert status == "OK"
    assert "licenskontroll av" in detail and "provperiod av" in detail and "erbjudande-URL saknas" in detail
    assert f"fulfilment-app {FULFIL} (hemlighet i Key Vault)" in detail and f"inloggningsapp {SIGNIN} (hemlighet i Key Vault)" in detail
    assert "stalphaabc123.table.core.windows.net/alphamarketplace" in detail
    assert rows["Fulfilment-apphemlighet"][0] == "OK" and rows["Inloggningsapphemlighet"][0] == "VARNING"
    assert "20 dagar" in rows["Inloggningsapphemlighet"][1]
    text = d.format_rows(list((c, s, x) for c, (s, x) in rows.items()))
    assert '"f"' not in text and "k-300" not in text and "marketplace-client-secret" not in text   # dates and ids only


def test_container_app_secret_references_count_as_held(cloud, served):
    env = {k: v for k, v in PHASE_A.items() if "KEYVAULT" not in k}
    refs = [(d.MARKETPLACE_SECRET_ENV, d.MARKETPLACE_SECRET), (d.SIGNIN_SECRET_ENV, d.SIGNIN_SECRET)]
    rows = rows_of(cloud(MarketplaceCloud(env, refs=refs)))
    assert rows["Marketplace"][0] == "OK" and "(hemlighet i container-app)" in rows["Marketplace"][1]


def test_missing_secret_or_table_is_fel(cloud, served):
    env = {k: v for k, v in PHASE_A.items() if k not in ("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI", "KRUSGRAPH_ENTITLEMENTS_TABLE")}
    status, detail = rows_of(cloud(MarketplaceCloud(env)))["Marketplace"]
    assert status == "FEL" and "fulfilment-appens hemlighet" in detail and "KRUSGRAPH_ENTITLEMENTS_TABLE" in detail
    env = {k: v for k, v in PHASE_A.items() if k != "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI"}
    status, detail = rows_of(cloud(MarketplaceCloud(env)))["Marketplace"]
    assert status == "FEL" and "inloggningsappens hemlighet" in detail


def test_phase_b_without_an_offer_url_and_without_a_sign_in_app_warns(cloud, served):
    rows = rows_of(cloud(MarketplaceCloud({**PHASE_A, "KRUSGRAPH_ENTITLEMENTS": "1"})))
    assert rows["Marketplace"][0] == "VARNING" and "KRUSGRAPH_MARKETPLACE_OFFER_URL saknas" in rows["Marketplace"][1]
    rows = rows_of(cloud(MarketplaceCloud({**PHASE_A, "KRUSGRAPH_ENTITLEMENTS": "1",
                                            "KRUSGRAPH_MARKETPLACE_OFFER_URL": "https://marketplace.example/alpha"})))
    assert rows["Marketplace"][0] == "OK" and "licenskontroll på" in rows["Marketplace"][1] and "erbjudande-URL satt" in rows["Marketplace"][1]
    env = {k: v for k, v in PHASE_A.items() if "SIGNIN" not in k}
    rows = rows_of(cloud(MarketplaceCloud(env)))
    assert rows["Marketplace"][0] == "VARNING" and "personliga Microsoft-konton" in rows["Marketplace"][1]
    assert "Inloggningsapphemlighet" not in rows


def test_an_expired_fulfilment_secret_is_fel(cloud, served):
    rows = rows_of(cloud(MarketplaceCloud(PHASE_A, by_app={FULFIL: [credential(-2)], SIGNIN: []})))
    assert rows["Fulfilment-apphemlighet"][0] == "FEL"
    assert rows["Inloggningsapphemlighet"] == ("FEL", "inloggningsappen har ingen klienthemlighet; köpare kan inte logga in på landningssidan")
