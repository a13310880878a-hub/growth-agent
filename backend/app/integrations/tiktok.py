"""TikTok metric adapters."""

from app.integrations.base import FixtureMockAdapter, RealAdapter


class MockAdapter(FixtureMockAdapter):
    """TikTok fixture-backed adapter."""

    def __init__(self) -> None:
        super().__init__("tiktok")


class TikTokRealAdapter(RealAdapter):
    """TODO-only signature for the future TikTok Marketing API client."""

    def __init__(self) -> None:
        super().__init__("tiktok")
