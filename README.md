# Retail Data Analysis Agent

An AI-powered data analysis assistant for retail executives, built with LangGraph and Google Gemini.

## 🎯 Features

### Implemented Requirements

1. **Hybrid Intelligence** - Uses a "Golden Knowledge Bucket" (RAG) containing historical Question → SQL → Report trios to guide analysis
2. **Safety & PII Masking** ✅ - Automatically masks customer names, emails, and addresses in all outputs
3. **Resilience & Graceful Error Handling** ✅ - SQL validation, error detection, and self-correction attempts
4. **Persona Management** - Non-developers can update agent tone/style via YAML configuration
5. **Continuous Improvement** - User-level preferences + System-level learning from interactions
6. **High-Stakes Oversight** - GDPR-compliant report deletion with confirmation flow and audit trail
7. **Logging & Metrics** - Comprehensive session tracking and structured JSONL logging
8. **Quality Assurance** - Automated evaluation suite to verify SQL intent matching

### Core Capabilities

- Natural language to SQL query generation
- Automatic PII detection and masking
- SQL syntax validation and error handling
- Multiple persona configurations (professional, executive, casual)
- Context-aware responses using historical analyst knowledge

## 📁 Project Structure

```
retail_agent/
├── main.py                    # CLI entry point
├── config.py                  # Configuration & persona management
├── agent/
│   ├── graph.py               # LangGraph agent definition
│   ├── tools.py               # Agent tools (SQL execution, schema lookup)
│   └── prompts.py             # System prompts and persona templates
├── core/
│   ├── bq_client.py           # BigQuery client with error handling
│   ├── pii_masker.py          # PII detection and masking
│   └── sql_validator.py       # SQL validation and self-correction
├── knowledge/
│   └── golden_bucket.py       # Historical analysis retrieval (RAG)
└── data/
    ├── personas.yaml          # Editable persona configurations
    └── golden_bucket.yaml     # Historical Question → SQL → Report trios
```

## 🚀 Setup Instructions

### Prerequisites

- Python 3.10+
- Google Cloud account with BigQuery access
- Gemini API key

### 1. Clone and Install Dependencies

```bash
git clone <repository-url>
cd retail-agent

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure API Keys

Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

### 3. Authenticate with Google Cloud

```bash
# Authenticate for BigQuery access
gcloud auth application-default login

# Set your project (for quota/billing)
gcloud config set project your-project-id
gcloud auth application-default set-quota-project your-project-id

# Enable BigQuery API
gcloud services enable bigquery.googleapis.com
```

### 4. Run the Agent

```bash
python -m retail_agent.main
```

## 💬 Usage

### CLI Commands

| Command | Description |
|---------|-------------|
| (your question) | Ask any data analysis question |
| `/persona [name]` | Switch persona: `default`, `executive`, `casual` |
| `/config` | View current persona configuration |
| `/config edit` | Interactive persona editor |
| `/config tone [value]` | Set tone: `professional`, `casual`, `executive` |
| `/config style [value]` | Set style: `detailed`, `concise`, `bullet_points` |
| `/config instruct` | Set custom instructions (multi-line) |
| `/reset` | Clear conversation history |
| `/schema [table]` | View table schema |
| `/help` | Show available commands |
| `/quit` | Exit the application |

### Example Questions

```
"Who are our top 10 customers by spending?"
"What's the monthly revenue trend for the past year?"
"Which product categories have the highest return rates?"
"Show me order status distribution"
"What products are frequently bought together?"
```

## 🛡️ Security Features

### PII Masking

The agent automatically masks sensitive customer data:

| Field | Masked Output |
|-------|---------------|
| Names | `M*****e B****r` |
| Emails | `j***e@example.com` |
| Addresses | `[REDACTED]` |

PII fields are detected in:
- Query results (DataFrame columns)
- Generated reports (regex patterns)

### Read-Only Database

- Only SELECT queries are allowed
- DELETE, UPDATE, INSERT operations are blocked at validation layer

## 📊 Database Schema

The agent queries the `bigquery-public-data.thelook_ecommerce` dataset:

| Table | Description |
|-------|-------------|
| `orders` | Customer order records with status and timestamps |
| `order_items` | Individual line items with sale prices |
| `products` | Product catalog with categories and pricing |
| `users` | Customer demographics (PII masked) |

## 🔧 Persona Configuration

Non-developers can update the agent's tone in two ways:

### Option 1: CLI Commands (No file editing required)

```
/config                     # View current settings
/config tone executive      # Change tone
/config style bullet_points # Change report style  
/config instruct            # Set custom instructions (multi-line)
/config edit                # Full interactive editor
```

### Option 2: Edit YAML file directly

Edit `retail_agent/data/personas.yaml`:

```yaml
executive:
  name: "Executive Insights Advisor"
  tone: "executive"
  report_style: "concise"
  greeting: "Good day. Ready for strategic insights."
  custom_instructions: "Focus on KPIs. Avoid technical jargon."
