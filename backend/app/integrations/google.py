"""Google Ads metric adapters."""

from app.integrations.base import FixtureMockAdapter, RealAdapter


class MockAdapter(FixtureMockAdapter):
    """Google Ads fixture-backed adapter."""

    def __init__(self) -> None:
        super().__init__("google")


class GoogleRealAdapter(RealAdapter):
    """TODO-only signature for the future Google Ads API client."""

    def __init__(self) -> None:
        super().__init__("google")
