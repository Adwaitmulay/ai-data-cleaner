import io, re, math
from datetime import datetime
import pandas as pd

MISSING = {"", "na", "n/a", "null", "none", "nan", "-", "--", "?"}
GENDER = {"m": "Male", "male": "Male", "man": "Male", "f": "Female", "female": "Female", "woman": "Female"}
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d",
                "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"]
ORDER = ["trim", "lower_email", "normalize_phone", "to_iso", "clean_number", "standardize",
         "impute_median", "flag_manual", "flag_outlier", "remove_duplicates"]
# Quality score weights: invalid/missing/duplicate = 1.0, format = 0.5, outlier flag = 0.25
W = {"invalid": 1.0, "missing": 1.0, "duplicate": 1.0, "format": 0.5, "outlier": 0.25}


def load_file(data: bytes, filename: str) -> pd.DataFrame:
    if filename.lower().endswith((".xlsx", ".xlsm")):
        df = pd.read_excel(io.BytesIO(data), dtype=str, keep_default_na=False)
    else:
        df = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)
    return df.reset_index(drop=True)


def is_missing(v):
    return v is None or str(v).strip().lower() in MISSING


def parse_num(v):
    try:
        x = float(re.sub(r"[,$₹€\s]", "", str(v)))
        return x if math.isfinite(x) else None
    except ValueError:
        return None


def parse_date(v):
    s = str(v).strip()
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f), f
        except ValueError:
            pass
    return None


def norm_phone(v):
    d = re.sub(r"\D", "", str(v))
    if len(d) == 12 and d.startswith("91"): d = d[2:]
    if len(d) == 11 and d.startswith("0"): d = d[1:]
    return d if len(d) == 10 else None


def col_type(name, vals):
    n = name.lower()
    nm = [v for v in vals if not is_missing(v)]
    if re.search(r"(^|_)id$|^id", n): return "id"
    if "email" in n: return "email"
    if re.search(r"phone|mobile|contact", n): return "phone"
    if re.search(r"date|dob|joined", n): return "date"
    if nm and sum(parse_num(v) is not None for v in nm) / len(nm) >= 0.8: return "numeric"
    if nm and sum(parse_date(v) is not None for v in nm) / len(nm) >= 0.8: return "date"
    if nm and len({v.strip().lower() for v in nm}) <= max(10, 0.1 * len(nm)): return "category"
    return "text"


def canonical_map(col, nm):
    """Map lower/stripped variant -> canonical value for a category column."""
    groups = {}
    for v in nm:
        groups.setdefault(re.sub(r"\s+", " ", v.strip()).lower(), []).append(re.sub(r"\s+", " ", v.strip()))
    m = {}
    for k, vs in groups.items():
        if re.search(r"gender|sex", col.lower()) and k in GENDER:
            m[k] = GENDER[k]
        else:
            m[k] = max(set(vs), key=vs.count)
    # merge variants that share one canonical after lowercasing
    return m


def summary(df):
    types = {c: col_type(c, df[c].tolist()) for c in df.columns}
    return {"rows": len(df), "columns": len(df.columns),
            "dtypes": types, "preview": df.head(10).to_dict("records")}


