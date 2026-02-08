"""
Database connection utilities for MS SQL Server
"""
import os
import pyodbc
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

# โหลด environment variables
load_dotenv()


def get_connection():
    """
    Create and return a pyodbc connection to MS SQL Server
    
    Returns:
        pyodbc.Connection: Database connection object
    """
    server = os.getenv('MSSQL_SERVER')
    database = os.getenv('MSSQL_DATABASE')
    username = os.getenv('MSSQL_USERNAME')
    password = os.getenv('MSSQL_PASSWORD')
    driver = os.getenv('MSSQL_DRIVER', 'ODBC Driver 18 for SQL Server')
    
    if not all([server, database, username, password]):
        raise ValueError(
            "Missing database configuration. Please check your .env file. "
            "Required: MSSQL_SERVER, MSSQL_DATABASE, MSSQL_USERNAME, MSSQL_PASSWORD"
        )
    
    connection_string = (
        f'DRIVER={{{driver}}};'
        f'SERVER={server};'
        f'DATABASE={database};'
        f'UID={username};'
        f'PWD={password};'
        f'TrustServerCertificate=yes;'
    )
    
    try:
        conn = pyodbc.connect(connection_string, timeout=10)
        return conn
    except pyodbc.Error as e:
        raise ConnectionError(f"Failed to connect to database: {str(e)}")


def create_db_engine() -> Engine:
    """
    Create and return a SQLAlchemy engine for MS SQL Server
    
    Returns:
        Engine: SQLAlchemy database engine
    """
    server = os.getenv('MSSQL_SERVER')
    database = os.getenv('MSSQL_DATABASE')
    username = os.getenv('MSSQL_USERNAME')
    password = os.getenv('MSSQL_PASSWORD')
    driver = os.getenv('MSSQL_DRIVER', 'ODBC Driver 18 for SQL Server')
    
    if not all([server, database, username, password]):
        raise ValueError(
            "Missing database configuration. Please check your .env file."
        )
    
    # SQLAlchemy connection string for MS SQL Server
    connection_string = (
        f"mssql+pyodbc://{username}:{password}@{server}/{database}"
        f"?driver={driver.replace(' ', '+')}"
        f"&TrustServerCertificate=yes"
    )
    
    engine = create_engine(connection_string, pool_pre_ping=True)
    return engine


def validate_connection() -> tuple[bool, str]:
    """
    Validate database connection
    
    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        engine = create_db_engine()
        with engine.connect() as conn:
            result = conn.execute(text("SELECT @@VERSION"))
            version = result.fetchone()[0]
            return True, f"✅ Connected successfully!\nSQL Server: {version[:100]}..."
    except Exception as e:
        return False, f"❌ Connection failed: {str(e)}"


def get_schema_info() -> dict:
    """
    Get detailed schema information using SQLAlchemy inspector
    
    Returns:
        dict: Schema information including tables and columns
    """
    try:
        engine = create_db_engine()
        inspector = inspect(engine)
        
        schema_info = {}
        for table_name in inspector.get_table_names():
            columns = []
            for column in inspector.get_columns(table_name):
                columns.append({
                    'name': column['name'],
                    'type': str(column['type']),
                    'nullable': column['nullable']
                })
            
            pk_constraint = inspector.get_pk_constraint(table_name)
            primary_keys = pk_constraint.get('constrained_columns', [])
            
            schema_info[table_name] = {
                'columns': columns,
                'primary_keys': primary_keys
            }
        
        return schema_info
        
    except Exception as e:
        return {'error': str(e)}


def get_database_schema() -> str:
    """
    Get the complete database schema including tables and columns
    
    Returns:
        str: Formatted schema information
    """
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        schema_query = """
        SELECT 
            t.TABLE_SCHEMA,
            t.TABLE_NAME,
            c.COLUMN_NAME,
            c.DATA_TYPE,
            c.IS_NULLABLE,
            CASE 
                WHEN pk.COLUMN_NAME IS NOT NULL THEN 'PRIMARY KEY'
                ELSE ''
            END AS KEY_TYPE
        FROM INFORMATION_SCHEMA.TABLES t
        INNER JOIN INFORMATION_SCHEMA.COLUMNS c 
            ON t.TABLE_NAME = c.TABLE_NAME 
            AND t.TABLE_SCHEMA = c.TABLE_SCHEMA
        LEFT JOIN (
            SELECT ku.TABLE_SCHEMA, ku.TABLE_NAME, ku.COLUMN_NAME
            FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
            INNER JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE ku
                ON tc.CONSTRAINT_TYPE = 'PRIMARY KEY' 
                AND tc.CONSTRAINT_NAME = ku.CONSTRAINT_NAME
        ) pk 
            ON c.TABLE_NAME = pk.TABLE_NAME 
            AND c.TABLE_SCHEMA = pk.TABLE_SCHEMA 
            AND c.COLUMN_NAME = pk.COLUMN_NAME
        WHERE t.TABLE_TYPE = 'BASE TABLE'
        ORDER BY t.TABLE_SCHEMA, t.TABLE_NAME, c.ORDINAL_POSITION
        """
        
        cursor.execute(schema_query)
        rows = cursor.fetchall()
        
        schema_text = []
        current_table = None
        
        for row in rows:
            table_schema, table_name, column_name, data_type, is_nullable, key_type = row
            full_table_name = f"{table_schema}.{table_name}"
            
            if full_table_name != current_table:
                if current_table is not None:
                    schema_text.append("")
                schema_text.append(f"Table: {full_table_name}")
                current_table = full_table_name
            
            nullable = "NULL" if is_nullable == "YES" else "NOT NULL"
            key_info = f" ({key_type})" if key_type else ""
            schema_text.append(f"  - {column_name}: {data_type} {nullable}{key_info}")
        
        conn.close()
        
        if not schema_text:
            return "No tables found in the database."
        
        return "\n".join(schema_text)
        
    except Exception as e:
        return f"Error retrieving schema: {str(e)}"


def test_connection():
    """
    Test database connection (wrapper for validate_connection)
    
    Returns:
        tuple: (success: bool, message: str)
    """
    return validate_connection()