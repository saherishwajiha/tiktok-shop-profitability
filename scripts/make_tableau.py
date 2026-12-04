"""Build tableau/tiktok_shop_dashboard.twbx from data/processed (run prepare_data.py first)."""
from pathlib import Path
import uuid
from xml.sax.saxutils import quoteattr as q
import zipfile
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P, OUT = ROOT / "data/processed", ROOT / "tableau"
OUT.mkdir(exist_ok=True)

br = pd.read_csv(P / "payout_bridge.csv").set_index("step").amount
pd.DataFrame({"step_order": [1, 2, 3, 4], "step": ["1. Net sales", "2. Shipping cost", "3. Platform fees", "4. Payout"],
              "amount": [br["Net sales"], -br["Shipping"], -br["Platform fees"], br.sum()]}
             ).round(2).to_csv(P / "payout_chart.csv", index=False)

def sid(n):
    return f"<simple-id uuid='{{{str(uuid.uuid5(uuid.NAMESPACE_URL, n)).upper()}}}' />"

class Source:
    def __init__(self, name, file, caption):
        self.name, self.file, self.caption = name, file, caption
        df = pd.read_csv(P / file, nrows=2000)
        self.cols = {}
        for c in df.columns:
            if c.endswith("_date"): t = "date"
            elif df[c].dtype.kind == "i": t = "integer"
            elif df[c].dtype.kind == "f": t = "real"
            else: t = "string"
            self.cols[c] = t
        self.calcs = {}

    def column(self, c):
        if c in self.calcs:
            cap, formula, fmt = self.calcs[c]
            return (f"<column caption={q(cap)} datatype='real' default-format={q(fmt)} name='[{c}]' role='measure' type='quantitative'>"
                    f"<calculation class='tableau' formula={q(formula)} /></column>")
        t = self.cols[c]
        role = "measure" if t in ("real", "integer") and c != "step_order" else "dimension"
        kind = "quantitative" if role == "measure" else ("ordinal" if t in ("date", "integer") else "nominal")
        return f"<column datatype='{t}' name='[{c}]' role='{role}' type='{kind}' />"

    def xml(self):
        table = self.file.replace(".", "#")
        rel = "".join(f"<column datatype='{t}' name='{c}' ordinal='{i}' />" for i, (c, t) in enumerate(self.cols.items()))
        cols = "".join(self.column(c) for c in [*self.cols, *self.calcs])
        return (f"<datasource caption={q(self.caption)} inline='true' name='{self.name}' version='18.1'>"
                f"<connection class='federated'><named-connections><named-connection caption={q(self.caption)} name='textscan.{self.name}'>"
                f"<connection class='textscan' directory='Data' filename='{self.file}' password='' server='' />"
                f"</named-connection></named-connections>"
                f"<relation connection='textscan.{self.name}' name='{self.file}' table='[{table}]' type='table'>"
                f"<columns character-set='UTF-8' header='yes' locale='en_US' separator=','>{rel}</columns></relation>"
                f"</connection>{cols}</datasource>")

st = Source("settle", "settlements.csv", "Settlements")
ol = Source("orders", "order_lines.csv", "Order lines")
pc = Source("payout", "payout_chart.csv", "Payout breakdown")
money, pct, cents = 'c"$"#,##0', "p0.0%", 'c"$"#,##0.00'
st.calcs = {"ship_pct": ("Shipping %", "-SUM([shipping]) / SUM([net_sales])", pct),
            "fee_pct": ("Fees %", "-SUM([fees]) / SUM([net_sales])", pct),
            "kept": ("Kept per Dollar", "SUM([settlement]) / SUM([net_sales])", cents)}
ol.calcs = {"share": ("Share of Sales", "SUM([sales_after_seller_discount]) / SUM({ FIXED : SUM([sales_after_seller_discount]) })", pct)}

# Field references: (instance name, derivation, source column, type)
def dim(c): return (f"none:{c}:nk", "None", c, "nominal")
def total(c): return (f"sum:{c}:qk", "Sum", c, "quantitative")
def calc(c): return (f"usr:{c}:qk", "User", c, "quantitative")
month = ("tmn:order_date:qk", "Month-Trunc", "order_date", "quantitative")

