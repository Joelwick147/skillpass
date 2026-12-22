from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

# Disabled only in the test environment. Behind a reverse proxy, configure
# trusted forwarded headers so the real client IP is used.
limiter = Limiter(
    key_func=get_remote_address,
    enabled=get_settings().environment.lower() != "test",
)
