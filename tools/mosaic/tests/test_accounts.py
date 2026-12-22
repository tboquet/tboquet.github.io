from mosaic.accounts import history_key
from mosaic.models import GitLabTarget


def _t(url: str) -> GitLabTarget:
    return GitLabTarget(base_url=url, username="tom", token_env="X")


def test_self_hosted_keys_differ_by_path_and_port_and_hide_the_host() -> None:
    a = history_key(_t("https://git.example.com/a"), 2, "tok")
    b = history_key(_t("https://git.example.com/b"), 2, "tok")
    c = history_key(_t("https://git.example.com:8443/a"), 2, "tok")
    assert len({a, b, c}) == 3
    assert "example" not in a


def test_gitlab_com_keys_by_its_public_label() -> None:
    assert history_key(_t("https://gitlab.com"), 1, "tok") == "gitlab.com/tom"
