# small copies of the pipeline files, used by the tests
PRICE_INDEX = """year_month,index_all,n_ads,reliable,index_seg_economy,index_seg_hybrid_ev,index_seg_luxury,index_seg_suv
2021-12,95.0,400,True,96.0,94.0,93.0,92.0
2022-01,100.0,500,True,100.0,100.0,100.0,100.0
2022-02,110.0,40,False,112.0,108.0,,105.0
"""

def write_files(folder):
    (folder / "price_index_monthly.csv").write_text(PRICE_INDEX, encoding="utf-8")
    return str(folder)
