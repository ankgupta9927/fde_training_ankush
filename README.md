# Multi-Agent Code Assist System — Architectural Design & Step-by-Step Lab Guide

An enterprise-grade, multi-agent **Code Assist** platform built on Google Cloud using **ADK 2.0 (Agent Development Kit)**, **LangGraph**, **A2A (Agent2Agent Protocol)**, **MCP (Model Context Protocol)**, **BigQuery Vector Search**, **Vertex AI Search**, **Vertex AI Skill Registry**, **Salesforce Files REST/SOSL API**, **Vertex AI Memory Bank**, and **Gemini Enterprise**.

---

## Table of Contents

1. [Executive Summary & Use Case](#1-executive-summary--use-case)
2. [System Architecture & Design](#2-system-architecture--design)
   - [2.1 High-Level Multi-Runtime Topology](#21-high-level-multi-runtime-topology)
   - [2.2 ADK 2.0 Graph Workflow & State Propagation](#22-adk-20-graph-workflow--state-propagation)
   - [2.3 End-to-End Request & Identity Sequence](#23-end-to-end-request--identity-sequence)
   - [2.4 Component & Runtime Matrix](#24-component--runtime-matrix)
   - [2.5 Key Architectural Patterns & Engineering Decisions](#25-key-architectural-patterns--engineering-decisions)
3. [Repository Structure](#3-repository-structure)
4. [Step-by-Step Lab Instructions](#4-step-by-step-lab-instructions)
   - [Task 1: Environment Setup & Pre-Flight Verification](#task-1-environment-setup--pre-flight-verification)
   - [Task 2: Build & Deploy the GitHub Specialist Agent (`github-agent`)](#task-2-build--deploy-the-github-specialist-agent-github-agent)
   - [Task 3: Build & Deploy the Stack Exchange Specialist Agent (`stackexchange-agent`)](#task-3-build--deploy-the-stack-exchange-specialist-agent-stackexchange-agent)
   - [Task 4: Design, Build & Deploy the Bug Database Specialist Agent (`bq-agent`)](#task-4-design-build--deploy-the-bug-database-specialist-agent-bq-agent)
   - [Task 5: Publish Agent Skill & Build the Root Orchestrator (`code-assistant`)](#task-5-publish-agent-skill--build-the-root-orchestrator-code-assistant)
   - [Task 6: Deploy Root Orchestrator to Agent Runtime & Publish to Gemini Enterprise](#task-6-deploy-root-orchestrator-to-agent-runtime--publish-to-gemini-enterprise)
   - [Task 7: Build & Integrate the Salesforce Specialist Agent (`salesforce-agent`)](#task-7-build--integrate-the-salesforce-specialist-agent-salesforce-agent)
   - [Task 8: Add Long-Term Per-User Memory with Vertex AI Memory Bank](#task-8-add-long-term-per-user-memory-with-vertex-ai-memory-bank)
5. [Testing, Verification & Troubleshooting Runbook](#5-testing-verification--troubleshooting-runbook)

---

## 1. Executive Summary & Use Case

When a production error or incident occurs, engineers waste valuable time searching across disconnected silos:
- **Internal Bug Database (BigQuery)**: *"Have we seen this exact stack trace or symptom before, and how did we fix it?"*
- **Team Engineering Handbook (Vertex AI Search)**: *"What do our internal runbooks and coding standards mandate?"*
- **Official Google Developer Docs (Developer Knowledge MCP + Skill Registry)**: *"What is the authoritative Google Cloud / ADK / Firebase guidance?"*
- **Cross-Team Architecture Decision Records (Salesforce Files)**: *"Did another team or org-wide ADR establish a policy for this?"*
- **Source Control & Issues (GitHub MCP)**: *"Is there an open/closed issue or PR in our repos?"*
- **Community Q&A (Stack Exchange via LangGraph)**: *"How has the broader developer community solved this exception?"*

The **Code Assist** system solves this by orchestrating a deterministic **ADK 2.0 `Workflow` graph** (`code-assistant`) that:
1. Extracts a focused, noise-free search query (`clean_query`) from user text and uploaded log/screenshot artifacts (`query_extractor`).
2. Fans out **in parallel** across **four remote A2A specialist agents** (`github_agent`, `stackexchange_agent`, `salesforce_agent`, `bug_db_agent`) and **one in-process documentation specialist** (`manual_search_agent`).
3. Joins all parallel branches via a `JoinNode` (`merge`).
4. Synthesizes a single, source-attributed remediation (`code_assist_synthesizer`) that strictly prioritizes internal engineering truth (Bug DB, Engineering Handbook, Salesforce ADRs) and official Google docs over community sources.

---

## 2. System Architecture & Design

### 2.1 High-Level Multi-Runtime Topology

The platform demonstrates heterogeneous agent interoperability across three Google Cloud compute runtimes (**Vertex AI Agent Runtime**, **Cloud Run**, and **GKE Autopilot**), two agent frameworks (**Google ADK 2.0** and **LangGraph**), and three integration protocols (**A2A**, **MCP**, and native REST/SQL APIs).

```mermaid
flowchart TB
    User(["Engineer / End User"])
    GE["Gemini Enterprise UI<br/>(Discovery Engine App)"]

    subgraph AgentRuntime["Vertex AI Agent Runtime (Reasoning Engine)"]
        subgraph RootWorkflow["code-assistant (ADK 2.0 Workflow Graph)"]
            QE["1. query_extractor<br/>(LlmAgent + load_artifacts)"]
            MSA["2e. manual_search_agent<br/>(In-Process LlmAgent)"]
            JOIN(["3. JoinNode (merge)"])
            SYN["4. code_assist_synthesizer<br/>(LlmAgent)"]
        end

        GHA["2a. github-agent<br/>(ADK Agent + A2A Server)<br/>Auth: Google ADC OAuth"]
    end

    subgraph CloudRun["Google Cloud Run (Serverless HTTPS)"]
        SEA["2b. stackexchange-agent<br/>(LangGraph + a2a-sdk 1.x)<br/>Compat: A2A v1.0 + v0.3"]
        SFA["2c. salesforce-agent<br/>(ADK Agent + A2A Server)<br/>User-Scoped Memory"]
    end

    subgraph GKE["Google Kubernetes Engine (GKE Autopilot)"]
        BQA["2d. bq-agent<br/>(ADK Agent + A2A Server)<br/>External LoadBalancer :8080<br/>Workload Identity: bq-agent-app"]
    end

    subgraph DataAndTools["Knowledge Bases, MCP Servers & Memory Services"]
        VAIS[("Vertex AI Search<br/>code-manuals-datastore<br/>(Engineering Handbook)")]
        SR[("Vertex AI Skill Registry<br/>using-developer-knowledge-mcp")]
        DKMCP["Google Developer Knowledge<br/>Hosted MCP Server"]
        GHMCP["GitHub Copilot<br/>Hosted MCP Server<br/>(Read-Only PAT)"]
        SEAPI["Stack Exchange REST API<br/>(StackAPI)"]
        SFAPI["Salesforce Files API<br/>(2LO OAuth + SOSL Search<br/>+ .docx/.pdf Extractor)"]
        VAMB[("Vertex AI Memory Bank<br/>Per-User Long-Term Memory")]
        BQ[("BigQuery Vector Search<br/>code_assist_bugs.known_bugs<br/>text-embedding-004 (768-d)")]
    end

    User -->|"Reports incident / uploads log"| GE
    GE -->|"ADK / A2A Stream (with user_id)"| QE

    QE -->|"A2A + GoogleADCAuth"| GHA
    QE -->|"A2A (CleanQueryRemoteA2aAgent)"| SEA
    QE -->|"A2A + user_id metadata"| SFA
    QE -->|"A2A (HTTP JSON-RPC)"| BQA
    QE -->|"In-process state['clean_query']"| MSA

    GHA -->|"state['github_findings']"| JOIN
    SEA -->|"state['stackexchange_findings']"| JOIN
    SFA -->|"state['salesforce_findings']"| JOIN
    BQA -->|"state['bug_findings']"| JOIN
    MSA -->|"state['manual_findings']"| JOIN

    JOIN --> SYN
    SYN -->|"Source-cited resolution"| GE

    MSA --> VAIS
    MSA --> SR
    MSA --> DKMCP
    GHA --> GHMCP
    SEA --> SEAPI
    SFA --> SFAPI
    SFA <--> VAMB
    BQA --> BQ
```

---

### 2.2 ADK 2.0 Graph Workflow & State Propagation

Unlike a traditional conversational router that calls tools sequentially, `code-assistant` uses an **ADK 2.0 `Workflow` graph** (`google.adk.workflow.Workflow`) for predictable, low-latency parallel execution.

```mermaid
flowchart LR
    START((START)) --> QE["query_extractor<br/>output_key='clean_query'"]

    subgraph ParallelFanOut["Parallel Specialist Fan-Out"]
        direction TB
        N1["github_agent<br/>(RemoteA2aAgent)<br/>after_agent_callback -> state['github_findings']"]
        N2["stackexchange_agent<br/>(CleanQueryRemoteA2aAgent)<br/>after_agent_callback -> state['stackexchange_findings']"]
        N3["salesforce_agent<br/>(RemoteA2aAgent + user_id_meta_provider)<br/>after_agent_callback -> state['salesforce_findings']"]
        N4["bug_db_agent<br/>(RemoteA2aAgent)<br/>after_agent_callback -> state['bug_findings']"]
        N5["manual_search_agent<br/>(In-Process Agent)<br/>output_key='manual_findings'"]
    end

    QE --> N1 & N2 & N3 & N4 & N5
    N1 & N2 & N3 & N4 & N5 --> MERGE(["JoinNode('merge')"])
    MERGE --> SYN["code_assist_synthesizer<br/>Reads {bug_findings?}, {manual_findings?},<br/>{salesforce_findings?}, {github_findings?},<br/>{stackexchange_findings?}"]
```

---

### 2.3 End-to-End Request & Identity Sequence

```mermaid
sequenceDiagram
    autonumber
    actor User as Engineer (Gemini Enterprise)
    participant Root as code-assistant (Agent Runtime)
    participant GH as github-agent (Agent Runtime)
    participant SE as stackexchange-agent (Cloud Run)
    participant SF as salesforce-agent (Cloud Run)
    participant MB as Vertex AI Memory Bank
    participant BQ as bq-agent (GKE Autopilot)

    User->>Root: Report error + stack trace (ctx.user_id = engineer@corp)
    Note over Root: Node 1: query_extractor<br/>load_artifacts() -> distills state["clean_query"]

    par Parallel Fan-Out across 5 Specialists
        Root->>GH: A2A POST (Bearer: ADC OAuth Token)
        GH->>GH: GitHub Copilot MCP (search_repositories/issues)
        GH-->>Root: Findings -> state["github_findings"]
    and
        Root->>SE: A2A POST (CleanQueryRemoteA2aAgent: clean_query only)
        SE->>SE: LangGraph StateGraph (StackExchangeTool)
        SE-->>Root: Findings -> state["stackexchange_findings"]
    and
        Root->>SF: A2A POST + metadata: {"user_id": "engineer@corp"}
        Note over SF: _user_scoped_request_converter sets<br/>run_request.user_id = "engineer@corp"
        SF->>MB: PreloadMemoryTool (recall user's team/stack)
        SF->>SF: 2LO OAuth -> SOSL Search -> .docx/.pdf excerpt
        SF->>MB: after_agent_callback: add_session_to_memory()
        SF-->>Root: Findings -> state["salesforce_findings"]
    and
        Root->>BQ: A2A POST (GKE LoadBalancer :8080)
        BQ->>BQ: Embed query (text-embedding-004)<br/>BigQuery VECTOR_SEARCH (COSINE, top_k=3)
        BQ-->>Root: Findings -> state["bug_findings"]
    and
        Root->>Root: manual_search_agent:<br/>1. Vertex AI Search (Handbook)<br/>2. Skill Registry -> Developer Knowledge MCP
        Note over Root: Findings -> state["manual_findings"]
    end

    Note over Root: Node 3: JoinNode ("merge") waits for all 5 branches
    Note over Root: Node 4: code_assist_synthesizer<br/>Prioritizes Internal & Official Sources over Community
    Root-->>User: Unified, source-cited remediation
```

---

### 2.4 Component & Runtime Matrix

| Agent Directory | Agent Role | Framework & SDK | Model | Compute Target | Protocol / Surface | Auth & Identity Mechanism | External Tools / Backing Stores |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [`code-assistant/`](./code-assistant) | Root Orchestrator (`Workflow` Graph) | Google ADK 2.0 (`Workflow`, `Agent`, `JoinNode`) | `gemini-3.5-flash` | **Vertex AI Agent Runtime** (+ **Gemini Enterprise**) | ADK Native + A2A (`is_a2a: true`) | Reasoning Engine SA (`roles/aiplatform.user`, `roles/discoveryengine.viewer`) | `VertexAiSearchTool`, `SkillToolset` (`GCPSkillRegistry`), `McpToolset` (Developer Knowledge MCP), 4x `RemoteA2aAgent` |
| [`github-agent/`](./github-agent) | GitHub Repo, Issue & PR Specialist | Google ADK (`Agent`) | `gemini-3.5-flash` | **Vertex AI Agent Runtime** | A2A (`/api/a2a/app`) | Inbound: Google OAuth (`GoogleADCAuth`)<br/>Outbound: Bearer GitHub PAT | Hosted GitHub Copilot MCP (`https://api.githubcopilot.com/mcp/`) with read-only `tool_filter` |
| [`stackexchange-agent/`](./stackexchange-agent) | Community Error & Q&A Specialist | **LangGraph** (`StateGraph`) + **`a2a-sdk` 1.x** | Deterministic *(No LLM)* | **Cloud Run** *(or GKE Autopilot)* | A2A (`/.well-known/agent-card.json`, `/a2a/jsonrpc`) | Public unauthenticated HTTP/HTTPS | `StackExchangeTool` (`langchain-community` + `stackapi`) |
| [`bq-agent/`](./bq-agent) | Internal Bug Database Semantic Search | Google ADK (`Agent`) | `gemini-3.5-flash` | **GKE Autopilot** (External `LoadBalancer`) | A2A (`/a2a/app`) | GKE Workload Identity (`bq-agent-app` SA: `bigquery.jobUser`, `bigquery.dataViewer`) | Vertex AI Embeddings (`text-embedding-004`, 768-dim) + BigQuery `VECTOR_SEARCH` (`code_assist_bugs.known_bugs`) |
| [`salesforce-agent/`](./salesforce-agent) | Cross-Team ADRs & Engineering Policies | Google ADK (`Agent`) | `gemini-3.5-flash` | **Cloud Run** | A2A (`/a2a/app`) | Inbound: Public + `user_id` metadata<br/>Outbound: Salesforce 2LO (`client_credentials`) | Salesforce REST/SOSL Files API (`ContentVersion`), `pypdf`/`python-docx`, **Vertex AI Memory Bank** |

---

### 2.5 Key Architectural Patterns & Engineering Decisions

#### 1. Persisting `RemoteA2aAgent` Output Across a `JoinNode` (`capture_response_to_state`)
In ADK 2.0, an `LlmAgent` (such as `query_extractor` or `manual_search_agent`) supports `output_key="..."`, which automatically writes its final text into `session.state`. However, `RemoteA2aAgent` is a non-LLM agent class (`BaseAgent`) and **does not have an `output_key` parameter**, nor does `JoinNode` automatically aggregate its output into state variables.
- **Solution ([`code-assistant/app/callbacks.py`](./code-assistant/app/callbacks.py))**: We attach `after_agent_callback=capture_response_to_state("<state_key>")` to every `RemoteA2aAgent`. When the A2A sub-agent finishes, the callback scans `callback_context.session.events` in reverse for the last event authored by that agent and writes its text parts into `callback_context.state[state_key]`. The downstream `code_assist_synthesizer` then injects `{bug_findings?}`, `{salesforce_findings?}`, `{github_findings?}`, and `{stackexchange_findings?}` directly into its prompt template.

#### 2. Stripping Session Context Bloat for Deterministic Specialists (`CleanQueryRemoteA2aAgent`)
By default, ADK's `RemoteA2aAgent._construct_message_parts_from_session()` serializes the entire upstream conversation history (`For context: [query_extractor] said: ...`) into the outgoing A2A message. While LLM-backed sub-agents handle conversational framing gracefully, `stackexchange-agent` is a **deterministic LangGraph node** with no LLM—it passes the raw message string directly to the Stack Exchange keyword search API.
- **Solution ([`code-assistant/app/app_utils/clean_query_a2a.py`](./code-assistant/app/app_utils/clean_query_a2a.py))**: `CleanQueryRemoteA2aAgent` subclasses `RemoteA2aAgent` and overrides `_construct_message_parts_from_session` to send **only** `ctx.session.state.get("clean_query")`.

#### 3. Bridging A2A Protocol `1.x` Servers with `0.3.x` Clients (`stackexchange-agent`)
`google-adk` pins `a2a-sdk<0.4` (speaking A2A protocol `0.3`), whereas `stackexchange-agent` is built with the latest `a2a-sdk` `1.x`. In A2A `1.0`, the top-level `url` field on `AgentCard` was replaced by `supported_interfaces`, causing `0.3` clients to fail card validation (`ValidationError: url Field required`).
- **Solution ([`stackexchange-agent/app/server.py`](./stackexchange-agent/app/server.py))**:
  1. `build_agent_card()` advertises **both** `protocol_version="1.0"` and `protocol_version="0.3"` in `supported_interfaces`, which triggers `a2a-sdk` 1.x's serializer to emit the legacy top-level `url` and `preferredTransport` fields alongside `supportedInterfaces`.
  2. `create_jsonrpc_routes(..., enable_v0_3_compat=True)` enables the server-side compatibility layer to accept A2A `0.3` JSON-RPC `message/send` requests.

#### 4. Dynamic Skill Loading (`GCPSkillRegistry` + `SkillToolset`)
Rather than bloating `manual_search_agent`'s system prompt with intricate tool-chaining rules for Google's Developer Knowledge MCP server (`search_documents` -> deduplicate `parent` URIs -> `get_documents` -> out-of-corpus filtering), those instructions are packaged as a modular **Agent Skill** ([`code-assistant/app/skills/using-developer-knowledge-mcp/SKILL.md`](./code-assistant/app/skills/using-developer-knowledge-mcp/SKILL.md)) and published to the **Vertex AI Skill Registry**. At runtime, `manual_search_agent` dynamically discovers and loads the skill on demand via `search_skills` and `load_skill`.

#### 5. End-User Identity Propagation Across A2A for Long-Term Memory
When a user chats with `code-assistant` through Gemini Enterprise, `code-assistant` knows the user's identity (`ctx.user_id`), but when `code-assistant` calls `salesforce-agent` over A2A, a standard A2A call creates an ephemeral per-conversation user ID (`A2A_USER_<context_id>`). That would prevent **Vertex AI Memory Bank** from recalling memories across separate conversations!
- **Solution**:
  1. **Root side ([`code-assistant/app/app_utils/a2a.py`](./code-assistant/app/app_utils/a2a.py))**: `user_id_meta_provider(ctx, a2a_message)` attaches `{"user_id": ctx.user_id}` to the outgoing A2A request metadata on `salesforce_agent`.
  2. **Sub-agent side ([`salesforce-agent/app/app_utils/a2a.py`](./salesforce-agent/app/app_utils/a2a.py))**: `_user_scoped_request_converter` extracts `request.metadata["user_id"]` and sets `run_request.user_id = forwarded_user_id`, ensuring `PreloadMemoryTool()` and `add_session_to_memory()` read and write memories scoped to the actual human engineer across all sessions.

---

## 3. Repository Structure

```text
agents/
├── README.md                          # Master Architecture & Step-by-Step Lab Guide
├── .gitignore                         # Excludes .env secrets, .venv, and caches
│
├── code-assistant/                    # Root Orchestrator (ADK 2.0 Workflow Graph -> Agent Runtime)
│   ├── app/
│   │   ├── agent.py                   # Workflow graph: query_extractor -> 5 parallel nodes -> JoinNode -> synthesizer
│   │   ├── auth.py                    # GoogleADCAuth (httpx) & developer_knowledge_headers
│   │   ├── callbacks.py               # capture_response_to_state(state_key) for RemoteA2aAgent
│   │   ├── fast_api_app.py            # FastAPI & A2A server entrypoint
│   │   ├── app_utils/
│   │   │   ├── a2a.py                 # attach_a2a_routes & user_id_meta_provider
│   │   │   └── clean_query_a2a.py     # CleanQueryRemoteA2aAgent subclass
│   │   └── skills/
│   │       └── using-developer-knowledge-mcp/
│   │           └── SKILL.md           # Skill published to Vertex AI Skill Registry
│   ├── scripts/
│   │   └── publish_skill.py           # Idempotent script to publish SKILL.md to GCP Skill Registry
│   ├── tests/                         # Unit, integration, and eval test suites
│   ├── agents-cli-manifest.yaml       # Deployment target: agent_runtime (is_a2a: true)
│   └── .env.example                   # Environment template
│
├── github-agent/                      # GitHub Specialist (ADK + Hosted GitHub MCP -> Agent Runtime)
│   ├── app/
│   │   ├── agent.py                   # Agent + McpToolset (api.githubcopilot.com/mcp/)
│   │   └── fast_api_app.py            # FastAPI + A2A entrypoint
│   ├── tests/
│   ├── agents-cli-manifest.yaml       # Deployment target: agent_runtime (is_a2a: true)
│   └── .env.example
│
├── stackexchange-agent/               # Stack Exchange Specialist (LangGraph + a2a-sdk 1.x -> Cloud Run / GKE)
│   ├── app/
│   │   ├── agent.py                   # LangGraph StateGraph (START -> search -> END)
│   │   ├── agent_executor.py          # StackExchangeExecutor bridging A2A 1.x to LangGraph
│   │   └── server.py                  # Starlette app + dual 1.0/0.3 AgentCard + enable_v0_3_compat
│   ├── deployment/
│   │   ├── DEPLOY.md                  # GKE Autopilot & Cloud Run deployment runbook
│   │   └── k8s/deployment.yaml        # Kubernetes Deployment + LoadBalancer Service
│   ├── tests/
│   └── .env.example
│
├── bq-agent/                          # Bug Database Specialist (ADK + BigQuery Vector Search -> GKE)
│   ├── app/
│   │   ├── agent.py                   # bq_agent definition & grounded instructions
│   │   ├── tools.py                   # find_similar_bugs (text-embedding-004 + VECTOR_SEARCH)
│   │   └── fast_api_app.py            # FastAPI + A2A entrypoint
│   ├── deployment/terraform/          # Terraform templates
│   ├── tests/                         # Unit tests for embedding & VECTOR_SEARCH fallback
│   ├── agents-cli-manifest.yaml       # Deployment target: gke (is_a2a: true)
│   └── .env.example
│
└── salesforce-agent/                  # Salesforce Specialist (ADK + 2LO SOSL + Memory Bank -> Cloud Run)
    ├── app/
    │   ├── agent.py                   # salesforce_agent + PreloadMemoryTool + generate_memories_callback
    │   ├── salesforce_client.py       # 2LO client_credentials auth, SOSL search, .docx/.pdf text extraction
    │   ├── tools.py                   # search_salesforce tool with session token caching & 401 retry
    │   ├── fast_api_app.py            # FastAPI + A2A + shared session/memory service registry
    │   └── app_utils/
    │       ├── a2a.py                 # _user_scoped_request_converter for end-user memory scoping
    │       └── services.py            # VertexAiMemoryBankService integration
    ├── scripts/
    │   └── create_memory_bank.py      # Idempotent Vertex AI Memory Bank provisioning script
    ├── tests/
    ├── agents-cli-manifest.yaml       # Deployment target: cloud_run (is_a2a: true)
    └── .env.example
```

---

## 4. Step-by-Step Lab Instructions

### Task 1: Environment Setup & Pre-Flight Verification

1. **Set your core environment variables** in Cloud Shell / terminal:
   ```bash
   export PROJECT_ID=$(gcloud config get-value project)
   export REGION=us-central1
   export PROJECT_NUMBER=$(gcloud projects describe ${PROJECT_ID} --format='value(projectNumber)')
   export PATH="${HOME}/.local/bin:${PATH}"

   gcloud config set project ${PROJECT_ID}
   echo "Project ID: ${PROJECT_ID} | Project Number: ${PROJECT_NUMBER}"
   ```

2. **Verify Application Default Credentials (ADC)**:
   ```bash
   gcloud auth login
   gcloud auth application-default login
   ```

3. **Verify pre-provisioned lab resources**:
   - **BigQuery Dataset & Table**: `code_assist_bugs.known_bugs` (in `us-central1`) pre-populated with historical incidents and 768-dim `text-embedding-004` vectors.
   - **Vertex AI Search Datastore**: `code-manuals-datastore` (in `global`) containing the team's engineering handbook.
   - **GKE Cluster**: `gke-cluster` / Autopilot cluster in `us-central1`.

---

### Task 2: Build & Deploy the GitHub Specialist Agent (`github-agent`)

The **GitHub Specialist Agent** searches repositories, issues, and pull requests via the hosted **GitHub Copilot MCP Server** (`https://api.githubcopilot.com/mcp/`) and runs on **Vertex AI Agent Runtime**.

#### Step 2.1: Complete the `McpToolset` in `github-agent/app/agent.py`
Open [`github-agent/app/agent.py`](./github-agent/app/agent.py) and configure `github_mcp_toolset` with `StreamableHTTPConnectionParams`, passing the GitHub Personal Access Token (PAT) in the `Authorization` header and restricting exposed tools to `GITHUB_TOOL_FILTER` (`["search_repositories", "search_issues", "list_issues"]`):

```python
github_mcp_toolset = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url=GITHUB_MCP_URL,
        headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "X-MCP-Toolsets": "all",
            "X-MCP-Readonly": "true",
        },
    ),
    tool_filter=GITHUB_TOOL_FILTER,
)
```

#### Step 2.2: Configure `.env` and Run Unit Tests
```bash
cd ~/agents/github-agent

cat << EOF > .env
GOOGLE_CLOUD_PROJECT=${PROJECT_ID}
GOOGLE_CLOUD_LOCATION=global
GOOGLE_GENAI_USE_VERTEXAI=True
MODEL=gemini-3.5-flash
GITHUB_PERSONAL_ACCESS_TOKEN=<YOUR_GITHUB_PAT>
GITHUB_MCP_URL=https://api.githubcopilot.com/mcp/
EOF

uv run pytest tests/unit
```

#### Step 2.3: Deploy `github-agent` to Vertex AI Agent Runtime
```bash
cd ~/agents/github-agent
rm -rf .venv
agents-cli deploy --project ${PROJECT_ID} --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"
```

#### Step 2.4: Save `GITHUB_AGENT_URL` and Verify Over A2A
```bash
export GH_ENGINE_ID=$(python3 -c "import json; print(json.load(open('deployment_metadata.json'))['remote_agent_engine_id'])")
export GITHUB_AGENT_URL="https://us-central1-aiplatform.googleapis.com/reasoningEngines/v1/${GH_ENGINE_ID}/api/a2a/app/.well-known/agent-card.json"
echo "export GITHUB_AGENT_URL='${GITHUB_AGENT_URL}'" >> ~/.bashrc

# Verify the authenticated A2A agent card
curl -sS -H "Authorization: Bearer $(gcloud auth print-access-token)" "${GITHUB_AGENT_URL}" | python3 -m json.tool

# Test via agents-cli in A2A mode
agents-cli run --url "https://us-central1-aiplatform.googleapis.com/v1/${GH_ENGINE_ID}" --mode a2a \
  "What tools do you have for searching GitHub?"
```

---

### Task 3: Build & Deploy the Stack Exchange Specialist Agent (`stackexchange-agent`)

The **Stack Exchange Specialist Agent** is a deterministic **LangGraph** agent (`START -> search -> END`) wrapped with the official **`a2a-sdk` 1.x** server and configured with `0.3` backward compatibility so the ADK root agent can invoke it over A2A.

#### Step 3.1: Build the LangGraph `StateGraph` in `stackexchange-agent/app/agent.py`
In [`stackexchange-agent/app/agent.py`](./stackexchange-agent/app/agent.py), wire the `search` node into the `StateGraph`:

```python
graph = (
    StateGraph(State)
    .add_node("search", search)
    .add_edge(START, "search")
    .add_edge("search", END)
    .compile()
)
```

#### Step 3.2: Advertise Dual `1.0` and `0.3` Interfaces in `stackexchange-agent/app/server.py`
In [`stackexchange-agent/app/server.py`](./stackexchange-agent/app/server.py), populate `supported_interfaces` on `AgentCard` with both `1.0` and `0.3` `AgentInterface` entries so `a2a-sdk` 0.3 clients receive the top-level `url` field:

```python
        supported_interfaces=[
            AgentInterface(
                url=rpc_url,
                protocol_binding="JSONRPC",
                protocol_version="1.0",
            ),
            AgentInterface(
                url=rpc_url,
                protocol_binding="JSONRPC",
                protocol_version="0.3",
            ),
        ],
```

#### Step 3.3: Run Unit Tests
```bash
cd ~/agents/stackexchange-agent
uv run pytest tests/unit
```

#### Step 3.4: Build Container Image & Deploy to Cloud Run (or GKE)
```bash
cd ~/agents/stackexchange-agent
export REPO=agents
export IMAGE=${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/stackexchange-agent:latest

# Create Artifact Registry repository (if not already created)
gcloud artifacts repositories create ${REPO} \
  --repository-format=docker \
  --location=${REGION} \
  --project=${PROJECT_ID} || true

# Build and push container image via Cloud Build
gcloud builds submit --tag ${IMAGE} --region=${REGION} --project=${PROJECT_ID} .

# Deploy to Cloud Run
gcloud run deploy stackexchange-agent \
  --image ${IMAGE} \
  --region ${REGION} \
  --project ${PROJECT_ID} \
  --allow-unauthenticated \
  --port 8080

# Set PUBLIC_URL so the A2A AgentCard advertises its external HTTPS URL
export SE_SVC_URL=$(gcloud run services describe stackexchange-agent \
  --region ${REGION} --project ${PROJECT_ID} --format='value(status.url)')

gcloud run services update stackexchange-agent \
  --region ${REGION} --project ${PROJECT_ID} \
  --set-env-vars PUBLIC_URL=${SE_SVC_URL}

export STACKEXCHANGE_AGENT_URL="${SE_SVC_URL}/.well-known/agent-card.json"
echo "export STACKEXCHANGE_AGENT_URL='${STACKEXCHANGE_AGENT_URL}'" >> ~/.bashrc

# Verify the A2A card
curl -sS "${STACKEXCHANGE_AGENT_URL}" | python3 -m json.tool
```

---

### Task 4: Design, Build & Deploy the Bug Database Specialist Agent (`bq-agent`)

The **Bug Database Specialist Agent** (`bq-agent`) is scaffolded from scratch using `agents-cli`, deployed to **GKE Autopilot**, and performs semantic search over `code_assist_bugs.known_bugs` in BigQuery using `text-embedding-004` (768 dimensions) and `VECTOR_SEARCH`.

#### Step 4.1: Scaffold `bq-agent` with `agents-cli`
```bash
cd ~/agents
agents-cli scaffold create bq-agent \
  --template adk_python \
  --deployment-target gke \
  --region us-central1 \
  --a2a \
  --cicd-runner skip
```

#### Step 4.2: Implement `find_similar_bugs` in `bq-agent/app/tools.py`
Create [`bq-agent/app/tools.py`](./bq-agent/app/tools.py) to:
1. Embed the user's query with `text-embedding-004` in `us-central1` via `google.genai.Client(vertexai=True, project=project, location=location)`.
2. Execute a read-only parameterized BigQuery `VECTOR_SEARCH` query with `distance_type => 'COSINE'` and `top_k => 3`, ordered by `distance ASC`.
3. Return formatted results (`bug_id`, `title`, `cosine_distance`, `description`, `resolution`) and degrade gracefully without raising exceptions if embeddings or BigQuery are unavailable.

#### Step 4.3: Define `root_agent` in `bq-agent/app/agent.py`
Configure [`bq-agent/app/agent.py`](./bq-agent/app/agent.py) to read `MODEL` from the environment (`gemini-3.5-flash`), attach `tools=[find_similar_bugs]`, and enforce strict grounding (always cite `bug_id` and never fabricate incidents).

#### Step 4.4: Grant BigQuery IAM Roles to the GKE Workload Identity Service Account
```bash
gcloud projects add-iam-policy-binding ${PROJECT_ID} \
  --member="serviceAccount:bq-agent-app@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/bigquery.jobUser"

gcloud projects add-iam-policy-binding ${PROJECT_ID} \
  --member="serviceAccount:bq-agent-app@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/bigquery.dataViewer"
```

#### Step 4.5: Run Unit Tests & Deploy `bq-agent` to GKE
```bash
cd ~/agents/bq-agent
uv add google-cloud-bigquery
uv run pytest tests/unit

# Deploy to GKE (builds container, applies K8s manifests, waits for external LoadBalancer IP, and sets APP_URL)
rm -rf .venv
agents-cli deploy --project ${PROJECT_ID} --no-confirm-project
```

#### Step 4.6: Save `BQ_AGENT_URL` and Verify Semantic Search Over A2A
```bash
export BQ_LB_IP=$(kubectl get svc bq-agent -o jsonpath='{.status.loadBalancer.ingress[0].ip}')
export BQ_AGENT_URL="http://${BQ_LB_IP}:8080/a2a/app/.well-known/agent-card.json"
echo "export BQ_AGENT_URL='${BQ_AGENT_URL}'" >> ~/.bashrc

# Verify agent card
curl -sS "${BQ_AGENT_URL}" | python3 -m json.tool

# Test semantic bug search over A2A
agents-cli run --url "http://${BQ_LB_IP}:8080" --mode a2a \
  "Have we seen a memory leak in a background worker before?"
```

---

### Task 5: Publish Agent Skill & Build the Root Orchestrator (`code-assistant`)

Now we assemble the root **Code Assist** orchestrator (`code-assistant`) using an ADK 2.0 `Workflow` graph.

#### Step 5.1: Implement `publish_skill` and Publish `using-developer-knowledge-mcp` to Vertex AI Skill Registry
In [`code-assistant/scripts/publish_skill.py`](./code-assistant/scripts/publish_skill.py), use `vertexai.Client(project=project, location=location).skills.create(...)` with `CreateSkillConfig` to upload [`app/skills/using-developer-knowledge-mcp/SKILL.md`](./code-assistant/app/skills/using-developer-knowledge-mcp/SKILL.md) to the regional Vertex AI Skill Registry:

```bash
cd ~/agents/code-assistant
uv run python scripts/publish_skill.py \
  --project ${PROJECT_ID} \
  --location us-central1 \
  --skill-id using-developer-knowledge-mcp
```

#### Step 5.2: Implement State Callback (`app/callbacks.py`) and Auth Helpers (`app/auth.py`)
1. **[`code-assistant/app/callbacks.py`](./code-assistant/app/callbacks.py)**: Implement `capture_response_to_state(state_key)` so each `RemoteA2aAgent`'s final response is persisted into `callback_context.state[state_key]`.
2. **[`code-assistant/app/auth.py`](./code-assistant/app/auth.py)**:
   - Implement `GoogleADCAuth(httpx.Auth)` and `google_authed_client()` to attach Google OAuth2 access tokens when calling `github_agent` on Agent Runtime.
   - Implement `developer_knowledge_headers(project_id)` to attach `X-Goog-User-Project` and `Authorization: Bearer <ADC_TOKEN>` headers when calling the Developer Knowledge MCP server.

#### Step 5.3: Assemble the ADK 2.0 `Workflow` Graph in `code-assistant/app/agent.py`
In [`code-assistant/app/agent.py`](./code-assistant/app/agent.py), wire:
- Toolsets: `vais_tool` (`VertexAiSearchTool`), `developer_knowledge_mcp` (`McpToolset`), and `developer_knowledge_skill` (`SkillToolset(registry=GCPSkillRegistry(...))`).
- Remote A2A agents: `github_agent`, `stackexchange_agent` (`CleanQueryRemoteA2aAgent`), `salesforce_agent`, and `bug_db_agent`, each with `after_agent_callback=capture_response_to_state(...)`.
- Graph nodes: `query_extractor` (`output_key="clean_query"`), `manual_search_agent` (`output_key="manual_findings"`), `merge = JoinNode(name="merge")`, and `synthesizer` (`code_assist_synthesizer`).
- `Workflow` edges:
  ```python
  root_agent = Workflow(
      name="code_assist_agent",
      description=(
          "Researches an error across GitHub, Stack Exchange, Salesforce, and a bug "
          "database (all over A2A) plus code manuals in parallel, then blends a "
          "cited answer."
      ),
      edges=[
          (START, query_extractor),
          (
              query_extractor,
              [
                  github_agent,
                  stackexchange_agent,
                  salesforce_agent,
                  bug_db_agent,
                  manual_search_agent,
              ],
          ),
          (
              [
                  github_agent,
                  stackexchange_agent,
                  salesforce_agent,
                  bug_db_agent,
                  manual_search_agent,
              ],
              merge,
          ),
          (merge, synthesizer),
      ],
  )
  ```

#### Step 5.4: Configure `.env` and Run Unit Tests
```bash
cd ~/agents/code-assistant
cat << EOF > .env
GOOGLE_CLOUD_PROJECT=${PROJECT_ID}
GOOGLE_CLOUD_LOCATION=global
GOOGLE_GENAI_USE_VERTEXAI=True
MODEL=gemini-3.5-flash
DATASTORE_ID=code-manuals-datastore
DEVELOPER_KNOWLEDGE_MCP_URL=https://developerknowledge.googleapis.com/mcp
SKILL_REGISTRY_LOCATION=us-central1
GITHUB_AGENT_URL=${GITHUB_AGENT_URL}
STACKEXCHANGE_AGENT_URL=${STACKEXCHANGE_AGENT_URL}
SALESFORCE_AGENT_URL=added-in-task-7
BQ_AGENT_URL=${BQ_AGENT_URL}
EOF

uv run pytest tests/unit
```

---

### Task 6: Deploy Root Orchestrator to Agent Runtime & Publish to Gemini Enterprise

#### Step 6.1: Provision the Reasoning Engine Service Identity & Grant IAM Roles
The root agent runs as the **Vertex AI Reasoning Engine Service Agent** (`service-<PROJECT_NUMBER>@gcp-sa-aiplatform-re.iam.gserviceaccount.com`). It needs:
- `roles/aiplatform.user` to invoke Gemini models, query the Skill Registry, and invoke `github-agent` on Agent Runtime over A2A.
- `roles/discoveryengine.viewer` to search the engineering handbook in Vertex AI Search (`code-manuals-datastore`).

```bash
gcloud beta services identity create --service=aiplatform.googleapis.com --project=${PROJECT_ID}
sleep 5

gcloud projects add-iam-policy-binding ${PROJECT_ID} \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-aiplatform-re.iam.gserviceaccount.com" \
  --role="roles/aiplatform.user"

gcloud projects add-iam-policy-binding ${PROJECT_ID} \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-aiplatform-re.iam.gserviceaccount.com" \
  --role="roles/discoveryengine.viewer"
```

#### Step 6.2: Deploy `code-assistant` to Vertex AI Agent Runtime
```bash
cd ~/agents/code-assistant
rm -rf .venv
agents-cli deploy --project ${PROJECT_ID} --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"
```

#### Step 6.3: Publish `code-assistant` to Gemini Enterprise
Discover your Gemini Enterprise Engine ID and register the deployed agent:

```bash
# List Discovery Engine apps in global location
ENGINE_NAME=$(curl -sS -H "Authorization: Bearer $(gcloud auth print-access-token)" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/${PROJECT_NUMBER}/locations/global/collections/default_collection/engines" \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['engines'][0]['name'])")

echo "Gemini Enterprise Engine: ${ENGINE_NAME}"

cd ~/agents/code-assistant
agents-cli publish gemini-enterprise \
  --gemini-enterprise-app-id "${ENGINE_NAME}" \
  --display-name "Code Assist" \
  --description "Researches a production error across a bug database, the engineering handbook, Salesforce, GitHub, and Stack Exchange, and returns one cited fix."
```

---

### Task 7: Build & Integrate the Salesforce Specialist Agent (`salesforce-agent`)

Other engineering teams publish their **Architecture Decision Records (ADRs)** and org-wide engineering policies as `.docx` and `.pdf` documents in **Salesforce Files**. In this task, we complete `salesforce-agent`, deploy it to **Cloud Run**, and wire it into `code-assistant`.

#### Step 7.1: Upload ADR Corpus to Salesforce Files
1. Unzip `~/Salesforce_documents.zip` locally and upload the `.docx` ADR files into your Salesforce Developer Edition org via **App Launcher -> Files -> Upload Files**.
2. Ensure your External Client App / Connected App has the **Client Credentials (2LO)** flow enabled with a Run-As user that can read the uploaded files.

#### Step 7.2: Implement 2LO Authentication & SOSL Search in `salesforce-agent/app/salesforce_client.py`
In [`salesforce-agent/app/salesforce_client.py`](./salesforce-agent/app/salesforce_client.py):
1. **`authenticate()`**: POST `grant_type=client_credentials`, `client_id`, and `client_secret` to `https://{self.domain}/services/oauth2/token`.
2. **`search_files()`**: Execute a GET request to `{instance_url}/services/data/{self.api_version}/search` with `params={"q": _build_sosl(query)}` (`FIND {<escaped_query>} IN ALL FIELDS RETURNING ContentVersion(Id, Title, FileExtension, ContentDocumentId WHERE IsLatest = true LIMIT 25)`), then download `VersionData` for the top 5 hits and extract a ~1500-character snippet around the query term.

#### Step 7.3: Configure `.env`, Test & Deploy `salesforce-agent` to Cloud Run
```bash
cd ~/agents/salesforce-agent

cat << 'EOF' > .env
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
GOOGLE_CLOUD_LOCATION=global
GOOGLE_GENAI_USE_VERTEXAI=True
MODEL=gemini-3.5-flash
SALESFORCE_DOMAIN=your-org.develop.my.salesforce.com
SALESFORCE_CLIENT_ID=your_consumer_key
SALESFORCE_CLIENT_SECRET=your_consumer_secret
EOF

uv run pytest tests/unit

rm -rf .venv
agents-cli deploy --project ${PROJECT_ID} --region ${REGION} --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

# Allow public A2A invocation and set APP_URL so the A2A card advertises the real Cloud Run HTTPS URL
export SF_URL=$(gcloud run services describe salesforce-agent --region ${REGION} --format='value(status.url)')

gcloud run services add-iam-policy-binding salesforce-agent \
  --region=${REGION} --member=allUsers --role=roles/run.invoker

gcloud run services update salesforce-agent \
  --region ${REGION} --update-env-vars APP_URL=${SF_URL}

export SALESFORCE_AGENT_URL="${SF_URL}/a2a/app/.well-known/agent-card.json"
echo "export SALESFORCE_AGENT_URL='${SALESFORCE_AGENT_URL}'" >> ~/.bashrc

# Verify agent card and test ADR lookup over A2A
curl -sS "${SALESFORCE_AGENT_URL}" | python3 -m json.tool
agents-cli run --url "${SF_URL}" --mode a2a "ADR-007"
```

#### Step 7.4: Wire `SALESFORCE_AGENT_URL` into `code-assistant` and Redeploy
```bash
cd ~/agents/code-assistant
sed -i "s|^SALESFORCE_AGENT_URL=.*|SALESFORCE_AGENT_URL=${SALESFORCE_AGENT_URL}|" .env

rm -rf .venv
agents-cli deploy --project ${PROJECT_ID} --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"
```

---

### Task 8: Add Long-Term Per-User Memory with Vertex AI Memory Bank

In the final task, we give `salesforce-agent` **long-term memory across conversations** backed by **Vertex AI Memory Bank**, and forward the end-user's identity from `code-assistant` over A2A so memories are scoped per engineer rather than per conversation.

#### Step 8.1: Provision the Vertex AI Memory Bank (`scripts/create_memory_bank.py`)
In [`salesforce-agent/scripts/create_memory_bank.py`](./salesforce-agent/scripts/create_memory_bank.py), use `vertexai.Client(project=PROJECT, location=LOCATION).agent_engines.create(config={"display_name": DISPLAY_NAME})` to idempotently provision the regional Memory Bank in `us-central1`:

```bash
cd ~/agents/salesforce-agent
export GOOGLE_CLOUD_PROJECT=${PROJECT_ID}
export MEMORY_BANK_LOCATION=us-central1

MB_OUTPUT=$(uv run python scripts/create_memory_bank.py)
echo "${MB_OUTPUT}"
export MEMORY_BANK_ID=$(echo "${MB_OUTPUT}" | grep '^MEMORY_BANK_ID=' | cut -d= -f2)
```

#### Step 8.2: Enable `PreloadMemoryTool` & `generate_memories_callback` in `salesforce-agent`
In [`salesforce-agent/app/agent.py`](./salesforce-agent/app/agent.py):
1. Define the `after_agent_callback` that persists completed sessions into Vertex AI Memory Bank:
   ```python
   async def generate_memories_callback(callback_context: CallbackContext) -> None:
       await callback_context.add_session_to_memory()
   ```
2. Add `PreloadMemoryTool()` to `tools` and `generate_memories_callback` to `after_agent_callback`:
   ```python
   tools=[search_salesforce, PreloadMemoryTool()],
   after_agent_callback=generate_memories_callback,
   ```

#### Step 8.3: Forward End-User Identity Across A2A (`user_id_meta_provider` -> `_user_scoped_request_converter`)
1. **In [`code-assistant/app/app_utils/a2a.py`](./code-assistant/app/app_utils/a2a.py)**:
   ```python
   def user_id_meta_provider(ctx: InvocationContext, a2a_message) -> dict[str, Any]:
       """Forwards the real end-user id in A2A request metadata."""
       return {"user_id": ctx.user_id}
   ```
   Pass `a2a_request_meta_provider=user_id_meta_provider` on `salesforce_agent` in [`code-assistant/app/agent.py`](./code-assistant/app/agent.py).
2. **In [`salesforce-agent/app/app_utils/a2a.py`](./salesforce-agent/app/app_utils/a2a.py)**:
   ```python
   def _user_scoped_request_converter(
       request, part_converter=convert_a2a_part_to_genai_part
   ):
       run_request = convert_a2a_request_to_agent_run_request(
           request, part_converter
       )
       forwarded_user_id = (request.metadata or {}).get("user_id")
       if forwarded_user_id:
           run_request.user_id = forwarded_user_id
       return run_request
   ```

#### Step 8.4: Redeploy `salesforce-agent` and `code-assistant` & Verify Memory Recall
```bash
# Ensure the Cloud Run compute service account has Vertex AI User role for Memory Bank access
gcloud projects add-iam-policy-binding ${PROJECT_ID} \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role="roles/aiplatform.user"

# Append MEMORY_BANK_ID and MEMORY_BANK_LOCATION to salesforce-agent/.env and redeploy
cd ~/agents/salesforce-agent
sed -i '/^MEMORY_BANK_ID=/d; /^MEMORY_BANK_LOCATION=/d' .env
cat << EOF >> .env
MEMORY_BANK_ID=${MEMORY_BANK_ID}
MEMORY_BANK_LOCATION=us-central1
EOF

rm -rf .venv
agents-cli deploy --project ${PROJECT_ID} --region ${REGION} --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"

# Re-apply public invoker role and APP_URL on Cloud Run
export SF_URL=$(gcloud run services describe salesforce-agent --region ${REGION} --format='value(status.url)')
gcloud run services add-iam-policy-binding salesforce-agent \
  --region=${REGION} --member=allUsers --role=roles/run.invoker
gcloud run services update salesforce-agent \
  --region ${REGION} --update-env-vars APP_URL=${SF_URL}

# Redeploy code-assistant so it forwards user_id in A2A metadata
cd ~/agents/code-assistant
rm -rf .venv
agents-cli deploy --project ${PROJECT_ID} --no-confirm-project \
  --update-env-vars "$(grep -v '^#' .env | grep -v '^$' | grep -v '^GOOGLE_CLOUD_PROJECT' | paste -sd,)"
```

#### Step 8.5: Test Cross-Conversation Memory Recall
```bash
cd ~/agents/salesforce-agent

# Conversation 1: State a durable fact about your team and technology focus
agents-cli run --url "${SF_URL}" --mode a2a \
  "I'm on the Payments team and I only care about Spanner documents. Please search for any Spanner ADRs."

# Conversation 2 (new session, same user): Ask a question without repeating your team/stack
agents-cli run --url "${SF_URL}" --mode a2a \
  "What architecture decision records or documents are most relevant to my team?"
```

---

## 5. Testing, Verification & Troubleshooting Runbook

| Symptom / Error | Root Cause | Resolution |
| :--- | :--- | :--- |
| **`401 UNAUTHENTICATED` (`CREDENTIALS_MISSING`)** when curling `github-agent` or `code-assistant` card | Vertex AI Agent Runtime endpoints are always authenticated with Google OAuth2. | Pass `-H "Authorization: Bearer $(gcloud auth print-access-token)"` with `curl`, or use `agents-cli run --url <engine-url>` which attaches ADC automatically. In code, attach `httpx_client=google_authed_client()`. |
| **`403 PERMISSION_DENIED`** when `code-assistant` calls `github-agent` or Vertex AI Search | The Reasoning Engine Service Agent (`service-<PROJECT_NUMBER>@gcp-sa-aiplatform-re.iam.gserviceaccount.com`) lacks IAM permissions. | Grant `roles/aiplatform.user` and `roles/discoveryengine.viewer` to `service-${PROJECT_NUMBER}@gcp-sa-aiplatform-re.iam.gserviceaccount.com`. |
| **A2A client fails or hangs connecting to `salesforce-agent` or `bq-agent`** despite valid card URL | The agent card's internal `"url"` field defaults to `http://0.0.0.0:8000/a2a/app` if `APP_URL` is not set in the container environment. | On Cloud Run, run `gcloud run services update salesforce-agent --region us-central1 --update-env-vars APP_URL=${SF_URL}`. On GKE (`stackexchange-agent`), set `PUBLIC_URL=http://${EXTERNAL_IP}`. |
| **`ValidationError: url Field required`** when `code-assistant` resolves `stackexchange-agent` card | `google-adk` uses `a2a-sdk` `0.3.x`, which requires top-level `url` on `AgentCard`, whereas `a2a-sdk` `1.x` puts URLs in `supported_interfaces`. | Advertise **both** `protocol_version="1.0"` and `protocol_version="0.3"` in `supported_interfaces` and set `enable_v0_3_compat=True` in `create_jsonrpc_routes()`. |
| **Synthesizer receives empty findings from `RemoteA2aAgent` branches** | `RemoteA2aAgent` has no `output_key` and `JoinNode` does not copy non-LLM agent outputs into session state. | Attach `after_agent_callback=capture_response_to_state("<key>_findings")` to every `RemoteA2aAgent`. |
| **Salesforce SOSL search returns `[]` right after uploading `.docx` files** | Salesforce's full-text search index takes ~5–15 minutes to index newly uploaded `ContentVersion` files (or files were uploaded to a different org than `SALESFORCE_DOMAIN`). | Verify `SELECT COUNT() FROM ContentVersion` in the target org matching `SALESFORCE_DOMAIN`, and allow a few minutes for SOSL indexing. |
| **Memory Bank throws location error when `GOOGLE_CLOUD_LOCATION=global`** | Gemini 3.5 models use the `global` endpoint, whereas Vertex AI Memory Bank (`agent_engines`) requires a regional endpoint (`us-central1`). | Keep `GOOGLE_CLOUD_LOCATION=global` for the model and set `MEMORY_BANK_LOCATION=us-central1` for `VertexAiMemoryBankService`. |
