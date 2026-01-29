"""Configuration module with persona management for non-developer updates."""
import os
import yaml
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel
from typing import Optional

load_dotenv()

# Paths
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = Path(__file__).parent / "data"
PERSONAS_FILE = DATA_DIR / "personas.yaml"
GOLDEN_BUCKET_FILE = DATA_DIR / "golden_bucket.yaml"

# API Keys
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = "gemini-3-flash-preview"  

# BigQuery settings
BQ_DATASET = "bigquery-public-data.thelook_ecommerce"
BQ_TABLES = ["orders", "order_items", "products", "users"]

# PII fields that must be masked in output
PII_FIELDS = {
    "users": ["first_name", "last_name", "email", "street_address"]
}


class PersonaConfig(BaseModel):
    """Agent persona configuration - editable by non-developers via YAML."""
    name: str = "Retail Analytics Assistant"
    tone: str = "professional"  # professional, casual, executive
    report_style: str = "detailed"  # detailed, concise, bullet_points
    greeting: str = "Hello! I'm your Retail Analytics Assistant."
    sign_off: str = "Let me know if you need any clarification."
    
    # Custom instructions that can be updated weekly
    custom_instructions: str = ""


def load_persona(persona_name: str = "default") -> PersonaConfig:
    """Load persona configuration from YAML file."""
    if not PERSONAS_FILE.exists():
        return PersonaConfig()
    
    with open(PERSONAS_FILE, "r") as f:
        personas = yaml.safe_load(f) or {}
    
    if persona_name in personas:
        return PersonaConfig(**personas[persona_name])
    return PersonaConfig()


def save_persona(persona: PersonaConfig, persona_name: str = "default") -> None:
    """Save persona configuration to YAML file (for non-developer updates)."""
    personas = {}
    if PERSONAS_FILE.exists():
        with open(PERSONAS_FILE, "r") as f:
            personas = yaml.safe_load(f) or {}
    
    personas[persona_name] = persona.model_dump()
    
    with open(PERSONAS_FILE, "w") as f:
        yaml.dump(personas, f, default_flow_style=False)
