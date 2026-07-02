# Lab: Build a Database MCP Server with FastMCP and SQLite / PostgreSQL

This project implements a Model Context Protocol (MCP) server using Python and FastMCP that exposes a SQLite database (and optionally PostgreSQL) with safe validation, parameterization, dynamic adapter swapping, and output formatting.

## Project Structure

```text
implementation/
  db.py               # Database Adapters (BaseDatabaseAdapter, SQLiteAdapter, PostgreSQLAdapter)
  init_db.py          # SQLite database schema definition and data seeding
  mcp_server.py       # FastMCP server exposing tools, resources, and transport modes
  verify_server.py    # Local smoke testing script for DB and validation checks
  start_inspector.sh  # Script to run MCP Inspector locally
  tests/
    test_server.py    # Unit tests suite
```

---

## Setup Instructions

### 1. Prerequisites
Make sure you have Python 3.10+ and `pip` installed.
Install the dependencies (including `fastmcp`):
```bash
pip install fastmcp
```
*(If you want to use PostgreSQL, install `psycopg2` as well).*

### 2. Initialize the Database
The database is automatically initialized and seeded at `implementation/lab.db` when you run the server or the verification script.
To run a local smoke test:
```bash
python3 implementation/verify_server.py
```

### 3. Run Unit Tests
To verify all operations, safety checks, and pagination formats:
```bash
python3 -m unittest implementation/tests/test_server.py
```

---

## Exposed MCP Features

### Tools

1. **`search`**: Query rows from a table with filters, pagination, and sorting.
   - Parameters:
     - `table` (string): The table name.
     - `filters` (object/array, optional): Dict or list of filter items (e.g. `{"cohort": "A1"}` or `[{"column": "score", "operator": ">=", "value": 8.0}]`).
     - `columns` (array, optional): List of columns to retrieve.
     - `limit` (integer, default 20): Page size.
     - `offset` (integer, default 0): Offset.
     - `order_by` (string, optional): Column name.
     - `descending` (boolean, default False): Sort direction.
   - *Polish*: Returns structured JSON containing query `results` and a `pagination` guidance block detailing if more records are available and suggesting the next offset.

2. **`insert`**: Insert a row into a table.
   - Parameters:
     - `table` (string): The table name.
     - `values` (object): Column-value mapping for the new row.

3. **`aggregate`**: Perform metrics like `count`, `avg`, `sum`, `min`, `max` with optional grouping and filtering.
   - Parameters:
     - `table` (string): The table name.
     - `metric` (string): Standard function (e.g. `count`, `avg`).
     - `column` (string, optional): Column to aggregate on.
     - `filters` (object/array, optional): Filter criteria.
     - `group_by` (string, optional): Column to group results by.

### Resources

- **`schema://database`**: Exposes the full database schema containing all tables and column details in JSON.
- **`schema://table/{table_name}`**: Dynamic resource providing the schema for a specific table.

---

## Bonus Features Implemented

### 1. Swappable Database Layer (SQLite & PostgreSQL)
The database logic is abstracted into `BaseDatabaseAdapter`. 
- By default, the server uses `SQLiteAdapter`.
- If either the `DATABASE_URL` or `POSTGRES_DSN` environment variable is set, the server automatically swaps to the `PostgreSQLAdapter` (which leverages `psycopg2` internally to run identical validated and parameterized queries against your Postgres instance).

### 2. SSE (Server-Sent Events) Transport Mode
You can start the server in SSE mode instead of standard input/output (stdio) by passing the `--transport sse` argument:
```bash
python3 implementation/mcp_server.py --transport sse
```

### 3. Extra Polish (Pagination Guidance & Output Limits)
- In the `search` tool, output results are capped at a safe limit of 100 rows to prevent token overflow.
- The returned JSON includes pagination guidance (e.g., `has_more` and `next_offset_guidance`) helping downstream LLMs query subsequent pages sequentially.

---

## Testing via MCP Inspector

To test the server using the interactive MCP Inspector UI:
```bash
chmod +x implementation/start_inspector.sh
./implementation/start_inspector.sh
```
This runs the `@modelcontextprotocol/inspector` showing the tool schemas, resources, and allowing you to execute queries directly.

---

## Client Integration Examples

### Claude Code
Add the server config in your `.mcp.json` (replace `/ABSOLUTE/PATH/` with your actual workspace path):
```json
{
  "mcpServers": {
    "sqlite-lab": {
      "type": "stdio",
      "command": "python3",
      "args": ["/ABSOLUTE/PATH/TO/implementation/mcp_server.py"],
      "env": {}
    }
  }
}
```

### Gemini CLI
Run the following command to register the server:
```bash
gemini mcp add sqlite-lab python3 /ABSOLUTE/PATH/TO/implementation/mcp_server.py --description "SQLite lab FastMCP server" --timeout 10000
```
Verify with:
```bash
gemini mcp list
gemini --allowed-mcp-server-names sqlite-lab --yolo -p "Use the sqlite-lab MCP server and show me the top 2 students by score."
```