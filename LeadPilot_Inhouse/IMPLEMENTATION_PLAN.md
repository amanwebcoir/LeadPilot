# Hybrid Zero-Cost Multi-Provider AI Architecture - Implementation Plan

---

## Phase Overview

**Goal**: Transform LeadPilot into a production-ready multi-provider AI system that:
- Routes to free local models (Ollama) first
- Cascades to free-tier cloud providers (Groq, OpenRouter, Gemini, Grok)
- Enforces zero-cost operation (`AI_ALLOW_PAID=false`, `MAX_DAILY_AI_SPEND_USD=0`)
- Tracks usage, quota, and provider health
- Recovers workflows from failures using LangGraph

**Timeline**: 5 phases, incremental rollout

---

## Phase 1: Foundation & Cost Guard

**Duration**: ~1-2 hours
**Deliverables**:
- Database migrations for quota tracking
- Cost guard layer (block paid models, track daily spend)
- Provider registry with pricing metadata
- Configuration validation

**Files Modified**:
- `backend/db.py` - Add migration for cost tracking tables
- `backend/ai_provider.py` - Add cost guard logic
- `.env` - Add `AI_ALLOW_PAID` and `MAX_DAILY_AI_SPEND_USD`

**Files Created**:
- `backend/ai_cost_guard.py` - Cost enforcement
- `backend/ai_models_extended.py` - Pricing metadata for providers

---

## Phase 2: Provider Adapters & Model Registry

**Duration**: ~2-3 hours
**Deliverables**:
- Adapters for: Ollama, Groq, OpenRouter, Gemini, Grok, HuggingFace
- Model registry with pricing, latency, capabilities
- Unified provider interface (OpenAI-compatible abstraction)
- Task-to-model routing logic

**Files Created**:
- `backend/providers/__init__.py`
- `backend/providers/base.py` - Abstract provider
- `backend/providers/ollama.py` - Ollama local models
- `backend/providers/groq.py` - Groq (enhanced)
- `backend/providers/openrouter.py` - OpenRouter
- `backend/providers/gemini.py` - Google Gemini
- `backend/providers/grok.py` - Grok (xAI)
- `backend/providers/huggingface.py` - Hugging Face

**Files Modified**:
- `backend/ai_provider.py` - Update to use adapters

---

## Phase 3: AI Router & Task-Based Model Selection

**Duration**: ~2 hours
**Deliverables**:
- Central router that selects best model for task
- Cost vs. speed tradeoffs
- Task classification engine
- Model selection rules (latency, accuracy, cost)

**Files Created**:
- `backend/ai_router.py` - Central routing logic
- `backend/ai_tasks.py` - Task definitions

**Files Modified**:
- `backend/ai_provider.py` - Integrate router

---

## Phase 4: Quota Manager & Provider Health

**Duration**: ~2 hours
**Deliverables**:
- Real-time quota tracking (tokens, requests, daily spend)
- Provider health checks (latency, success rate, uptime)
- Automatic failover logic
- Quota alerts and enforcement

**Files Created**:
- `backend/ai_quota_manager.py` - Token/spend tracking
- `backend/ai_health_manager.py` - Provider health monitoring

**Files Modified**:
- `backend/db.py` - Add quota tables
- `backend/ai_provider.py` - Integrate quota checks

---

## Phase 5: LangGraph Integration & Workflows

**Duration**: ~2-3 hours
**Deliverables**:
- LangGraph-based workflow definitions
- Checkpoint persistence in SQLite
- Conditional routing (success/failure branches)
- Resumable pipeline jobs

**Files Created**:
- `backend/workflows/base.py` - Workflow base classes
- `backend/workflows/enrich.py` - Enrichment workflow
- `backend/workflows/intelligence.py` - Intelligence workflow
- `backend/workflows/outreach.py` - Outreach workflow
- `backend/workflows/checkpoints.py` - Checkpoint logic

**Files Modified**:
- `backend/runner.py` - Use LangGraph workflows
- `backend/db.py` - Add checkpoint tables

---

## Phase 6: AI Manager Dashboard & Testing

**Duration**: ~2-3 hours
**Deliverables**:
- Settings page UI: provider health, usage stats, quota alerts
- Comprehensive test suite (mocked, no external API calls)
- Integration tests for all workflows
- Regression tests to verify existing functionality

**Files Created**:
- `tests/test_cost_guard.py` - Cost enforcement tests
- `tests/test_ai_router.py` - Router tests
- `tests/test_quota_manager.py` - Quota tracking tests
- `tests/test_health_manager.py` - Health monitoring tests
- `tests/test_langgraph_workflows.py` - Workflow tests
- `templates/ai_manager.html` - Settings dashboard

