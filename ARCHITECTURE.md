# Retail Data Agent - System Architecture

## High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph User["👤 User Layer"]
        CLI[CLI Interface]
        Manager[Store/Regional Manager]
    end

    subgraph Agent["🤖 Agent Layer (LangGraph)"]
        direction TB
        Router[Agent Router]
        LLM[Gemini 3 Flash<br/>LLM]
        Tools[Tool Executor]
        
        Router --> LLM
        LLM --> Tools
        Tools --> Router
    end

    subgraph Knowledge["📚 Knowledge Layer"]
        direction TB
        GoldenBucket[(Golden Bucket<br/>YAML Storage)]
        VectorStore[(ChromaDB<br/>Vector Store)]
        Embeddings[Google Embeddings<br/>text-embedding-004]
        HybridSearch[Hybrid Search<br/>Vector + Keyword]
        
        GoldenBucket --> Embeddings
        Embeddings --> VectorStore
        VectorStore --> HybridSearch
        GoldenBucket --> HybridSearch
    end

    subgraph Core["⚙️ Core Services"]
        direction TB
        BQClient[BigQuery Client]
        SQLValidator[SQL Validator<br/>& Self-Correction]
        PIIMasker[PII Masker]
        ErrorHandler[Error Handler<br/>Retry Logic]
    end

    subgraph Config["📝 Configuration"]
        Personas[Personas YAML<br/>Tone & Style]
        EnvVars[Environment<br/>Variables]
    end

    subgraph External["☁️ External Services"]
        BigQuery[(BigQuery<br/>thelook_ecommerce)]
        GeminiAPI[Google Gemini API]
    end

    Manager --> CLI
    CLI --> Router
    
    Router <--> HybridSearch
    Tools --> BQClient
    Tools --> SQLValidator
    
    BQClient --> ErrorHandler
    ErrorHandler --> BigQuery
    BQClient --> PIIMasker
    
    SQLValidator --> ErrorHandler
    
    LLM <--> GeminiAPI
    Embeddings <--> GeminiAPI
    
    Personas --> Router
    EnvVars --> BQClient
    EnvVars --> LLM

    classDef userStyle fill:#e1f5fe,stroke:#01579b
    classDef agentStyle fill:#f3e5f5,stroke:#4a148c
    classDef knowledgeStyle fill:#e8f5e9,stroke:#1b5e20
    classDef coreStyle fill:#fff3e0,stroke:#e65100
    classDef configStyle fill:#fce4ec,stroke:#880e4f
    classDef externalStyle fill:#f5f5f5,stroke:#616161

    class CLI,Manager userStyle
    class Router,LLM,Tools agentStyle
    class GoldenBucket,VectorStore,Embeddings,HybridSearch knowledgeStyle
    class BQClient,SQLValidator,PIIMasker,ErrorHandler coreStyle
    class Personas,EnvVars configStyle
    class BigQuery,GeminiAPI externalStyle
```

## Component Details

### 1. User Layer
| Component | Technology | Purpose |
|-----------|------------|---------|
| CLI Interface | Python (stdin/stdout) | Simple command-line chat interface |
| User Commands | `/persona`, `/reset`, `/help` | Control agent behavior |

### 2. Agent Layer (LangGraph)

```mermaid
stateDiagram-v2
    [*] --> AgentNode
    AgentNode --> ToolsNode: Has tool calls
    AgentNode --> [*]: No tool calls (final response)
    ToolsNode --> AgentNode: Tool results
    
    state AgentNode {
        [*] --> PrepareMessages
        PrepareMessages --> CallLLM
        CallLLM --> ParseResponse
    }
    
    state ToolsNode {
        [*] --> ExecuteTool
        ExecuteTool --> ValidateResult
        ValidateResult --> MaskPII
    }
```

| Component | Technology | Purpose |
|-----------|------------|---------|
| LangGraph | langgraph 0.2+ | Agent orchestration framework |
| Gemini Flash | gemini-3-flash-preview | LLM for reasoning and generation |
| Tool Binding | LangChain Tools | Connect LLM to executable tools |

### 3. Knowledge Layer (Hybrid RAG)

```mermaid
flowchart LR
    Query[User Query] --> VectorSearch[Vector Search<br/>ChromaDB]
    Query --> KeywordSearch[Keyword Search<br/>Jaccard Similarity]
    
    VectorSearch --> |0.7 weight| Combiner[Hybrid<br/>Combiner]
    KeywordSearch --> |0.3 weight| Combiner
    
    Combiner --> TopK[Top-K Results]
    TopK --> Context[Inject into<br/>LLM Context]
```

| Component | Technology | Purpose |
|-----------|------------|---------|
| Vector Store | ChromaDB (persistent) | Semantic similarity search |
| Embeddings | Google text-embedding-004 | Convert text to vectors |
| Hybrid Search | Custom (70/30 blend) | Combine vector + keyword scores |
| Golden Bucket | YAML file | Store historical Q→SQL→Report trios |

### 4. Core Services

```mermaid
flowchart TB
    subgraph SQLPipeline["SQL Execution Pipeline"]
        Validate[Validate Syntax]
        Execute[Execute Query]
        Retry[Retry with Fix]
        Mask[Mask PII]
        Format[Format Output]
        
        Validate -->|Valid| Execute
        Validate -->|Invalid| Error1[Return Error]
        Execute -->|Success| Mask
        Execute -->|Failure| Retry
        Retry -->|Fixed| Execute
        Retry -->|Max Retries| Error2[Return Error]
        Mask --> Format
    end
