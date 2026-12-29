"""Guard for scheduler endpoints that run without a user token (GitHub Actions cron, etc.)."""

import hmac
from typing import Annotated

from fastapi import Depends, Header

from app.core.config import get_settings
from app.core.errors import AuthenticationError, ServiceUnavailableError


def require_cron_secret(x_cron_secret: Annotated[str | None, Header()] = None) -> None:
    if not x_cron_secret:
        raise AuthenticationError("Missing X-Cron-Secret.")
    secret = get_settings().cron_secret.get_secret_value()
    if not secret:
        raise ServiceUnavailableError("CRON_SECRET is not set on the server.", code="cron_disabled")
    if not hmac.compare_digest(x_cron_secret, secret):
        raise AuthenticationError("Wrong or missing X-Cron-Secret.")


CronOnly = [Depends(require_cron_secret)]
