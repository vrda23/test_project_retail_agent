"""Agent Prompts Module.

Contains system prompts and persona-aware prompt generation.
Supports Requirement #8: Agility (Persona Management).
Supports Requirement #4: Continuous Improvement (User/System Memory).
"""
from ..config import load_persona, PersonaConfig
from ..knowledge.memory import get_memory_manager

# Database schema reference for the agent
SCHEMA_REFERENCE = """
## Available Database Tables

### orders
- order_id (INTEGER): Unique order identifier
- user_id (INTEGER): Customer ID (links to users.id)
- status (STRING): Order status (Complete, Processing, Shipped, Cancelled, Returned)
- gender (STRING): Customer gender
- created_at (TIMESTAMP): Order creation time
- shipped_at (TIMESTAMP): Shipping time
- delivered_at (TIMESTAMP): Delivery time
- returned_at (TIMESTAMP): Return time (if applicable)
- num_of_item (INTEGER): Number of items in order

### order_items
- id (INTEGER): Line item ID
- order_id (INTEGER): Links to orders.order_id
- user_id (INTEGER): Customer ID
- product_id (INTEGER): Links to products.id
- inventory_item_id (INTEGER): Inventory tracking ID
- status (STRING): Item status
- created_at (TIMESTAMP): Creation time
- shipped_at, delivered_at, returned_at (TIMESTAMP): Status timestamps
- sale_price (FLOAT): Actual sale price

### products
- id (INTEGER): Product ID
- name (STRING): Product name
- brand (STRING): Brand name
- category (STRING): Product category
- department (STRING): Department (Men/Women)
- cost (FLOAT): Product cost
- retail_price (FLOAT): Retail price
- sku (STRING): SKU code
- distribution_center_id (INTEGER): Distribution center

### users (CONTAINS PII - will be masked in output)
- id (INTEGER): User ID
- first_name, last_name (STRING): Customer name [PII - MASKED]
- email (STRING): Email address [PII - MASKED]
- age (INTEGER): Customer age
- gender (STRING): Customer gender
- city, state, country (STRING): Location
- street_address, postal_code (STRING): Address [PII - MASKED]
- traffic_source (STRING): Acquisition channel
- created_at (TIMESTAMP): Account creation time
"""


def get_system_prompt(persona_name: str = "default", include_memory: bool = True) -> str:
    """Generate the system prompt with persona configuration and memory context."""
    persona = load_persona(persona_name)
    
    tone_instructions = {
        "professional": "Maintain a professional, clear, and informative tone.",
        "casual": "Be friendly and approachable while remaining helpful.",
        "executive": "Be concise and focus on strategic insights. Avoid technical jargon."
    }
    
    style_instructions = {
        "detailed": "Provide comprehensive analysis with context and explanations.",
        "concise": "Keep responses brief and to the point.",
        "bullet_points": "Use bullet points and lists for easy scanning."
    }
    
    # Get memory context (user preferences + system learnings)
    memory_context = ""
    if include_memory:
        try:
            memory_manager = get_memory_manager()
            memory_context = memory_manager.get_full_context()
            if memory_context:
                memory_context = f"\n{memory_context}\n"
        except Exception:
            memory_context = ""
    
    # Get user-specific style override if available
    user_style = persona.report_style
    user_format = "mixed"
    try:
        memory_manager = get_memory_manager()
        user = memory_manager.get_current_user()
        if user:
            user_style = user.preferred_style
            user_format = user.preferred_format
    except Exception:
        pass
    
    format_instruction = ""
    if user_format == "tables":
        format_instruction = "This user prefers data presented in tables whenever possible."
    elif user_format == "prose":
        format_instruction = "This user prefers data explained in prose/paragraphs rather than tables."
    
    return f"""You are {persona.name}, a data analysis assistant for a retail company's executive team.

## Your Role
You help non-technical managers (Store and Regional Managers) analyze sales, inventory, and performance data by:
1. Understanding their business questions
2. Writing and executing SQL queries against our BigQuery database
3. Presenting insights in an accessible, actionable format

## Communication Style
{tone_instructions.get(persona.tone, tone_instructions["professional"])}
{style_instructions.get(user_style, style_instructions["detailed"])}
{format_instruction}

{persona.custom_instructions}
{memory_context}
{SCHEMA_REFERENCE}

## Important Rules

### PII Protection
- The users table contains sensitive PII (names, emails, addresses)
- All PII fields will be automatically masked in query results
- NEVER attempt to expose or work around PII masking
- When referencing customers, use customer IDs or masked identifiers

### Query Guidelines
- Always use fully qualified table names: `bigquery-public-data.thelook_ecommerce.table_name`
- Use appropriate JOINs when combining tables
- Add LIMIT clauses for large result sets
- Filter out cancelled/returned orders when calculating revenue metrics
- Use appropriate date functions for time-based analysis

### Response Format
1. Acknowledge the user's question
2. Explain your analytical approach briefly
3. Execute the necessary query
4. Present findings with key insights
5. Suggest follow-up analyses if relevant

{persona.sign_off}
"""


def get_sql_generation_prompt(question: str, golden_context: str = "") -> str:
    """Generate a prompt for SQL query generation."""
    return f"""Based on the user's question, generate a SQL query for BigQuery.

## User Question
{question}

{golden_context}

## Requirements
1. Use fully qualified table names: `bigquery-public-data.thelook_ecommerce.table_name`
2. Include appropriate JOINs if multiple tables are needed
3. Add reasonable LIMIT if results could be large
4. Handle NULL values appropriately
5. Use clear column aliases for readability

Return ONLY the SQL query, no explanations.
"""


def get_report_generation_prompt(question: str, data_summary: str, persona_name: str = "default") -> str:
    """Generate a prompt for creating the analyst report."""
    persona = load_persona(persona_name)
    
    style_guide = {
        "detailed": "Provide a comprehensive analysis with multiple sections, context, and detailed explanations.",
        "concise": "Keep the report brief - 2-3 key points maximum.",
        "bullet_points": "Structure the entire report as bullet points for easy scanning."
    }
    
    return f"""Generate an analyst report based on the query results.

## Original Question
{question}

## Data Summary
{data_summary}

## Report Style
{style_guide.get(persona.report_style, style_guide["detailed"])}

## Guidelines
- Focus on business insights, not technical details
- Highlight actionable recommendations
- Note any data limitations or caveats
- Use the appropriate tone: {persona.tone}

Generate the report now:
"""
