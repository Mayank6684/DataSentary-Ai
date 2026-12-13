"""SQL analytics queries for the retail analytics table (Phase 6).

Metric definitions (documented, consistent everywhere):
  gross revenue  = Σ quantity×price over ordinary sales lines
                   (quantity > 0 and invoice not starting with 'C')
  returns        = Σ quantity×price over cancellation/return lines
                   (quantity < 0 or invoice starting with 'C'; normally negative)
  net revenue    = gross + returns
  orders         = distinct non-cancellation invoices
  avg order value= net revenue / orders

Identifiers are always double-quoted via quote_ident(); every *value*
(dates, country, limits) is a bound parameter — never string-formatted.
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import text


def quote_ident(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


class RetailQueries:
    def __init__(self, table: str, cols: dict[str, str]):
        self.table = quote_ident(table)
        self.c = {k: quote_ident(v) for k, v in cols.items()}
        self.cols = cols

    # -- helpers ---------------------------------------------------------------
    def _where(self, start=None, end=None, country=None) -> tuple[str, dict]:
        frags, params = [], {}
        if start is not None:
            frags.append(f"{self.c['date']} >= :p_start")
            params["p_start"] = start
        if end is not None:
            frags.append(f"{self.c['date']} < :p_end_exclusive")
            params["p_end_exclusive"] = end
        if country is not None and "country" in self.c:
            frags.append(f"{self.c['country']} = :p_country")
            params["p_country"] = country
        return (" WHERE " + " AND ".join(frags)) if frags else "", params

    def _rev_exprs(self) -> dict[str, str]:
        q, p, inv = self.c["quantity"], self.c["price"], self.c["invoice"]
        amount = f"({q} * {p})"
        is_cancel = f"({inv})::text LIKE 'C%'"
        return {
            "gross": f"CASE WHEN {q} > 0 AND NOT {is_cancel} THEN {amount} ELSE 0 END",
            "returns": f"CASE WHEN {q} < 0 OR {is_cancel} THEN {amount} ELSE 0 END",
            "net": amount,
            "is_cancel": is_cancel,
        }

    def _read(self, conn, sql: str, params: dict) -> pd.DataFrame:
        return pd.read_sql_query(text(sql), conn, params=params)

    def _require(self, *keys: str) -> None:
        missing = [k for k in keys if k not in self.c]
        if missing:
            raise ValueError(f"Retail mapping lacks required column(s): {', '.join(missing)}")

    # -- queries ---------------------------------------------------------------
    def revenue_summary(self, conn, start=None, end=None, country=None) -> pd.DataFrame:
        e = self._rev_exprs()
        where, params = self._where(start, end, country)
        sql = f"""
            SELECT
                COALESCE(SUM({e['gross']}), 0) AS gross_revenue,
                COALESCE(SUM({e['returns']}), 0) AS return_value,
                COALESCE(SUM({e['net']}), 0) AS net_revenue,
                COUNT(DISTINCT CASE WHEN NOT {e['is_cancel']} THEN ({self.c['invoice']})::text END) AS orders,
                COUNT(*) AS lines
            FROM {self.table}{where}
        """
        return self._read(conn, sql, params)

    def monthly_revenue(self, conn, start=None, end=None, country=None) -> pd.DataFrame:
        e = self._rev_exprs()
        where, params = self._where(start, end, country)
        sql = f"""
            WITH monthly AS (
                SELECT date_trunc('month', {self.c['date']})::date AS month,
                       COALESCE(SUM({e['net']}), 0) AS net_revenue,
                       COALESCE(SUM({e['gross']}), 0) AS gross_revenue,
                       COUNT(DISTINCT CASE WHEN NOT {e['is_cancel']} THEN ({self.c['invoice']})::text END) AS orders,
                       COUNT(*) AS lines
                FROM {self.table}{where}
                GROUP BY 1
            )
            SELECT *, SUM(net_revenue) OVER (ORDER BY month) AS cumulative_net_revenue
            FROM monthly ORDER BY month
        """
        return self._read(conn, sql, params)

    def country_revenue(self, conn, start=None, end=None, country=None) -> pd.DataFrame:
        self._require("country")
        e = self._rev_exprs()
        where, params = self._where(start, end, country)
        sql = f"""
            WITH by_country AS (
                SELECT {self.c['country']} AS country,
                       COALESCE(SUM({e['net']}), 0) AS net_revenue,
                       COUNT(DISTINCT CASE WHEN NOT {e['is_cancel']} THEN ({self.c['invoice']})::text END) AS orders
                FROM {self.table}{where}
                GROUP BY 1
            )
            SELECT *, CASE WHEN SUM(net_revenue) OVER () = 0 THEN 0
                           ELSE ROUND((100.0 * net_revenue / SUM(net_revenue) OVER ())::numeric, 2) END AS revenue_share_pct
            FROM by_country ORDER BY net_revenue DESC
        """
        return self._read(conn, sql, params)

    def top_products(self, conn, limit=10, start=None, end=None, country=None) -> pd.DataFrame:
        self._require("stock_code")
        e = self._rev_exprs()
        where, params = self._where(start, end, country)
        params["p_limit"] = int(limit)
        desc = f"MAX({self.c['description']})" if "description" in self.c else "''"
        sql = f"""
            SELECT {self.c['stock_code']} AS stock_code,
                   {desc} AS description,
                   COALESCE(SUM(CASE WHEN {self.c['quantity']} > 0 AND NOT {e['is_cancel']} THEN {self.c['quantity']} ELSE 0 END), 0) AS units_sold,
                   COALESCE(SUM({e['net']}), 0) AS net_revenue,
                   COUNT(DISTINCT ({self.c['invoice']})::text) AS invoices
            FROM {self.table}{where}
            GROUP BY 1 ORDER BY net_revenue DESC LIMIT :p_limit
        """
        return self._read(conn, sql, params)

    def top_customers(self, conn, limit=10, start=None, end=None, country=None) -> pd.DataFrame:
        self._require("customer")
        e = self._rev_exprs()
        where, params = self._where(start, end, country)
        params["p_limit"] = int(limit)
        sql = f"""
            WITH per_customer AS (
                SELECT ({self.c['customer']})::text AS customer,
                       COALESCE(SUM({e['net']}), 0) AS net_revenue,
                       COUNT(DISTINCT CASE WHEN NOT {e['is_cancel']} THEN ({self.c['invoice']})::text END) AS orders,
                       COUNT(*) AS lines,
                       MIN({self.c['date']}) AS first_purchase,
                       MAX({self.c['date']}) AS last_purchase
                FROM {self.table}{where}
                GROUP BY 1
            )
            SELECT *, CASE WHEN orders = 0 THEN 0 ELSE net_revenue / orders END AS avg_order_value
            FROM per_customer
            WHERE customer <> '' AND customer IS NOT NULL
            ORDER BY net_revenue DESC LIMIT :p_limit
        """
        return self._read(conn, sql, params)

    def customer_frequency(self, conn, start=None, end=None, country=None) -> pd.DataFrame:
        self._require("customer")
        e = self._rev_exprs()
        where, params = self._where(start, end, country)
        sql = f"""
            WITH per_customer AS (
                SELECT ({self.c['customer']})::text AS customer,
                       COUNT(DISTINCT CASE WHEN NOT {e['is_cancel']} THEN ({self.c['invoice']})::text END) AS orders,
                       COALESCE(SUM({e['net']}), 0) AS net_revenue
                FROM {self.table}{where}
                GROUP BY 1
            )
            SELECT customer, orders, net_revenue,
                   CASE WHEN orders = 0 THEN 0 ELSE net_revenue / orders END AS avg_order_value
            FROM per_customer
            WHERE customer <> ''
            ORDER BY orders DESC, net_revenue DESC
        """
        return self._read(conn, sql, params)

    def return_analysis(self, conn, start=None, end=None, country=None) -> pd.DataFrame:
        e = self._rev_exprs()
        where, params = self._where(start, end, country)
        sql = f"""
            SELECT date_trunc('month', {self.c['date']})::date AS month,
                   COUNT(*) AS total_lines,
                   COUNT(*) FILTER (WHERE {self.c['quantity']} < 0 OR {e['is_cancel']}) AS cancelled_lines,
                   COALESCE(SUM({e['returns']}), 0) AS return_value,
                   CASE WHEN COUNT(*) = 0 THEN 0
                        ELSE ROUND((100.0 * COUNT(*) FILTER (WHERE {self.c['quantity']} < 0 OR {e['is_cancel']}) / COUNT(*))::numeric, 2) END AS return_rate_pct
            FROM {self.table}{where}
            GROUP BY 1 ORDER BY 1
        """
        return self._read(conn, sql, params)

    def product_performance(self, conn, limit=50, start=None, end=None, country=None) -> pd.DataFrame:
        self._require("stock_code")
        e = self._rev_exprs()
        where, params = self._where(start, end, country)
        params["p_limit"] = int(limit)
        desc = f"MAX({self.c['description']})" if "description" in self.c else "''"
        cust_expr = f"COUNT(DISTINCT ({self.c['customer']})::text)" if "customer" in self.c else "0"
        sql = f"""
            SELECT {self.c['stock_code']} AS stock_code,
                   {desc} AS description,
                   COALESCE(SUM({e['net']}), 0) AS net_revenue,
                   COALESCE(SUM(CASE WHEN {self.c['quantity']} > 0 AND NOT {e['is_cancel']} THEN {self.c['quantity']} ELSE 0 END), 0) AS units_sold,
                   {cust_expr} AS customers
            FROM {self.table}{where}
            GROUP BY 1 ORDER BY net_revenue DESC LIMIT :p_limit
        """
        return self._read(conn, sql, params)

    def distinct_countries(self, conn) -> list[str]:
        self._require("country")
        df = self._read(conn, f"SELECT DISTINCT {self.c['country']} AS country FROM {self.table} ORDER BY 1", {})
        return [str(v) for v in df["country"].dropna().tolist()]

    def date_bounds(self, conn) -> tuple:
        df = self._read(conn, f"SELECT MIN({self.c['date']}) AS mn, MAX({self.c['date']}) AS mx FROM {self.table}", {})
        if df.empty:
            return (None, None)
        return (df.iloc[0]["mn"], df.iloc[0]["mx"])
