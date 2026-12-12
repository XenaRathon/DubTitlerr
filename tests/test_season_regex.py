import re

import pytest

from common import season_episode_re
from review_requests import derive_generate_only_re

# derive_generate_only_re output as origin/main (98ad3d5) produced it, pinned as literals.
_GOLDEN_SEASON = {
    (1, None): r"(?:^|[\W_])[Ss]0*1(?=[Ee]|[\W_]|$)",
    (1, "E01"): r"(?:^|[\W_])[Ss]0*1(?:[\W_Ee]|(?=[Ee])).*(?:E01)(?!\d)",
    (1, r"E05|E06(?!\d)"): r"(?:^|[\W_])[Ss]0*1(?:[\W_Ee]|(?=[Ee])).*(?:E05|E06)(?!\d)",
    (1, "  E07  "): r"(?:^|[\W_])[Ss]0*1(?:[\W_Ee]|(?=[Ee])).*(?:E07)(?!\d)",
    (31, None): r"(?:^|[\W_])[Ss]0*31(?=[Ee]|[\W_]|$)",
    (31, "E01"): r"(?:^|[\W_])[Ss]0*31(?:[\W_Ee]|(?=[Ee])).*(?:E01)(?!\d)",
    (31, r"E05|E06(?!\d)"): r"(?:^|[\W_])[Ss]0*31(?:[\W_Ee]|(?=[Ee])).*(?:E05|E06)(?!\d)",
    (31, "  E07  "): r"(?:^|[\W_])[Ss]0*31(?:[\W_Ee]|(?=[Ee])).*(?:E07)(?!\d)",
}
_GOLDEN_EPISODE_ONLY = {
    "E01|E02": r"(?:E01|E02)(?!\d)",
    r"E05|E06(?!\d)": r"(?:E05|E06)(?!\d)",
}


def _names(season):
    return [f"Show - S{season:02d}E01.mkv", f"Show - S{season}E01.mkv"]


@pytest.mark.parametrize(("season", "ep"), list(_GOLDEN_SEASON))
def test_single_season_is_byte_identical_to_origin_main(season, ep):
    want = _GOLDEN_SEASON[(season, ep)]
    assert season_episode_re(season, season, ep) == want
    assert season_episode_re(season, None, ep) == want
    assert derive_generate_only_re("X", season, ep) == want


def test_no_season_matches_episode_only_branch_of_origin_main():
    for ep, want in _GOLDEN_EPISODE_ONLY.items():
        assert season_episode_re(None, None, ep) == want
        assert derive_generate_only_re("X", None, ep) == want
    assert season_episode_re() == ""


def test_range_matches_exactly_the_seasons_in_range():
    rx = re.compile(season_episode_re(1, 3))
    for s in (1, 2, 3):
        for name in _names(s):
            assert rx.search(name), name
    for s in (4, 10, 11, 13, 20, 30, 31, 33):
        for name in _names(s):
            assert not rx.search(name), name


def test_range_spanning_double_digits_is_bounded():
    rx = re.compile(season_episode_re(9, 11))
    for s in (9, 10, 11):
        assert all(rx.search(n) for n in _names(s))
    for s in (1, 8, 12, 19, 90, 91):
        assert not any(rx.search(n) for n in _names(s)), s


def test_range_accepts_padding_and_separators():
    rx = re.compile(season_episode_re(2, 4))
    for name in ("Show.S002E01.mkv", "Show S03 E01.mkv", "Show_S04_extras.mkv", "S02E01", "Show - S3E7.mkv"):
        assert rx.search(name), name
    assert not rx.search("Show - S05E01.mkv")


def test_range_with_episode_re():
    rx = re.compile(season_episode_re(1, 3, "E05"))
    assert rx.search("Show - S01E05.mkv")
    assert rx.search("Show - S03E05.mkv")
    assert not rx.search("Show - S04E05.mkv")
    assert not rx.search("Show - S10E05.mkv")
    assert not rx.search("Show - S13E05.mkv")
    assert not rx.search("Show - S02E50.mkv")


def test_range_with_episode_re_trailing_guard_not_doubled():
    pattern = season_episode_re(1, 2, r"E05|E06(?!\d)")
    assert not pattern.count(r"(?!\d)(?!\d)")
    assert re.search(pattern, "Show - S02E06.mkv")
    assert not re.search(pattern, "Show - S02E60.mkv")


def test_range_is_a_single_non_capturing_group():
    pattern = season_episode_re(1, 3)
    assert pattern.startswith("(?:") and pattern.endswith(")")
    assert re.compile(pattern).groups == 0


def test_full_span_cap_compiles():
    pattern = season_episode_re(1, 50)
    rx = re.compile(pattern)
    assert rx.search("Show - S50E01.mkv") and rx.search("Show - S07E01.mkv")
    assert not rx.search("Show - S51E01.mkv")
    assert len(pattern) < 400
