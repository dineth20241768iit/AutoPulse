# small copies of the pipeline files, used by the tests
PRICE_INDEX = """year_month,index_all,n_ads,reliable,index_seg_economy,index_seg_hybrid_ev,index_seg_luxury,index_seg_suv
2021-12,95.0,400,True,96.0,94.0,93.0,92.0
2022-01,100.0,500,True,100.0,100.0,100.0,100.0
2022-02,110.0,40,False,112.0,108.0,,105.0
"""

# 150 economy ads and 20 suv ads in 2022-01, plus one small group ad to ignore
LISTINGS = ("year_month,segment,small_model_group\n"
            + "2022-01,economy,False\n" * 150
            + "2022-01,suv,False\n" * 20
            + "2022-01,suv,True\n")

MACRO = """year_month,ccpi_index,ccpi_yoy_pct,ccpi_base
2021-12,150.0,12.1,2013=100
2022-01,,14.2,2013=100
2022-02,,15.1,2013=100
2022-12,168.0,40.0,2021=100
2023-01,180.0,50.0,2021=100
2023-02,,,
"""

def write_files(folder):
    (folder / "price_index_monthly.csv").write_text(PRICE_INDEX, encoding="utf-8")
    (folder / "listings_clean.csv").write_text(LISTINGS, encoding="utf-8")
    (folder / "macro_monthly.csv").write_text(MACRO, encoding="utf-8")
    return str(folder)
