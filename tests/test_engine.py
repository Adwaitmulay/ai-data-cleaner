import pandas as pd
from app.engine import *
df = pd.read_csv("data/sample_messy.csv", dtype=str, keep_default_na=False)
orig = df.copy()
a = analyze(df)
print("issues:", {i["id"]: i["count"] for i in a["issues"]}); print("score before:", a["score"])
clean, res = apply_cleaning(df, a, [i["id"] for i in a["issues"]])
rep = build_report(df, a, clean, res)
assert df.equals(orig), "original modified"
assert len(clean) == len(df) - 2 and len(res["log"]) > 20
assert res["outlier_flags"] and clean.loc[19, "salary"] == "9500000", "outlier must stay"
assert rep["quality_score_after"] > rep["quality_score_before"]
print({k: rep[k] for k in ["records_corrected","records_manual_review","outliers_flagged","quality_score_before","quality_score_after"]})
print("OK")
