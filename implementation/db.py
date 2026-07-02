import sqlite3
import os
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Union

class ValidationError(Exception):
    """Raised when a database validation check fails to prevent SQL injection or bad requests."""
    pass

class BaseDatabaseAdapter(ABC):
    @abstractmethod
    def list_tables(self) -> List[str]:
        pass

    @abstractmethod
    def get_table_schema(self, table: str) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def search(
        self,
        table: str,
        columns: Optional[List[str]] = None,
        filters: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
        limit: int = 20,
        offset: int = 0,
        order_by: Optional[str] = None,
        descending: bool = False
    ) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def insert(self, table: str, values: Dict[str, Any]) -> Dict[str, Any]:
        pass

    @abstractmethod
    def aggregate(
        self,
        table: str,
        metric: str,
        column: Optional[str] = None,
        filters: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
        group_by: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        pass

    def validate_table(self, table: str):
        if not table or not isinstance(table, str):
            raise ValidationError("Table name must be a non-empty string.")
        tables = self.list_tables()
        if table not in tables:
            raise ValidationError(f"Table '{table}' does not exist. Available tables: {', '.join(tables)}")

    def validate_columns(self, table: str, columns: List[str]):
        if not columns:
            return
        schema = self.get_table_schema(table)
        valid_cols = {col["name"] for col in schema}
        for col in columns:
            if col not in valid_cols:
                raise ValidationError(f"Column '{col}' does not exist in table '{table}'. Valid columns: {', '.join(valid_cols)}")


class SQLiteAdapter(BaseDatabaseAdapter):
    def __init__(self, db_path: str):
        self.db_path = os.path.abspath(db_path)
        # Ensure database is initialized before any connection is made
        from init_db import create_database
        create_database(self.db_path)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def list_tables(self) -> List[str]:
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
            return [row["name"] for row in cursor.fetchall()]

    def get_table_schema(self, table: str) -> List[Dict[str, Any]]:
        self.validate_table(table)
        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(f"PRAGMA table_info({table});")
            rows = cursor.fetchall()
            return [
                {
                    "cid": row["cid"],
                    "name": row["name"],
                    "type": row["type"],
                    "notnull": bool(row["notnull"]),
                    "dflt_value": row["dflt_value"],
                    "pk": bool(row["pk"])
                }
                for row in rows
            ]

    def search(
        self,
        table: str,
        columns: Optional[List[str]] = None,
        filters: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
        limit: int = 20,
        offset: int = 0,
        order_by: Optional[str] = None,
        descending: bool = False
    ) -> List[Dict[str, Any]]:
        self.validate_table(table)
        if columns:
            self.validate_columns(table, columns)
            cols_str = ", ".join(columns)
        else:
            cols_str = "*"

        where_clauses = []
        params = []
        if filters:
            allowed_operators = {"=", "!=", "<", ">", "<=", ">=", "like"}
            normalized_filters = []
            if isinstance(filters, dict):
                for col, val in filters.items():
                    if isinstance(val, dict):
                        normalized_filters.append({
                            "column": col,
                            "operator": val.get("operator", "="),
                            "value": val.get("value")
                        })
                    else:
                        normalized_filters.append({
                            "column": col,
                            "operator": "=",
                            "value": val
                        })
            elif isinstance(filters, list):
                for f in filters:
                    if not isinstance(f, dict) or "column" not in f or "value" not in f:
                        raise ValidationError("Each filter must contain 'column' and 'value'.")
                    normalized_filters.append({
                        "column": f["column"],
                        "operator": f.get("operator", "="),
                        "value": f["value"]
                    })
            else:
                raise ValidationError("Filters must be a dictionary or a list of filter dictionaries.")

            self.validate_columns(table, [f["column"] for f in normalized_filters])

            for f in normalized_filters:
                col = f["column"]
                op = str(f["operator"]).lower()
                val = f["value"]
                if op not in allowed_operators:
                    raise ValidationError(f"Unsupported filter operator '{op}'.")
                where_clauses.append(f"{col} {op} ?")
                params.append(val)

        where_str = ""
        if where_clauses:
            where_str = " WHERE " + " AND ".join(where_clauses)

        order_str = ""
        if order_by:
            self.validate_columns(table, [order_by])
            direction = "DESC" if descending else "ASC"
            order_str = f" ORDER BY {order_by} {direction}"

        if not isinstance(limit, int) or limit < 0:
            raise ValidationError("Limit must be a non-negative integer.")
        if not isinstance(offset, int) or offset < 0:
            raise ValidationError("Offset must be a non-negative integer.")

        query = f"SELECT {cols_str} FROM {table}{where_str}{order_str} LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def insert(self, table: str, values: Dict[str, Any]) -> Dict[str, Any]:
        self.validate_table(table)
        if not values or not isinstance(values, dict):
            raise ValidationError("Insert payload 'values' must be a non-empty dictionary.")

        cols = list(values.keys())
        self.validate_columns(table, cols)

        cols_str = ", ".join(cols)
        placeholders = ", ".join(["?"] * len(cols))
        query = f"INSERT INTO {table} ({cols_str}) VALUES ({placeholders});"
        params = list(values.values())

        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            last_id = cursor.lastrowid
            conn.commit()
            
            schema = self.get_table_schema(table)
            pk_col = next((col["name"] for col in schema if col["pk"]), None)
            if pk_col and last_id is not None:
                cursor.execute(f"SELECT * FROM {table} WHERE {pk_col} = ?;", (last_id,))
                row = cursor.fetchone()
                if row:
                    return dict(row)
            return {**values, "id": last_id}

    def aggregate(
        self,
        table: str,
        metric: str,
        column: Optional[str] = None,
        filters: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
        group_by: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        allowed_metrics = {"count", "avg", "sum", "min", "max"}
        metric_lower = str(metric).lower()
        if metric_lower not in allowed_metrics:
            raise ValidationError(f"Unsupported metric '{metric}'.")

        self.validate_table(table)

        if column:
            if column != "*":
                self.validate_columns(table, [column])
            col_expr = column
        else:
            if metric_lower == "count":
                col_expr = "*"
            else:
                raise ValidationError(f"Column is required for metric '{metric}'.")

        group_select = ""
        group_clause = ""
        if group_by:
            self.validate_columns(table, [group_by])
            group_select = f"{group_by}, "
            group_clause = f" GROUP BY {group_by}"

        where_clauses = []
        params = []
        if filters:
            allowed_operators = {"=", "!=", "<", ">", "<=", ">=", "like"}
            normalized_filters = []
            if isinstance(filters, dict):
                for col, val in filters.items():
                    if isinstance(val, dict):
                        normalized_filters.append({
                            "column": col,
                            "operator": val.get("operator", "="),
                            "value": val.get("value")
                        })
                    else:
                        normalized_filters.append({
                            "column": col,
                            "operator": "=",
                            "value": val
                        })
            elif isinstance(filters, list):
                for f in filters:
                    if not isinstance(f, dict) or "column" not in f or "value" not in f:
                        raise ValidationError("Each filter must contain 'column' and 'value'.")
                    normalized_filters.append({
                        "column": f["column"],
                        "operator": f.get("operator", "="),
                        "value": f["value"]
                    })
            else:
                raise ValidationError("Filters must be a dictionary or a list of filter dictionaries.")

            self.validate_columns(table, [f["column"] for f in normalized_filters])

            for f in normalized_filters:
                col = f["column"]
                op = str(f["operator"]).lower()
                val = f["value"]
                if op not in allowed_operators:
                    raise ValidationError(f"Unsupported filter operator '{op}'.")
                where_clauses.append(f"{col} {op} ?")
                params.append(val)

        where_str = ""
        if where_clauses:
            where_str = " WHERE " + " AND ".join(where_clauses)

        query = f"SELECT {group_select}{metric_lower}({col_expr}) AS value FROM {table}{where_str}{group_clause}"

        with self.connect() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]


class PostgreSQLAdapter(BaseDatabaseAdapter):
    """
    PostgreSQL Adapter that shares the exact same interface as SQLiteAdapter.
    Uses 'psycopg2' internally.
    """
    def __init__(self, dsn: str):
        self.dsn = dsn
        try:
            import psycopg2
            from psycopg2.extras import RealDictCursor
            self.psycopg2 = psycopg2
            self.RealDictCursor = RealDictCursor
        except ImportError:
            raise RuntimeError("The 'psycopg2' package is required to use PostgreSQLAdapter.")

    def connect(self):
        return self.psycopg2.connect(self.dsn)

    def list_tables(self) -> List[str]:
        # Exclude system schemas (pg_catalog, information_schema)
        with self.connect() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema='public';"
                )
                return [row[0] for row in cursor.fetchall()]

    def get_table_schema(self, table: str) -> List[Dict[str, Any]]:
        self.validate_table(table)
        with self.connect() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT column_name, data_type, is_nullable 
                    FROM information_schema.columns 
                    WHERE table_name = %s AND table_schema='public';
                    """,
                    (table,)
                )
                rows = cursor.fetchall()
                # Check for primary key
                cursor.execute(
                    """
                    SELECT a.attname
                    FROM   pg_index i
                    JOIN   pg_attribute a ON a.attrelid = i.indrelid
                                         AND a.attnum = ANY(i.indkey)
                    WHERE  i.indrelid = %s::regclass
                    AND    i.indisprimary;
                    """,
                    (table,)
                )
                pk_cols = {r[0] for r in cursor.fetchall()}
                
                return [
                    {
                        "cid": idx,
                        "name": row[0],
                        "type": row[1].upper(),
                        "notnull": row[2] == "NO",
                        "dflt_value": None,
                        "pk": row[0] in pk_cols
                    }
                    for idx, row in enumerate(rows)
                ]

    def search(
        self,
        table: str,
        columns: Optional[List[str]] = None,
        filters: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
        limit: int = 20,
        offset: int = 0,
        order_by: Optional[str] = None,
        descending: bool = False
    ) -> List[Dict[str, Any]]:
        self.validate_table(table)
        if columns:
            self.validate_columns(table, columns)
            cols_str = ", ".join(columns)
        else:
            cols_str = "*"

        where_clauses = []
        params = []
        if filters:
            allowed_operators = {"=", "!=", "<", ">", "<=", ">=", "like"}
            normalized_filters = []
            if isinstance(filters, dict):
                for col, val in filters.items():
                    if isinstance(val, dict):
                        normalized_filters.append({
                            "column": col,
                            "operator": val.get("operator", "="),
                            "value": val.get("value")
                        })
                    else:
                        normalized_filters.append({
                            "column": col,
                            "operator": "=",
                            "value": val
                        })
            elif isinstance(filters, list):
                for f in filters:
                    if not isinstance(f, dict) or "column" not in f or "value" not in f:
                        raise ValidationError("Each filter must contain 'column' and 'value'.")
                    normalized_filters.append({
                        "column": f["column"],
                        "operator": f.get("operator", "="),
                        "value": f["value"]
                    })
            else:
                raise ValidationError("Filters must be a dictionary or a list of filter dictionaries.")

            self.validate_columns(table, [f["column"] for f in normalized_filters])

            for f in normalized_filters:
                col = f["column"]
                op = str(f["operator"]).lower()
                val = f["value"]
                if op not in allowed_operators:
                    raise ValidationError(f"Unsupported filter operator '{op}'.")
                # PostgreSQL uses %s instead of ?
                where_clauses.append(f"{col} {op} %s")
                params.append(val)

        where_str = ""
        if where_clauses:
            where_str = " WHERE " + " AND ".join(where_clauses)

        order_str = ""
        if order_by:
            self.validate_columns(table, [order_by])
            direction = "DESC" if descending else "ASC"
            order_str = f" ORDER BY {order_by} {direction}"

        if not isinstance(limit, int) or limit < 0:
            raise ValidationError("Limit must be a non-negative integer.")
        if not isinstance(offset, int) or offset < 0:
            raise ValidationError("Offset must be a non-negative integer.")

        query = f"SELECT {cols_str} FROM {table}{where_str}{order_str} LIMIT %s OFFSET %s"
        params.extend([limit, offset])

        with self.connect() as conn:
            with conn.cursor(cursor_factory=self.RealDictCursor) as cursor:
                cursor.execute(query, params)
                return [dict(row) for row in cursor.fetchall()]

    def insert(self, table: str, values: Dict[str, Any]) -> Dict[str, Any]:
        self.validate_table(table)
        if not values or not isinstance(values, dict):
            raise ValidationError("Insert payload 'values' must be a non-empty dictionary.")

        cols = list(values.keys())
        self.validate_columns(table, cols)

        cols_str = ", ".join(cols)
        placeholders = ", ".join(["%s"] * len(cols))
        query = f"INSERT INTO {table} ({cols_str}) VALUES ({placeholders}) RETURNING *;"
        params = list(values.values())

        with self.connect() as conn:
            with conn.cursor(cursor_factory=self.RealDictCursor) as cursor:
                cursor.execute(query, params)
                inserted = cursor.fetchone()
                conn.commit()
                return dict(inserted) if inserted else {**values}

    def aggregate(
        self,
        table: str,
        metric: str,
        column: Optional[str] = None,
        filters: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
        group_by: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        allowed_metrics = {"count", "avg", "sum", "min", "max"}
        metric_lower = str(metric).lower()
        if metric_lower not in allowed_metrics:
            raise ValidationError(f"Unsupported metric '{metric}'.")

        self.validate_table(table)

        if column:
            if column != "*":
                self.validate_columns(table, [column])
            col_expr = column
        else:
            if metric_lower == "count":
                col_expr = "*"
            else:
                raise ValidationError(f"Column is required for metric '{metric}'.")

        group_select = ""
        group_clause = ""
        if group_by:
            self.validate_columns(table, [group_by])
            group_select = f"{group_by}, "
            group_clause = f" GROUP BY {group_by}"

        where_clauses = []
        params = []
        if filters:
            allowed_operators = {"=", "!=", "<", ">", "<=", ">=", "like"}
            normalized_filters = []
            if isinstance(filters, dict):
                for col, val in filters.items():
                    if isinstance(val, dict):
                        normalized_filters.append({
                            "column": col,
                            "operator": val.get("operator", "="),
                            "value": val.get("value")
                        })
                    else:
                        normalized_filters.append({
                            "column": col,
                            "operator": "=",
                            "value": val
                        })
            elif isinstance(filters, list):
                for f in filters:
                    if not isinstance(f, dict) or "column" not in f or "value" not in f:
                        raise ValidationError("Each filter must contain 'column' and 'value'.")
                    normalized_filters.append({
                        "column": f["column"],
                        "operator": f.get("operator", "="),
                        "value": f["value"]
                    })
            else:
                raise ValidationError("Filters must be a dictionary or a list of filter dictionaries.")

            self.validate_columns(table, [f["column"] for f in normalized_filters])

            for f in normalized_filters:
                col = f["column"]
                op = str(f["operator"]).lower()
                val = f["value"]
                if op not in allowed_operators:
                    raise ValidationError(f"Unsupported filter operator '{op}'.")
                where_clauses.append(f"{col} {op} %s")
                params.append(val)

        where_str = ""
        if where_clauses:
            where_str = " WHERE " + " AND ".join(where_clauses)

        query = f"SELECT {group_select}{metric_lower}({col_expr}) AS value FROM {table}{where_str}{group_clause}"

        with self.connect() as conn:
            with conn.cursor(cursor_factory=self.RealDictCursor) as cursor:
                cursor.execute(query, params)
                return [dict(row) for row in cursor.fetchall()]
