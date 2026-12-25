import pytest
from inflation import read_ccpi, to_real
from sample_files import write_files

@pytest.fixture()
def ccpi(tmp_path):
    write_files(tmp_path)
    return read_ccpi(tmp_path / "macro_monthly.csv")

def test_old_months_come_from_yearly_inflation(ccpi):
    assert ccpi["2023-01"] == 180.0
    assert ccpi["2022-01"] == pytest.approx(120.0)   # 180 / 1.5
    assert ccpi["2021-12"] == pytest.approx(120.0)   # 168 / 1.4, not the old base value

def test_month_without_ccpi_is_missing(ccpi):
    assert "2023-02" not in ccpi
    assert to_real(110.0, "2023-02", ccpi, "2022-01") is None

def test_real_index(ccpi):
    assert to_real(100.0, "2022-01", ccpi, "2022-01") == pytest.approx(100.0)
    # prices up 50% and inflation 50% means no real change
    assert to_real(150.0, "2023-01", ccpi, "2022-01") == pytest.approx(100.0)
