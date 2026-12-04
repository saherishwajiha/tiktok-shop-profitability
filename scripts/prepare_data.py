"""Clean, anonymize and reconcile TikTok Shop exports. Raw files stay in data/raw (never commit them)."""
from pathlib import Path
import re
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data/raw", ROOT / "data/processed"
OUT.mkdir(parents=True, exist_ok=True)

o = pd.read_csv(next(RAW.glob("*All_order*.csv")), dtype=str).apply(lambda s: s.str.strip())
book = pd.read_excel(next(RAW.glob("*income*.xlsx")), sheet_name=None, dtype=str)
d, statements, payments = book["Order details"], book["Statements"], book["Payments"]
d.columns = [str(c).strip() for c in d.columns]

def product_line(name):
    t = name.lower()
    if re.search(r"led|smart glasses|meta", t) and re.search(r"block|cover|sticker", t):
        return "Smart-glasses LED covers"
    if re.search(r"windshield|windscreen", t):
        return "Windshield repair"
    if re.search(r"scratch|touch.?up", t) and re.search(r"car|automotive", t):
        return "Car scratch and touch-up"
    return "Other"

def num(s):
    return pd.to_numeric(s, errors="coerce").fillna(0)

# Surrogate keys replace real order IDs and creator handles
ids = {v: f"ORD{i:05d}" for i, v in enumerate(pd.unique(o["Order ID"]), 1)}
handles = o["Creator Handle"].dropna().replace("", pd.NA).dropna().value_counts().index
creators = {h: f"Creator {i:02d}" for i, h in enumerate(handles, 1)}

lines = pd.DataFrame({
    "order_key": o["Order ID"].map(ids),
    "order_date": pd.to_datetime(o["Created Time"], format="%m/%d/%Y %I:%M:%S %p").dt.date,
    "order_status": o["Order Status"],
    "cancel_return_type": o["Cancelation/Return Type"].fillna(""),
    "product_line": o["Product Name"].map(product_line),
    "channel": o["Order Channel"],
    "sales_source": o["Creator Handle"].map(creators).notna().map({True: "Creator affiliate", False: "No creator"}),
    "creator": o["Creator Handle"].map(creators).fillna("None"),
    "quantity": num(o["Quantity"]).astype(int),
    "list_sales": num(o["SKU Subtotal Before Discount"]),
    "sales_after_seller_discount": (num(o["SKU Subtotal Before Discount"]) - num(o["SKU Seller Discount"])).round(2),
})
lines.to_csv(OUT / "order_lines.csv", index=False)

# Settlement records, tagged with product line and channel from the matching order line
key = o["Order ID"] + "|" + o["SKU ID"]
lookup = lines.set_index(key)[["order_key", "product_line", "channel", "sales_source", "creator"]]
dkey = d["Order/adjustment ID"].str.strip() + "|" + d["SKU ID"].str.strip()
s = lookup.reindex(dkey).reset_index(drop=True)
s = s.fillna({c: "Not order-linked" for c in s.columns})
s["statement_date"] = pd.to_datetime(d["Statement date"]).dt.date
s["record_type"] = d["Type"]
cols = {"net_sales": "Net sales", "shipping": "Shipping", "fees": "Fees", "adjustments": "Adjustment amount",
        "settlement": "Total settlement amount", "referral_fee": "Referral fee",
        "affiliate_commission": "Affiliate Commission", "affiliate_ads_commission": "Affiliate Shop Ads commission",
        "smart_promotion_fee": "Smart Promotion fee", "refund_admin_fee": "Refund administration fee"}
for new, old in cols.items():
    s[new] = num(d[old])
s.to_csv(OUT / "settlements.csv", index=False)

# Reconciliation (all comparisons in whole cents)
cents = lambda x: int(round(float(x) * 100))
total = s["settlement"].sum()
by_statement = num(d["Total settlement amount"]).groupby(d["Statement ID"]).sum()
reported = num(statements["Total settlement amount"]).set_axis(statements["Statement ID"])
paid = num(statements.loc[statements["Status"] == "Paid", "Payable amount"]).sum()
bank = num(payments.loc[payments["Status"] == "Paid", "Payment amount"]).sum()
checks = [
    ("Line records vs statement totals", total, reported.sum()),
    ("Paid statements vs bank payments", paid, bank),
    ("Net sales + shipping + fees + adjustments", s[["net_sales", "shipping", "fees", "adjustments"]].sum().sum(), total),
]
mismatched = sum(cents(by_statement.get(i, 0)) != cents(v) for i, v in reported.items())
checks.append(("Statements with a mismatch (count)", mismatched, 0))
rec = pd.DataFrame(checks, columns=["check", "calculated", "expected"]).round(2)
rec["passed"] = [cents(a) == cents(b) for _, a, b in checks]
rec.to_csv(OUT / "reconciliation.csv", index=False)
assert rec["passed"].all(), rec

ns = s["net_sales"].sum()
bridge = pd.DataFrame({"step_order": [1, 2, 3, 4], "step": ["Net sales", "Shipping", "Platform fees", "Adjustments"],
                       "amount": [ns, s["shipping"].sum(), s["fees"].sum(), s["adjustments"].sum()]}).round(2)
bridge.to_csv(OUT / "payout_bridge.csv", index=False)

print(rec.to_string(index=False))
print(f"\nOrders {o['Order ID'].nunique()} | order lines {len(o)} | settlement records {len(d)}")
print(f"Net sales {ns:,.2f} | payout {total:,.2f} ({total/ns:.1%})")
print(f"Shipping {-s['shipping'].sum()/ns:.1%} | fees {-s['fees'].sum()/ns:.1%}")
base = lines["sales_after_seller_discount"]
print(f"Car line share {base[lines.product_line=='Car scratch and touch-up'].sum()/base.sum():.1%}")
print(f"Creator share {base[lines.sales_source=='Creator affiliate'].sum()/base.sum():.1%}")
for dim in ["product_line", "sales_source", "channel"]:
    g = s[s.record_type == "Order"].groupby(dim)[["net_sales", "shipping", "fees", "settlement"]].sum()
    g["kept_per_dollar"] = g.settlement / g.net_sales
    g.round(3).to_csv(OUT / f"summary_by_{dim}.csv")
    print("\n", g.round(3).to_string())

# Shipping burden by order size (settled orders with positive net sales)
orders = s[s.record_type == "Order"].groupby("order_key")[["net_sales", "shipping", "settlement"]].sum()
orders = orders[orders.net_sales > 0]
size = pd.cut(orders.net_sales, [0, 10, 15, 25, float("inf")], labels=["Up to $10", "$10-15", "$15-25", "Over $25"])
by_size = orders.groupby(size, observed=False).sum()
by_size["orders"] = orders.groupby(size, observed=False).size()
by_size["shipping_pct"] = -by_size.shipping / by_size.net_sales
by_size.round(3).to_csv(OUT / "summary_by_order_size.csv", index_label="order_size")
print("\n", by_size.round(3).to_string())
