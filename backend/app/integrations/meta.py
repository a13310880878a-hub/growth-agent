"""Meta Ads metric adapters."""

from app.integrations.base import FixtureMockAdapter, RealAdapter


class MockAdapter(FixtureMockAdapter):
    """Meta Ads fixture-backed adapter."""

    def __init__(self) -> None:
        super().__init__("meta")


class MetaRealAdapter(RealAdapter):
    """TODO-only signature for the future Meta Marketing API client."""

    def __init__(self) -> None:
        super().__init__("meta")