```

| Component | Purpose | Key Features |
|-----------|---------|--------------|
| **SQL Validator** | Pre-execution validation | Block write ops, check table refs |
| **Error Handler** | Graceful failure recovery | Parse errors, suggest fixes, retry |
| **PII Masker** | Privacy protection | Detect & mask names, emails, addresses |
| **BigQuery Client** | Database access | Execute queries, fetch schemas |

### 5. Configuration Layer

| Component | Format | Purpose |
|-----------|--------|---------|
| `personas.yaml` | YAML | Editable agent personas (tone, style) |
| `.env` | Environment | API keys, project settings |
| `golden_bucket.yaml` | YAML | Historical analyst knowledge |

## Data Flow

### Query Execution Flow

```mermaid
sequenceDiagram
    participant U as User
    participant CLI as CLI
    participant A as Agent
    participant RAG as Hybrid RAG
    participant V as Validator
    participant BQ as BigQuery
    participant PII as PII Masker
    
    U->>CLI: "Top customers by spending"
    CLI->>A: Forward query
    
    A->>RAG: Search similar analyses
    RAG-->>A: Return golden trios
    
    A->>A: Generate SQL (with context)
    A->>V: Validate SQL
    V-->>A: Validation OK
    
    A->>BQ: Execute query
    BQ-->>A: Raw results (with PII)
    
    A->>PII: Mask sensitive data
    PII-->>A: Masked results
    
    A->>A: Generate insights report
    A-->>CLI: Final response
    CLI-->>U: Display report
```

### Error Recovery Flow

```mermaid
sequenceDiagram
    participant A as Agent
    participant V as Validator
    participant BQ as BigQuery
    participant E as Error Handler
    
    A->>V: Validate SQL
    V-->>A: Valid
    
    A->>BQ: Execute query
    BQ-->>A: Error: Table not found
    
    A->>E: Handle error
    E->>E: Attempt auto-fix
    E-->>A: Corrected SQL
    
    A->>BQ: Retry with fixed SQL
    BQ-->>A: Success
```

## Technology Stack

| Layer | Technology | Reasoning |
|-------|------------|-----------|
| **LLM** | Gemini 3 Flash | Fast, cost-effective, good tool use |
| **Agent Framework** | LangGraph | Graph-based orchestration, state management |
| **Vector Store** | ChromaDB | Lightweight, embedded, persistent |
| **Embeddings** | Google text-embedding-004 | Native integration with Gemini |
| **Database** | BigQuery | Client's existing infrastructure |
| **CLI** | Python (simple I/O) | Assignment requirement, no UI points |

## Key Design Decisions

### 1. Hybrid RAG over Pure Vector Search
- **Why**: Small dataset (15 trios) + domain-specific terminology
- **How**: 70% vector + 30% keyword weighting
- **Benefit**: Better precision for retail-specific queries

### 2. Pre-Execution SQL Validation
- **Why**: Prevent errors before they reach BigQuery
- **How**: Block write operations, validate table references
- **Benefit**: Faster feedback, reduced API costs

### 3. Automatic PII Masking
- **Why**: Strict privacy requirements, users may request PII
- **How**: Column name detection + regex patterns
- **Benefit**: Safety by default, no user training needed

### 4. YAML-Based Persona Configuration
- **Why**: CEO wants weekly tone changes without deployments
- **How**: External YAML file, hot-reloadable
- **Benefit**: Non-developers can update agent personality

## Quality Assurance (Evaluation)

### Evaluation Architecture

```mermaid
flowchart TB
    subgraph TestSuite["Test Suite"]
        TestCases[(Test Cases<br/>12 scenarios)]
        Evaluator[SQL Evaluator]
        Scoring[Scoring Engine]
    end
    
    subgraph Agent["Agent Under Test"]
        RetailAgent[Retail Agent]
    end
    
    subgraph Output["Reports"]
        JSONReport[(JSON Report)]
        Console[Console Summary]
    end
    
    TestCases --> RetailAgent
    RetailAgent --> Evaluator
    Evaluator --> Scoring
    Scoring --> JSONReport
    Scoring --> Console
```

### Evaluation Strategy

| Check Type | What It Verifies | Example |
|------------|------------------|---------|
| Tables | Correct tables referenced | "customers" query uses `users` table |
| Columns | Required columns present | Revenue queries include `sale_price` |
| Aggregation | Correct function used | Top/best queries use `SUM` or `COUNT` |
| Ordering | Proper sort direction | "Top N" queries have `DESC` |
| Filtering | Date/status filters applied | "Last month" has date comparison |
| Grouping | GROUP BY when needed | "By category" queries group correctly |

### Future: LLM-as-Judge

For production, add a semantic verification layer where a second LLM evaluates if the generated SQL truly matches the user's intent.

---

## Future Enhancements (Production)

| Feature | Current (Prototype) | Production |
|---------|---------------------|------------|
| Vector Store | ChromaDB (local) | Pinecone / Vertex AI Vector Search |
| Caching | None | Redis for query result caching |
| Authentication | Simple login | OAuth2 / SSO integration |
| Logging | JSONL files | Cloud Logging + BigQuery sink |
| Monitoring | CLI metrics | Custom dashboards, alerting |
| Reports Library | JSON file | PostgreSQL + soft delete |
| QA Evaluation | Rule-based checks | LLM-as-Judge + human-in-loop |
