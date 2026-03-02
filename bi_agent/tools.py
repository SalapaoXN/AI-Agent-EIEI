"""
Tools for the BI Agent to interact with the database
"""
from bi_agent.db import get_database_schema as _get_schema, get_slim_schema as _get_slim_schema, get_connection


def get_database_schema() -> str:
    """Full schema — ทุก column"""
    return _get_schema()


def get_slim_schema() -> str:
    """Slim schema — เฉพาะ PK, FK, column names+types (ประหยัด token ~60%)"""
    return _get_slim_schema()


def execute_sql_and_format(sql_query: str) -> dict:
    """Execute a SQL SELECT query and return formatted results."""
    try:
        if not sql_query.strip().upper().startswith('SELECT'):
            return {"error": "Only SELECT queries are allowed", "row_count": 0, "columns": [], "data": []}

        conn   = get_connection()
        cursor = conn.cursor()
        cursor.execute(sql_query)

        columns = [desc[0] for desc in cursor.description]
        rows    = cursor.fetchall()

        data = []
        for row in rows:
            row_dict = {}
            for i, col in enumerate(columns):
                val = row[i]
                if val is not None and not isinstance(val, (str, int, float, bool)):
                    val = str(val)
                row_dict[col] = val
            data.append(row_dict)

        conn.close()
        return {"row_count": len(data), "columns": columns, "data": data, "sql_query": sql_query}

    except Exception as e:
        return {"error": f"Query execution failed: {str(e)}", "row_count": 0, "columns": [], "data": [], "sql_query": sql_query}


class DatabaseTools:
    @staticmethod
    def get_schema():
        return get_database_schema()

    @staticmethod
    def get_slim_schema():
        return get_slim_schema()

    @staticmethod
    def execute_query(sql_query: str):
        return execute_sql_and_format(sql_query)