**Files Modified**:
- `app.py` - Add settings endpoints
- `backend/runner.py` - Workflow integration

---

## Implementation Sequence

1. **Audit** (Complete) - Document existing structure ✓
2. **Phase 1**: Cost Guard & Config
3. **Phase 2**: Provider Adapters & Registry
4. **Phase 3**: AI Router
5. **Phase 4**: Quota Manager & Health
6. **Phase 5**: LangGraph Integration
7. **Phase 6**: Dashboard & Testing
8. **Final**: Integration testing, documentation, deploy

---

## Key Principles

1. **Zero-Cost Enforcement**: All calls must be validated against cost guards before execution
2. **Fallback Chain**: Always maintain ordered priority (Ollama → Groq → OpenRouter → Gemini → Grok)
3. **No Paid Calls**: Environment variable `AI_ALLOW_PAID=false` is non-negotiable; fail fast if violated
4. **Persistent State**: All workflow state stored in SQLite for recovery
5. **Mocked Testing**: No external API calls in tests; all providers mocked
6. **Backward Compatibility**: Existing routes continue to work unchanged
7. **Incremental Rollout**: Each phase is independently testable and deployable

---

## Configuration Examples

### Local Development (Free-Tier Only)

```env
# Cost Guard
AI_ALLOW_PAID=false
MAX_DAILY_AI_SPEND_USD=0

# Ollama (Local)
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODELS=qwen3.5:2b,qwen3.5:4b-q4_K_M

# Groq (Free-Tier)
GROQ_API_KEYS=gsk_xxxx,gsk_yyyy
GROQ_MODELS=openai/gpt-oss-20b,openai/gpt-oss-120b

# OpenRouter (Free-Tier)
OPENROUTER_API_KEY=sk-or-xxxx
OPENROUTER_MODELS=openrouter/auto

# Gemini (Free-Tier)
GEMINI_API_KEY=AIzaxxxx
GEMINI_MODELS=gemini-3.5-flash-lite,gemini-3.8-flash

# Grok (Disabled by Default)
# GROK_API_KEY=
# GROK_MODELS=grok-4.7

# Hugging Face (Disabled by Default)
# HUGGINGFACE_API_KEY=hf_xxxx
# HUGGINGFACE_MODELS=...
```

---

## Database Schema Changes

### New Tables (Phase 1-5)

1. **`ai_cost_tracking`** - Daily/monthly spend per provider
2. **`ai_quota_limits`** - User-defined quota rules
3. **`ai_health_checks`** - Provider uptime/latency metrics
4. **`ai_workflow_checkpoints`** - LangGraph checkpoint persistence
5. **`ai_pricing_metadata`** - Model pricing & token costs

---

## Testing Strategy

**Unit Tests** (per module):
- Error handling, edge cases
- Mocked external API calls

**Integration Tests** (cross-module):
- Full workflow execution (lead → audit → email)
- Cost guard enforcement
- Quota manager limits
- Fallback chain behavior

**Regression Tests**:
- Existing routes continue to work
- Email sending not broken
- Database migrations work zero-downtime
- Previous test suite still passes

---

## Success Criteria

- ✓ All 6 providers (Ollama, Groq, OpenRouter, Gemini, Grok, HF) configurable
- ✓ Cost guard blocks paid models when `AI_ALLOW_PAID=false`
- ✓ Zero spent when `MAX_DAILY_AI_SPEND_USD=0`
- ✓ Quota tracking shows real usage
- ✓ Provider health monitored and displayed
- ✓ LangGraph workflows recoverable from checkpoints
- ✓ Existing tests pass + 50+ new tests added
- ✓ Settings dashboard shows all metrics
- ✓ No production data lost during migration

---

## Rollback Plan

Each phase includes:
- Database migrations (additive, reversible via DELETE)
- Code changes (can disable features via env vars)
- Tests (must pass before merge)

**Rollback**: Set `AI_ALLOW_PAID=false` + revert env vars to disable new providers. Existing Groq config still works.

---

## Notes

- All API keys stored encrypted in DB (re-use `backend/security.py` module)
- All external API calls mocked in tests (no real calls to Groq, Gemini, etc.)
- Database uses SQLite WAL mode for concurrency
- Worker threads use claim-based locking (claimed_at + claim_token)
- Workflow state persisted in JSON columns (lead_ids_json, completed_ids_json)