def sheet(name, title, src, rows=None, cols=None, mark="Bar", texts=(), only_orders=False, sort=None):
    ref = lambda f: f"[{src.name}].[{f[0]}]"
    used = [f for f in (rows, cols, *texts) if f] + ([dim("record_type")] if only_orders else [])
    if sort: used += [sort[1]]
    used = list(dict.fromkeys(used))
    names = list(dict.fromkeys(f[2] for f in used))
    deps = "".join(src.column(c) for c in names)
    deps += "".join(f"<column-instance column='[{c}]' derivation='{d}' name='[{n}]' pivot='key' type='{t}' />" for n, d, c, t in used)
    filt = ""
    if only_orders:
        filt = (f"<filter class='categorical' column='{ref(dim('record_type'))}'><groupfilter function='member' "
                f"level='[none:record_type:nk]' member='&quot;Order&quot;' /></filter>")
    if sort:
        filt += f"<computed-sort column='{ref(sort[0])}' direction='{sort[2]}' using='{ref(sort[1])}' />"
    if only_orders:
        filt += f"<slices><column>{ref(dim('record_type'))}</column></slices>"
    enc = "".join(f"<text column='{ref(f)}' />" for f in texts)
    enc = f"<encodings>{enc}</encodings>" if enc else ""
    label = "<style><style-rule element='mark'><format attr='mark-labels-show' value='true' /></style-rule></style>"
    if name == "KPIs":
        parts = ""
        for cap, f in zip(["Net sales", "Payout", "Shipping %", "Fees %"], texts):
            parts += f"<run fontsize='12'>{cap}: </run><run bold='true' fontsize='18'><![CDATA[<{ref(f)}>]]></run><run fontsize='18'>     </run>"
        label = f"<customized-label><formatted-text>{parts}</formatted-text></customized-label>" + label
    return (f"<worksheet name={q(name)}><layout-options><title><formatted-text><run>{title}</run></formatted-text></title></layout-options>"
            f"<table><view><datasources><datasource caption={q(src.caption)} name='{src.name}' /></datasources>"
            f"<datasource-dependencies datasource='{src.name}'>{deps}</datasource-dependencies>{filt}<aggregation value='true' /></view>"
            f"<style /><panes><pane><view><breakdown value='auto' /></view>"
            f"<mark class='{mark}' />{enc}{label}</pane></panes>"
            f"<rows>{ref(rows) if rows else ''}</rows><cols>{ref(cols) if cols else ''}</cols></table>{sid(name)}</worksheet>")

sales = total("sales_after_seller_discount")
sheets = [
    sheet("KPIs", "Settled records, Aug 1 to Oct 28, 2026", st, mark="Text",
          texts=(total("net_sales"), total("settlement"), calc("ship_pct"), calc("fee_pct"))),
    sheet("Payout breakdown", "Where net sales went", pc, rows=dim("step"), cols=total("amount"),
          texts=(total("amount"),)),
    sheet("Kept per dollar", "Payout per net sales dollar", st, rows=dim("sales_source"), cols=calc("kept"),
          texts=(calc("kept"),), only_orders=True),
    sheet("Product line", "Share of sales by product line", ol, rows=dim("product_line"), cols=calc("share"),
          texts=(calc("share"),)),
    sheet("Sales source", "Share of sales by source", ol, rows=dim("sales_source"), cols=calc("share"),
          texts=(calc("share"),)),
    sheet("Monthly sales", "Monthly sales (January starts on the 12th)", ol, rows=sales, cols=month, mark="Line"),
]
names = ["KPIs", "Payout breakdown", "Kept per dollar", "Product line", "Sales source", "Monthly sales"]

# Dashboard zones use a 0-100000 grid
boxes = [(0, 8000, 100000, 12000), (0, 20000, 50000, 27000), (50000, 20000, 50000, 27000),
         (0, 47000, 50000, 27000), (50000, 47000, 50000, 27000), (0, 74000, 100000, 26000)]
zones = ("<zone h='8000' id='3' type='text' w='100000' x='0' y='0'><formatted-text>"
         "<run bold='true' fontsize='18'>TikTok Shop: where each sales dollar goes (payout is before product cost)</run></formatted-text></zone>")
zones += "".join(f"<zone h='{h}' id='{i}' name={q(n)} w='{w}' x='{x}' y='{y}' />"
                 for i, (n, (x, y, w, h)) in enumerate(zip(names, boxes), 4))
dash = ("<dashboard name='Dashboard'><style /><size maxheight='900' maxwidth='1200' minheight='900' minwidth='1200' />"
        f"<zones><zone h='100000' id='2' type='layout-basic' w='100000' x='0' y='0'>{zones}</zone></zones>{sid('dash')}</dashboard>")
windows = "".join(f"<window class='worksheet' name={q(n)}><cards />{sid('w' + n)}</window>" for n in names)
windows += ("<window class='dashboard' maximized='true' name='Dashboard'><viewpoints>"
            + "".join(f"<viewpoint name={q(n)} />" for n in names) + "</viewpoints><active id='-1' />" + sid('wdash') + "</window>")

twb = ("<?xml version='1.0' encoding='utf-8' ?>\n"
       "<workbook original-version='18.1' source-build='0.0.0 (0000.0.0.0)' source-platform='mac' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>"
       "<document-format-change-manifest><SheetIdentifierTracking /><WindowsPersistSimpleIdentifiers /></document-format-change-manifest>"
       f"<datasources>{st.xml()}{ol.xml()}{pc.xml()}</datasources><worksheets>{''.join(sheets)}</worksheets>"
       f"<dashboards>{dash}</dashboards><windows>{windows}</windows></workbook>")
(OUT / "tiktok_shop_dashboard.twb").write_text(twb, encoding="utf-8")
with zipfile.ZipFile(OUT / "tiktok_shop_dashboard.twbx", "w", zipfile.ZIP_DEFLATED) as z:
    z.write(OUT / "tiktok_shop_dashboard.twb", "tiktok_shop_dashboard.twb")
    for src in (st, ol, pc):
        z.write(P / src.file, f"Data/{src.file}")
(OUT / "tiktok_shop_dashboard.twb").unlink()
print("built")
