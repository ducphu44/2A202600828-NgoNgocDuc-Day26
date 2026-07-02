import os
import sys
import json
from typing import List, Dict, Any, Optional, Union

# Ensure the implementation directory is in the import path
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from fastmcp import FastMCP
from db import SQLiteAdapter, PostgreSQLAdapter, ValidationError, BaseDatabaseAdapter

# Create the server object
mcp = FastMCP("sqlite-lab")

# Determine which database adapter to use (Dynamic swap)
postgres_dsn = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_DSN")
adapter: BaseDatabaseAdapter

if postgres_dsn:
    print("Using PostgreSQL Adapter", file=sys.stderr)
    adapter = PostgreSQLAdapter(postgres_dsn)
else:
    print("Using SQLite Adapter", file=sys.stderr)
    db_path = os.path.join(current_dir, "lab.db")
    adapter = SQLiteAdapter(db_path)

# Output safety limits
MAX_OUTPUT_LIMIT = 100

@mcp.tool(name="search")
def search(
    table: str,
    filters: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
    columns: Optional[List[str]] = None,
    limit: int = 20,
    offset: int = 0,
    order_by: Optional[str] = None,
    descending: bool = False
) -> str:
    """
    Search rows from a database table with filter, ordering, and pagination support.
    
    Parameters:
    - table: Name of the table to search.
    - filters: Dynamic filters (e.g. {"cohort": "A1"} or [{"column": "score", "operator": ">=", "value": 8.0}]).
    - columns: List of columns to retrieve. Defaults to all columns.
    - limit: Maximum number of rows to return (default 20, max 100).
    - offset: Number of rows to skip (default 0).
    - order_by: Column name to order by.
    - descending: Sort descending if True, ascending if False.
    """
    try:
        # Enforce output safety limit
        actual_limit = min(limit, MAX_OUTPUT_LIMIT)
        
        results = adapter.search(
            table=table,
            columns=columns,
            filters=filters,
            limit=actual_limit,
            offset=offset,
            order_by=order_by,
            descending=descending
        )
        
        # Add rich pagination metadata & guidance
        payload = {
            "results": results,
            "pagination": {
                "limit_applied": actual_limit,
                "offset_applied": offset,
                "records_returned": len(results),
                "has_more": len(results) >= actual_limit,
                "next_offset_guidance": offset + len(results) if len(results) >= actual_limit else None
            }
        }
        return json.dumps(payload, indent=2, ensure_ascii=False)
    except ValidationError as e:
        return json.dumps({"error": "Validation Error", "message": str(e)}, indent=2)
    except Exception as e:
        return json.dumps({"error": "Execution Error", "message": str(e)}, indent=2)

@mcp.tool(name="insert")
def insert(table: str, values: Dict[str, Any]) -> str:
    """
    Insert a new row into the specified table.
    
    Parameters:
    - table: Name of the table.
    - values: Dict of column-value pairs representing the row to insert.
    """
    try:
        inserted_row = adapter.insert(table=table, values=values)
        return json.dumps({
            "status": "success",
            "inserted": inserted_row
        }, indent=2, ensure_ascii=False)
    except ValidationError as e:
        return json.dumps({"error": "Validation Error", "message": str(e)}, indent=2)
    except Exception as e:
        return json.dumps({"error": "Execution Error", "message": str(e)}, indent=2)

@mcp.tool(name="aggregate")
def aggregate(
    table: str,
    metric: str,
    column: Optional[str] = None,
    filters: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None,
    group_by: Optional[str] = None
) -> str:
    """
    Compute aggregate metrics (count, avg, sum, min, max) on a database table.
    
    Parameters:
    - table: Name of the table.
    - metric: The metric function (count, avg, sum, min, max).
    - column: Column to perform aggregation on. For 'count', can be empty.
    - filters: Filter conditions (same format as search).
    - group_by: Column name to group results by.
    """
    try:
        results = adapter.aggregate(
            table=table,
            metric=metric,
            column=column,
            filters=filters,
            group_by=group_by
        )
        return json.dumps(results, indent=2, ensure_ascii=False)
    except ValidationError as e:
        return json.dumps({"error": "Validation Error", "message": str(e)}, indent=2)
    except Exception as e:
        return json.dumps({"error": "Execution Error", "message": str(e)}, indent=2)

@mcp.resource("schema://database")
def database_schema() -> str:
    """
    Retrieve the full database schema snapshot containing all tables and column details.
    """
    try:
        schema_data = {}
        tables = adapter.list_tables()
        for t in tables:
            schema_data[t] = adapter.get_table_schema(t)
        return json.dumps(schema_data, indent=2, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": "Failed to fetch schema", "message": str(e)}, indent=2)

@mcp.resource("schema://table/{table_name}")
def table_schema(table_name: str) -> str:
    """
    Retrieve the schema details for a specific database table.
    """
    try:
        schema = adapter.get_table_schema(table_name)
        return json.dumps({table_name: schema}, indent=2, ensure_ascii=False)
    except ValidationError as e:
        return json.dumps({"error": "Validation Error", "message": str(e)}, indent=2)
    except Exception as e:
        return json.dumps({"error": "Execution Error", "message": str(e)}, indent=2)

if __name__ == "__main__":
    # Support command line transport argument
    transport = "stdio"
    if "--transport" in sys.argv:
        idx = sys.argv.index("--transport")
        if idx + 1 < len(sys.argv):
            transport = sys.argv[idx + 1].lower()
            sys.argv.pop(idx + 1)
        sys.argv.pop(idx)

    if transport == "sse":
        print("Starting FastMCP server over SSE...", file=sys.stderr)
        mcp.run(transport="sse")
    else:
        mcp.run(transport="stdio")
