"""BigQuery Client for executing SQL queries.

Enhanced version with error handling and PII masking integration.
"""
import logging
from typing import Optional, List, Dict, Any
import pandas as pd
from google.cloud import bigquery

from .pii_masker import mask_dataframe, check_sql_for_pii_exposure
from .sql_validator import (
    validate_sql_syntax, 
    SQLErrorHandler, 
    validate_result,
    DATASET,
    VALID_TABLES
)

logger = logging.getLogger(__name__)


class BigQueryRunner:
    """A lean BigQuery client with built-in safety and error handling."""
    
    def __init__(self, project_id: Optional[str] = None) -> None:
        """Initialize BigQuery client.
        
        Args:
            project_id: Google Cloud project ID. If None, uses default credentials.
        """
        logger.info("Initializing BigQuery client")
        try:
            self.client = bigquery.Client(project=project_id)
            self.dataset_id = DATASET
            self.error_handler = SQLErrorHandler(max_retries=2)
            logger.info(f"BigQuery client initialized for dataset: {self.dataset_id}")
        except Exception as e:
            logger.error(f"Failed to initialize BigQuery client: {str(e)}")
            raise
    
    def execute_query(
        self, 
        sql_query: str, 
        mask_pii: bool = True,
        validate: bool = True
    ) -> Dict[str, Any]:
        """Execute a SQL query with validation, error handling, and PII masking.
        
        Args:
            sql_query: The SQL query to execute.
            mask_pii: Whether to mask PII in results (default True).
            validate: Whether to validate SQL before execution.
            
        Returns:
            Dict containing:
                - success: bool
                - data: DataFrame (if successful)
                - error: error message (if failed)
                - pii_warning: PII detection info
                - row_count: number of rows returned
        """
        self.error_handler.reset()
        
        # Pre-execution validation
        if validate:
            validation = validate_sql_syntax(sql_query)
            if not validation.is_valid:
                logger.warning(f"SQL validation failed: {validation.error_message}")
                return {
                    "success": False,
                    "data": None,
                    "error": validation.error_message,
                    "error_type": validation.error_type
                }
        
        # Check for PII exposure
        pii_check = check_sql_for_pii_exposure(sql_query)
        
        # Execute with retry logic
        current_sql = sql_query
        while True:
            try:
                logger.info(f"Executing BigQuery query")
                query_job = self.client.query(current_sql)
                df = query_job.result().to_dataframe()
                
                # Validate results
                result_validation = validate_result(df, "")
                
                # Mask PII if needed
                if mask_pii and not df.empty:
                    df = mask_dataframe(df)
                
                logger.info(f"Query completed successfully, returned {len(df)} rows")
                
                return {
                    "success": True,
                    "data": df,
                    "row_count": len(df),
                    "pii_warning": pii_check if pii_check["has_pii"] else None,
                    "validation": result_validation
                }
                
            except Exception as e:
                logger.error(f"BigQuery execution failed: {str(e)}")
                
                # Handle error with potential retry
                error_result = self.error_handler.handle_error(current_sql, e)
                
                if error_result["should_retry"] and error_result["corrected_sql"]:
                    logger.info(f"Retrying with corrected SQL")
                    current_sql = error_result["corrected_sql"]
                    continue
                
                return {
                    "success": False,
                    "data": None,
                    "error": error_result["user_message"],
                    "internal_error": error_result["internal_log"]
                }
    
    def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """Get schema information for a specific table.
        
        Args:
            table_name: Name of the table (orders, order_items, products, users).
            
        Returns:
            List of dictionaries containing column information.
        """
        if table_name not in VALID_TABLES:
            raise ValueError(f"Invalid table name. Valid tables: {VALID_TABLES}")
        
        try:
            table_ref = f"{self.dataset_id}.{table_name}"
            table = self.client.get_table(table_ref)
            schema_info = []
            for field in table.schema:
                schema_info.append({
                    "name": field.name,
                    "type": field.field_type,
                    "mode": field.mode,
                    "description": field.description or ""
                })
            logger.info(f"Retrieved schema for table {table_name}")
            return schema_info
        except Exception as e:
            logger.error(f"Failed to get schema for table {table_name}: {str(e)}")
            raise
    
    def get_all_schemas(self) -> Dict[str, List[Dict[str, Any]]]:
        """Get schema for all available tables."""
        schemas = {}
        for table in VALID_TABLES:
            try:
                schemas[table] = self.get_table_schema(table)
            except Exception as e:
                logger.error(f"Failed to get schema for {table}: {e}")
                schemas[table] = []
        return schemas
    
    def test_connection(self) -> bool:
        """Test the BigQuery connection."""
        try:
            result = self.execute_query(
                "SELECT 1 as test FROM `bigquery-public-data.thelook_ecommerce.orders` LIMIT 1",
                mask_pii=False,
                validate=False
            )
            return result["success"]
        except Exception:
            return False
