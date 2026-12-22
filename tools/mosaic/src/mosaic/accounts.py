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


def history_key(target: GitLabTarget, index: int, token: str) -> str:
    """Key for an account's fallback history in the public snapshot.

    A self-hosted key is an HMAC under the account's token, so nobody can confirm a guessed host.
    """
    label = public_label(target, index)
    if label.startswith("gitlab.com/") or not token:
        return label
    url = urlparse(target.base_url)
    instance = f"{url.hostname}:{url.port or 443}{url.path.rstrip('/')}"
    message = f"{instance}|{target.username.lower()}".encode()
    return hmac.new(token.encode(), message, hashlib.sha256).hexdigest()[:16]
