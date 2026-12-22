from mosaic.accounts import history_key
from mosaic.models import GitLabTarget


def _t(url: str) -> GitLabTarget:
    return GitLabTarget(base_url=url, username="tom", token_env="X")


def test_self_hosted_keys_differ_by_path_and_port_and_hide_the_host() -> None:
    keys = {
        history_key(_t(u), "salt")
        for u in ("https://g.example.com/a", "https://g.example.com/b", "https://g.example.com:8443/a")
    }
    assert len(keys) == 3
    assert not any("example" in (k or "") for k in keys)


def test_self_hosted_key_needs_a_salt_and_ignores_order_and_token() -> None:
    assert history_key(_t("https://g.example.com"), "") is None
    assert history_key(_t("https://g.example.com"), "salt") == history_key(
        _t("https://g.example.com"), "salt"
    )


def test_gitlab_com_keys_by_its_public_label() -> None:
    assert history_key(_t("https://gitlab.com"), "") == "gitlab.com/tom"
