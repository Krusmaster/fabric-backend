"""DP2 (8 December 2026): --doctor checks that the Marketplace fulfilment app has a service principal in the tenant.
Found live in Phase A of docs/MARKETPLACE-GO-LIVE.md: an app registration without one gets AADSTS7000229 on every token
request, so the landing page and the webhook's confirmation fail. Against the faked `az` of tests/test_deploy_doctor.py;
nothing here reaches Azure. Every id is invented."""
from types import SimpleNamespace

from tests.test_deploy_doctor import CONFIG, NOW, READ_ONLY, cloud, served  # noqa: F401  (fixtures)
from tests.test_dp1_marketplace_doctor import FULFIL, PHASE_A, MarketplaceCloud

from deploy import azure_containerapp as d

CHECK = d.FULFIL_SP_CHECK


class NoServicePrincipal(MarketplaceCloud):
    """Entra has the app registration but no service principal for it; `az ad sp show` fails as the CLI does."""

    def __init__(self, extra, stderr=None, **kw):
        super().__init__(extra, **kw)
        self.stderr = stderr or (f"ERROR: Resource '{FULFIL}' does not exist or one of its queried reference-property "
                                 "objects are not present.")

    def __call__(self, command, **kwargs):
        args = tuple(command[1:command.index("--only-show-errors")])
        if args[:3] == ("ad", "sp", "show"):
            self.calls.append(args)
            return SimpleNamespace(returncode=1, stdout="", stderr=self.stderr)
        return super().__call__(command, **kwargs)


def rows_of():
    return {check: (status, detail) for check, status, detail in d.doctor(d.Azure(CONFIG), CONFIG, now=NOW)}


def test_service_principal_present_is_ok(cloud, served):
    fake = cloud(MarketplaceCloud(PHASE_A))
    rows = rows_of()
    assert rows[CHECK][0] == "OK" and FULFIL in rows[CHECK][1]
    assert ("ad", "sp", "show", "--id", FULFIL) in fake.calls
    for call in fake.calls:
        assert any(call[:len(prefix)] == prefix for prefix in READ_ONLY), call


def test_service_principal_missing_is_fel_with_the_fix(cloud, served):
    cloud(NoServicePrincipal(PHASE_A))
    status, detail = rows_of()[CHECK]
    assert status == "FEL"
    assert "AADSTS7000229" in detail and f"az ad sp create --id {FULFIL}" in detail
    assert "landningssidan" in detail and "webhooken" in detail


def test_another_error_is_fel_with_its_first_line_and_no_fix(cloud, served):
    cloud(NoServicePrincipal(PHASE_A, stderr="ERROR: Insufficient privileges to complete the operation."))
    status, detail = rows_of()[CHECK]
    assert status == "FEL" and "Insufficient privileges" in detail and "az ad sp create" not in detail


def test_no_service_principal_row_while_marketplace_is_off(cloud, served):
    fake = cloud(MarketplaceCloud({"KRUSGRAPH_MARKETPLACE": "0", "KRUSGRAPH_MARKETPLACE_CLIENT_ID": FULFIL}))
    assert CHECK not in rows_of()
    assert not any(call[:3] == ("ad", "sp", "show") for call in fake.calls)


def test_no_service_principal_row_without_a_fulfilment_app_id(cloud, served):
    env = {k: v for k, v in PHASE_A.items() if k != "KRUSGRAPH_MARKETPLACE_CLIENT_ID"}
    fake = cloud(MarketplaceCloud(env))
    assert CHECK not in rows_of()
    assert not any(call[:3] == ("ad", "sp", "show") for call in fake.calls)
