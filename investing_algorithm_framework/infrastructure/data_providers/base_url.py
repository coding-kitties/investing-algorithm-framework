"""Compatibility imports for the renamed HTTP provider."""

import urllib.request  # noqa: F401

from .http import (  # noqa: F401
    HTTPDataProvider, INTERVAL_SECONDS, url_cache_key,
)

BaseURLDataProvider = HTTPDataProvider
