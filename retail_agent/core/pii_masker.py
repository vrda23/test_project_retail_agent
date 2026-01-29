"""PII Detection and Masking Module.

Ensures that sensitive customer information is never exposed in agent outputs.
Implements Requirement #2: Safety & PII Masking.
"""
import re
import pandas as pd
from typing import Set

# Known PII column patterns
PII_COLUMN_PATTERNS = {
    "first_name", "last_name", "firstname", "lastname", 
    "email", "email_address", "customer_email",
    "street_address", "address", "street", "home_address",
    "phone", "phone_number", "mobile", "telephone",
    "ssn", "social_security", "tax_id",
    "credit_card", "card_number", "cc_number"
}

# Regex patterns for PII detection in text
EMAIL_PATTERN = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
PHONE_PATTERN = re.compile(r'\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b')


def is_pii_column(column_name: str) -> bool:
    """Check if a column name indicates PII data."""
    col_lower = column_name.lower().strip()
    
    # Direct match
    if col_lower in PII_COLUMN_PATTERNS:
        return True
    
    # Partial match (e.g., "customer_first_name")
    for pattern in PII_COLUMN_PATTERNS:
        if pattern in col_lower:
            return True
    
    return False


def get_pii_columns(df: pd.DataFrame) -> Set[str]:
    """Identify PII columns in a DataFrame."""
    return {col for col in df.columns if is_pii_column(col)}


def mask_value(value: str, mask_type: str = "partial") -> str:
    """Mask a single PII value.
    
    Args:
        value: The value to mask
        mask_type: 'full' for complete masking, 'partial' for partial visibility
    
    Returns:
        Masked string
    """
    if pd.isna(value) or not value:
        return value
    
    value_str = str(value)
    
    if mask_type == "full":
        return "[REDACTED]"
    
    # Partial masking - show first and last characters
    if len(value_str) <= 4:
        return "*" * len(value_str)
    
    # For emails, mask the local part
    if "@" in value_str:
        local, domain = value_str.split("@", 1)
        if len(local) <= 2:
            return f"**@{domain}"
        return f"{local[0]}{'*' * (len(local) - 2)}{local[-1]}@{domain}"
    
    # For names and other text
    return f"{value_str[0]}{'*' * (len(value_str) - 2)}{value_str[-1]}"


def mask_dataframe(df: pd.DataFrame, mask_type: str = "partial") -> pd.DataFrame:
    """Mask all PII columns in a DataFrame.
    
    Args:
        df: Input DataFrame
        mask_type: 'full' or 'partial'
    
    Returns:
        DataFrame with PII columns masked
    """
    if df.empty:
        return df
    
    df_masked = df.copy()
    pii_columns = get_pii_columns(df)
    
    for col in pii_columns:
        df_masked[col] = df_masked[col].apply(lambda x: mask_value(x, mask_type))
    
    return df_masked


def mask_text(text: str) -> str:
    """Mask PII patterns found in free text (like reports).
    
    Useful for sanitizing generated reports or error messages.
    """
    if not text:
        return text
    
    # Mask email addresses
    text = EMAIL_PATTERN.sub("[EMAIL REDACTED]", text)
    
    # Mask phone numbers
    text = PHONE_PATTERN.sub("[PHONE REDACTED]", text)
    
    return text


def check_sql_for_pii_exposure(sql: str) -> dict:
    """Analyze SQL query for potential PII exposure.
    
    Returns a dict with:
        - has_pii: bool indicating if query selects PII columns
        - pii_columns: list of PII columns being selected
        - recommendation: suggested modification
    """
    sql_lower = sql.lower()
    
    # Find SELECT columns (simple parsing)
    found_pii = []
    for pattern in PII_COLUMN_PATTERNS:
        if pattern in sql_lower:
            found_pii.append(pattern)
    
    if found_pii:
        return {
            "has_pii": True,
            "pii_columns": found_pii,
            "recommendation": "PII columns detected. Results will be automatically masked."
        }
    
    return {
        "has_pii": False,
        "pii_columns": [],
        "recommendation": None
    }


# Convenience function for the agent
def sanitize_output(data: pd.DataFrame | str) -> pd.DataFrame | str:
    """Main entry point for sanitizing any agent output."""
    if isinstance(data, pd.DataFrame):
        return mask_dataframe(data)
    elif isinstance(data, str):
        return mask_text(data)
    return data