```

### Custom Instructions Examples

The CEO can set weekly instructions like:
- `"This week, emphasize cost savings and efficiency metrics"`
- `"Focus on customer retention data for board meeting"`
- `"Keep all reports under 5 bullet points"`

## 🏗️ Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed diagrams and component descriptions.

### High-Level Overview

```
┌─────────────────────────────────────────────────────────────┐
│                         CLI Interface                        │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    LangGraph Agent                           │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │   Gemini    │  │   Tools     │  │  Hybrid RAG         │  │
│  │    LLM      │◄─┤  - SQL Exec │◄─┤  ChromaDB + Keyword │  │
│  └─────────────┘  │  - Schema   │  └─────────────────────┘  │
│                   └─────────────┘                            │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      Core Services                           │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │ SQL         │  │ PII         │  │ BigQuery            │  │
│  │ Validator   │  │ Masker      │  │ Client              │  │
│  └─────────────┘  └─────────────┘  └─────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│              BigQuery: thelook_ecommerce                     │
│        (orders, order_items, products, users)                │
└─────────────────────────────────────────────────────────────┘
```

## 🧠 Continuous Improvement (Learning Loop)

The agent learns and adapts from interactions:

### User-Level Memory
Each user gets personalized preferences:

```
/login manager_alice          # Login as a user
/whoami                       # View your profile
/prefer style bullet_points   # Set style preference
/prefer format tables         # Set format preference
```

Preferences are:
- **Persisted** across sessions in `data/user_preferences.json`
- **Applied automatically** to the agent's responses
- **Tracked** (common topics, query count)

### System-Level Memory
The agent extracts learnings from all interactions:

```
/memory                       # View system learnings
/memory update                # Force memory update
```

**How it works:**
1. Every 5 interactions, the agent runs an LLM call
2. Extracts common question patterns and successful approaches
3. Stores a summary in `data/system_memory.json`
4. This context is injected into future prompts

### Example User Flow
```
You: /login manager_bob
[Logged in as: manager_bob]
[Preferences: style=detailed, format=tables]

You: /prefer format bullet_points
[Preference saved: format = bullet_points]

You: what are the top products?
Agent: (response now uses bullet points instead of tables)
```

---

## 📊 Logging & Metrics

The agent tracks comprehensive metrics for monitoring and debugging:

### Session Statistics
```
/metrics              # View current session stats
```
```
SESSION METRICS [abc123]
==================================================
Started: 2026-01-29T00:30:00
Persona: default

QUERY STATISTICS:
  Total Queries:     15
  Successful:        14 (93.3%)
  Failed:            1
  SQL Retries:       2
  Empty Results:     1

PERFORMANCE:
  Avg Latency:       2340ms
  Max Latency:       5200ms
  Min Latency:       890ms

QUALITY:
  Avg RAG Score:     0.72
  Total Rows:        1,523

COST ESTIMATE:
  Est. Tokens Used:  12,500
```

### Structured Logging
- All queries logged to `data/logs/session_*.jsonl`
- JSON Lines format for easy parsing
- Correlation IDs for request tracing

### Export for Analysis
```
/metrics export       # Export to JSON file for deep dive
/metrics reset        # Reset session counters
```

---

## 🛡️ High-Stakes Oversight (GDPR Compliance)

The agent automatically saves all reports and supports GDPR-compliant deletion with a strict confirmation flow:

### Viewing Reports
```
/reports              # List recent reports
/reports search John  # Find reports mentioning "John"
/reports view abc123  # View specific report
```

### Destructive Operations (Require Confirmation)
```
You: /reports delete "John Smith"

!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
  WARNING: DESTRUCTIVE OPERATION
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!

Found 3 report(s) matching 'John Smith':

  [a1b2c3] 2026-01-28 | Top customers by spending...
  [d4e5f6] 2026-01-27 | Customer analysis for...

!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
  TO CONFIRM DELETION, type:
  /reports confirm DELETE-x7y8z9

  TO CANCEL, type:
  /reports cancel
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!

You: /reports confirm DELETE-x7y8z9
[SUCCESS] Deleted 3 report(s) matching 'John Smith'
[This action has been logged to the audit trail.]
```

### Audit Trail
All deletions are logged to `data/deletion_audit_log.json` for compliance:
```
/reports audit        # View deletion history
```

## ✅ Quality Assurance

The agent includes an automated evaluation suite to verify SQL generation quality before deployment.

### Running Evaluations

```bash
# Quick evaluation (5 test cases)
python run_evaluation.py --quick

# Full evaluation (12 test cases)
python run_evaluation.py

# From within the CLI
/eval          # Quick evaluation
/eval full     # Full evaluation
```

### What It Tests

The evaluation suite verifies that generated SQL:
- References the **correct tables** for the question type
- Uses appropriate **aggregations** (SUM, COUNT, AVG)
- Applies correct **filters** (date ranges, status, etc.)
- Includes proper **ordering** and **limits**
- Groups data correctly when needed

### Test Categories

| Category | Examples |
|----------|----------|
| Customer Analysis | Top customers, demographics, segmentation |
| Revenue Analysis | Monthly trends, totals, comparisons |
| Product Analysis | Best sellers, category performance |
| Order Analysis | Status distribution, cancellation rates |
| Complex Queries | Multi-table joins, date extraction |

### Sample Output

```
============================================================
RUNNING EVALUATION SUITE
============================================================
Test cases: 12

[1/12] qa_001: Who are the top 5 customers by total spending...
    ✓ PASS (score: 100%)
[2/12] qa_002: How many customers do we have in each country...
    ✓ PASS (score: 100%)
...

============================================================
EVALUATION COMPLETE
============================================================
Passed: 10/12 (83.3%)
Overall Score: 87.5%

By Category:
  customer_analysis: 3/3 (100%)
  revenue: 2/2 (100%)
  product: 2/3 (67%)
  orders: 2/2 (100%)
  complex: 1/2 (50%)
============================================================
```

### Evaluation Reports

Reports are saved to `retail_agent/data/eval_report_*.json` with:
- Per-test results and scores
- SQL snippets that were evaluated
- Specific checks that passed/failed
- Category-level breakdowns

### Future Enhancement: LLM-as-Judge

For production deployments, an additional "LLM-as-Judge" layer can be added:
- Uses a second LLM to semantically verify if the SQL matches user intent
- Scores relevance, completeness, and correctness
- Provides natural language explanations for failures
- More robust than rule-based checking for edge cases

---

## 📝 License

MIT License
