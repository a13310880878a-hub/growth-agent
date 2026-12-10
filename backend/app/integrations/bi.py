"""Business intelligence metric adapters."""

from app.integrations.base import FixtureMockAdapter, RealAdapter


class MockAdapter(FixtureMockAdapter):
    """BI fixture-backed adapter."""

    def __init__(self) -> None:
        super().__init__("bi")


class BIRealAdapter(RealAdapter):
    """TODO-only signature for the future BI connector."""

    def __init__(self) -> None:
        super().__init__("bi")
