"""Public names and fallback-history keys for GitLab accounts."""

import hashlib
import hmac
from urllib.parse import urlparse

from mosaic.models import GitLabTarget


def public_label(target: GitLabTarget, index: int) -> str:
    """gitlab.com accounts are named; a self-hosted instance stays anonymous."""
    if urlparse(target.base_url).hostname == "gitlab.com":
        return f"gitlab.com/{target.username}"
    return f"self-hosted GitLab {index}"


def history_key(target: GitLabTarget, salt: str) -> str | None:
    """Stable key for an account's fallback history, or None when it must not keep one.

    A self-hosted key is an HMAC under a dedicated secret salt, so it survives reordering and token
    changes, and nobody can confirm a guessed host. Without a salt, a self-hosted account keeps none.
    """
    url = urlparse(target.base_url)
    if url.hostname == "gitlab.com":
        return f"gitlab.com/{target.username}"
    if not salt:
        return None
    instance = f"{url.hostname}:{url.port or 443}{url.path.rstrip('/')}"
    message = f"{instance}|{target.username.lower()}".encode()
    return hmac.new(salt.encode(), message, hashlib.sha256).hexdigest()[:16]
