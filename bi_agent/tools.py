"""
Tools for the BI Agent to interact with the database
"""
from bi_agent.db import get_database_schema as _get_schema, get_connection


def get_database_schema() -> str:
    """
    Get the complete database schema showing all tables and their columns.
    
    Returns:
        str: Formatted schema information including table names, column names,
             data types, and primary keys
    """
    return _get_schema()


def execute_sql_and_format(sql_query: str) -> dict:
    """
    Execute a SQL SELECT query and return formatted results.
    
    Args:
        sql_query: The SQL SELECT query to execute
    
    Returns:
        dict: Contains 'row_count', 'columns', 'data', and optionally 'error'
    """
    try:
        query_upper = sql_query.strip().upper()
        if not query_upper.startswith('SELECT'):
            return {
                "error": "Only SELECT queries are allowed",
                "row_count": 0,
                "columns": [],
                "data": []
            }
        
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(sql_query)
        
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        
        data = []
        for row in rows:
            row_dict = {}
            for i, column in enumerate(columns):
                value = row[i]
                if value is not None and not isinstance(value, (str, int, float, bool)):
                    value = str(value)
                row_dict[column] = value
            data.append(row_dict)
        
        conn.close()
        
        return {
            "row_count": len(data),
            "columns": columns,
            "data": data,
            "sql_query": sql_query
        }
        
    except Exception as e:
        return {
            "error": f"Query execution failed: {str(e)}",
            "row_count": 0,
            "columns": [],
            "data": [],
            "sql_query": sql_query
        }


class DatabaseTools:
    """Collection of database utility tools"""
    
    @staticmethod
    def get_schema():
        return get_database_schema()
    
    @staticmethod
    def execute_query(sql_query: str):
        return execute_sql_and_format(sql_query)