def analyze(df):
    issues, cells = [], {}

    def add(typ, col, rows, action, reason, weight, params=None):
        if not rows: return
        issues.append({"id": f"{typ}:{col}", "type": typ, "column": col, "count": len(rows),
                       "sample_rows": [r + 1 for r in rows[:8]], "action": action, "reason": reason,
                       "weight": weight, "params": params or {}, "_rows": list(rows)})
        cols = list(df.columns) if col == "*" else [col]
        for r in rows:
            for c in cols:
                cells[(r, c)] = max(cells.get((r, c), 0), weight)

    for col in df.columns:
        s = df[col]
        t = col_type(col, s.tolist())
        miss = [i for i, v in s.items() if is_missing(v)]
        ok = [i for i in s.index if i not in set(miss)]
        if miss:
            if t == "numeric":
                add("missing", col, miss, "impute_median",
                    "Numeric column: median is a safe, explainable fill (marked as imputed in the log). Reject to leave blank.", W["missing"])
            else:
                add("missing", col, miss, "flag_manual",
                    "Value cannot be inferred without inventing data, so it is flagged for manual review.", W["missing"])
        sp = [i for i in ok if s[i] != re.sub(r"\s+", " ", s[i]).strip()]
        add("extra_spaces", col, sp, "trim", "Leading/trailing or repeated spaces; trimming does not change meaning.", W["format"])
        if t == "email":
            bad = [i for i in ok if not EMAIL_RE.match(s[i].strip())]
            add("invalid_email", col, bad, "flag_manual", "Not a valid email pattern; correct value is unknown so it is flagged.", W["invalid"])
            case = [i for i in ok if i not in set(bad) and s[i].strip() != s[i].strip().lower()]
            add("email_case", col, case, "lower_email", "Emails are case-insensitive; lowercase is the standard form.", W["format"])
        elif t == "phone":
            bad = [i for i in ok if norm_phone(s[i]) is None]
            add("invalid_phone", col, bad, "flag_manual", "Not a valid 10-digit number (after removing +91/0 prefix); flagged.", W["invalid"])
            fmt = [i for i in ok if i not in set(bad) and s[i].strip() != norm_phone(s[i])]
            add("phone_format", col, fmt, "normalize_phone", "Valid number in mixed format; standardize to 10 digits.", W["format"])
        elif t == "date":
            parsed = {i: parse_date(s[i]) for i in ok}
            bad = [i for i in ok if parsed[i] is None]
            add("invalid_date", col, bad, "flag_manual", "Cannot be read as a date; flagged.", W["invalid"])
            fmt = [i for i in ok if parsed[i] and parsed[i][1] != "%Y-%m-%d"]
            add("date_format", col, fmt, "to_iso", "Mixed date formats; convert to YYYY-MM-DD (day-first assumed for dd/mm/yyyy).", W["format"])
        elif t == "numeric":
            nums = {i: parse_num(s[i]) for i in ok}
            bad = [i for i in ok if nums[i] is None]
            if re.search(r"age", col.lower()):
                bad += [i for i in ok if nums[i] is not None and not 0 < nums[i] <= 120]
            add("invalid_number", col, sorted(set(bad)), "flag_manual", "Not a valid number / out of realistic range; flagged.", W["invalid"])
            fmt = [i for i in ok if nums[i] is not None and i not in set(bad) and s[i].strip() != _fmt_num(nums[i])]
            add("number_format", col, fmt, "clean_number", "Contains symbols/commas; standardize to plain number.", W["format"])
            vals = sorted(v for i, v in nums.items() if v is not None and i not in set(bad))
            if len(vals) >= 8:
                q1, q3 = vals[len(vals) // 4], vals[(3 * len(vals)) // 4]
                lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
                out = [i for i in ok if nums[i] is not None and i not in set(bad) and (nums[i] < lo or nums[i] > hi)]
                add("outlier", col, out, "flag_outlier", f"Outside IQR range [{lo:.1f}, {hi:.1f}]. Flagged only, never deleted.", W["outlier"])
        elif t == "category":
            m = canonical_map(col, [s[i] for i in ok])
            diff = [i for i in ok if s[i] != m[re.sub(r"\s+", " ", s[i].strip()).lower()]]
            add("inconsistent_category", col, diff, "standardize",
                "Same value written in different ways (case/abbreviation); unify to one standard form.", W["format"], {"mapping": m})
    norm = df.apply(lambda c: c.astype(str).str.strip().str.lower())
    dup = list(df.index[norm.duplicated(keep="first")])
    add("duplicate_rows", "*", dup, "remove_duplicates", "Exact duplicate of an earlier row; first occurrence is kept.", W["duplicate"])
    total = df.shape[0] * df.shape[1]
    score = round(max(0.0, 100 - sum(cells.values()) / total * 100), 2) if total else 100.0
    return {"issues": issues, "score": score, "issue_cells": len(cells), "total_cells": total}


def _fmt_num(x):
    return str(int(x)) if float(x).is_integer() else str(round(x, 4))


def public(analysis):
    return {**analysis, "issues": [{k: v for k, v in i.items() if k != "_rows"} for i in analysis["issues"]]}


def apply_cleaning(df, analysis, approved):
    clean, log, manual, flags, removed = df.copy(), [], [], [], []
    todo = sorted([i for i in analysis["issues"] if i["id"] in set(approved)], key=lambda i: ORDER.index(i["action"]))
    for iss in todo:
        act, c = iss["action"], iss["column"]
        rows = [r for r in iss["_rows"] if r in clean.index]
        if act == "remove_duplicates":
            for r in rows: removed.append({"row": r + 1, **df.loc[r].to_dict()})
            clean = clean.drop(index=rows)
            continue
        med = None
        if act == "impute_median":
            bad = {r for j in analysis["issues"] if j["id"] == f"invalid_number:{c}" for r in j["_rows"]}  # keep invalid values out of the median
            v = sorted(x for x in (parse_num(y) for k, y in clean[c].items() if k not in bad and not is_missing(y)) if x is not None)
            med = _fmt_num(v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2) if v else None
        if med is not None and re.search(r"(^|_)age($|_)", c.lower()):
            med = str(int(float(med) + 0.5))  # whole years
        for r in rows:
            old = clean.at[r, c]
            new = old
            if act == "trim": new = re.sub(r"\s+", " ", old).strip()
            elif act == "lower_email": new = old.strip().lower()
            elif act == "normalize_phone": new = norm_phone(old) or old
            elif act == "to_iso":
                p = parse_date(old); new = p[0].strftime("%Y-%m-%d") if p else old
            elif act == "clean_number":
                n = parse_num(old); new = _fmt_num(n) if n is not None else old
            elif act == "standardize": new = iss["params"]["mapping"].get(re.sub(r"\s+", " ", old.strip()).lower(), old)
            elif act == "impute_median" and med is not None: new = med
            elif act == "flag_manual":
                manual.append({"row": r + 1, "column": c, "value": old, "issue": iss["type"], "reason": iss["reason"]})
            elif act == "flag_outlier":
                flags.append({"row": r + 1, "column": c, "value": old, "reason": iss["reason"]})
            if new != old:
                clean.at[r, c] = new
                log.append({"issue_id": iss["id"], "row": r + 1, "column": c, "old": old, "new": new, "action": act})
    return clean, {"log": log, "manual_review": manual, "outlier_flags": flags, "removed_duplicates": removed}


def build_report(df, analysis, clean, result):
    after = analyze(clean)
    by_type = {}
    for i in analysis["issues"]: by_type[i["type"]] = by_type.get(i["type"], 0) + i["count"]
    return {
        "records_analyzed": len(df), "records_after": len(clean),
        "total_issues_detected": sum(by_type.values()), "issues_by_type": by_type,
        "missing_values": by_type.get("missing", 0), "duplicate_records": by_type.get("duplicate_rows", 0),
        "invalid_values": sum(v for k, v in by_type.items() if k.startswith("invalid")),
        "records_corrected": len({l["row"] for l in result["log"]}),
        "records_manual_review": len({m["row"] for m in result["manual_review"]}),
        "outliers_flagged": len(result["outlier_flags"]), "changes_logged": len(result["log"]),
        "quality_score_before": analysis["score"], "quality_score_after": after["score"],
        "unresolved_issues": [{"id": i["id"], "count": i["count"]} for i in after["issues"]],
        "score_formula": "score = 100 - (weighted issue cells / total cells x 100); weights: invalid/missing/duplicate=1.0, format=0.5, outlier flag=0.25; each cell counted once at its highest weight",
    }
