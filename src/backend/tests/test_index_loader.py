import pytest
from index_loader import load_index
from sample_files import write_files

@pytest.fixture()
def rows(tmp_path):
    loaded = load_index(write_files(tmp_path))
    return {(r[0], r[1]): r for r in loaded}

def test_one_row_per_segment_and_month(rows):
    assert len(rows) == 14   # 3 months x 5 segments, minus 1 blank
    assert rows[("suv", "2021-12")][2] == 92.0

def test_blank_index_is_skipped(rows):
    assert ("luxury", "2022-02") not in rows

def test_unreliable_month_is_flagged(rows):
    assert rows[("all", "2022-01")][5] == 0
    assert rows[("all", "2022-02")][5] == 1
