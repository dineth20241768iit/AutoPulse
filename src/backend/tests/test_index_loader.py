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

def test_segment_counts_and_low_sample(rows):
    assert rows[("economy", "2022-01")][4:6] == (150, 0)
    assert rows[("suv", "2022-01")][4:6] == (20, 1)

def test_works_without_listings_file(tmp_path):
    folder = write_files(tmp_path)
    (tmp_path / "listings_clean.csv").unlink()
    loaded = {(r[0], r[1]): r for r in load_index(folder)}
    assert loaded[("suv", "2022-01")][4:6] == (None, 0)

def test_real_index_is_filled_when_ccpi_exists(rows):
    assert rows[("all", "2021-12")][3] == 95.0   # CCPI is the same as the base month
    assert rows[("all", "2022-02")][3] is None
