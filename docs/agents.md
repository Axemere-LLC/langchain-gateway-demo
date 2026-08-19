# Agents

## Table of Contents

- [Overview](#overview)
- [Agent Definitions](#agent-definitions)
- [Model Tier Rationale](#model-tier-rationale)
- [Attribution Labels](#attribution-labels)
- [Workload and Project Registration](#workload-and-project-registration)
- [Related Documents](#related-documents)

---

## Overview

Each agent is a LangChain [LCEL](glossary.md#lcel) chain built on
[`ChatAiGateway`](glossary.md#chatmvgc) — the Axemere LangChain integration class.
All five agents share one [`workload_id`](glossary.md#workload)
(`wl_research_report_demo`) as the call site for the whole pipeline. Cost and
usage are instead tracked at agent granularity via a distinct
[`project_id`](glossary.md#project-id) per agent, resolved by
`LCLGConfig.project_id_for(role)`.

Agents are implemented in `src/lclg/agents/`, one file per agent, each
exporting a `build_<name>_chain(cfg: LCLGConfig)` function that returns a
LangChain runnable.

The `ResearchAgent` uses LangChain tool calling with Tavily web search when
`TAVILY_API_KEY` is set; it falls back to the model's training knowledge
otherwise. The report annotates each finding with its source.

The `ComparatorAgent` always uses `ChatAiGateway` in explicit mode for all three
providers, regardless of `LCLG_MODE`. See
[gateway-integration.md — Gemini in Proxy Mode](gateway-integration.md#gemini-in-proxy-mode)
for the rationale.

---

## Agent Definitions

| Agent | File | Provider | Model | Project ID env var | Role |
|-------|------|----------|-------|---------------------|------|
| `PlannerAgent` | `planner.py` | OpenAI | `gpt-4o-mini` | `LCLG_PROJECT_ID_PLANNER` | Decompose topic into N sub-questions |
| `ResearchAgent` | `researcher.py` | Anthropic | `claude-haiku-4-5-20251001` | `LCLG_PROJECT_ID_RESEARCHER` | Gather facts per sub-question via Tavily web search (or model knowledge if no Tavily key) — runs N times in parallel |
| `AnalysisAgent` | `analyst.py` | Mistral | `mistral-large-latest` | `LCLG_PROJECT_ID_ANALYST` | Synthesize research findings into a coherent narrative |
| `ComparatorAgent` | `comparator.py` | OpenAI + Anthropic + Gemini | `gpt-4o` / `claude-sonnet-4-6` / `gemini-2.5-flash` | `LCLG_PROJECT_ID_COMPARATOR` | Fan out same prompt to three providers in parallel via `ChatAiGateway` explicit mode (always); capture response, latency, and cost |
| `ReportAgent` | `reporter.py` | Anthropic | `claude-sonnet-4-6` | `LCLG_PROJECT_ID_REPORTER` | Generate final structured HTML/Markdown report |

Every agent's calls carry the same `workload_id` (`wl_research_report_demo`);
each `Project ID env var` falls back to the shared `AXEMERE_PROJECT_ID` when
unset. See [Workload and Project Registration](#workload-and-project-registration).

---

## Model Tier Rationale

A deliberate goal of this demo is to show that different tasks warrant different
model tiers, and that the Axemere gateway manages credentials for all of them
from a single configuration.

```mermaid
flowchart LR
    subgraph Fast["Fast / Cheap tier"]
        P["PlannerAgent<br>gpt-4o-mini"]
        R["ResearchAgent<br>claude-haiku-4-5"]
    end

    subgraph Mid["Mid tier"]
        A["AnalysisAgent<br>mistral-large-latest"]
    end

    subgraph High["High capability tier"]
        C["ComparatorAgent<br>gpt-4o + sonnet + gemini"]
        Rep["ReportAgent<br>claude-sonnet-4-6"]
    end

    Fast -->|findings| Mid
    Mid -->|synthesis draft| High
```

| Tier | Agents | Why |
|------|--------|-----|
| Fast / Cheap | Planner, Researcher | High call volume (N parallel research calls); task complexity is low — decomposition and fact-gathering don't require frontier capability |
| Mid | Analyst | Synthesis requires reasoning across sources; Mistral Large demonstrates a third provider beyond OpenAI/Anthropic |
| High capability | Comparator, Reporter | Comparator intentionally uses top-tier models from three providers to make the comparison meaningful; Reporter needs quality output for the final artifact |

---

## Attribution Labels

Every agent call includes `attribution.labels` so pipeline runs can be filtered
and grouped in the Axemere console independently of `workload_id`.

```python
labels = {
    "agent": "researcher",   # agent role name
    "run_id": run_id,        # 14-char local-time timestamp, generated once per pipeline invocation
}
```

[`project_id`](glossary.md#project-id) is **not** a label — it is resolved
once per agent role by `LCLGConfig.project_id_for(role)`, from that role's
`LCLG_PROJECT_ID_<ROLE>` env var (falling back to `AXEMERE_PROJECT_ID`), and
flows through to every call that role makes. Labels are reserved for per-call
metadata that isn't already a first-class [attribution](glossary.md#attribution)
field.

The `run_id` label enables filtering all records from a single pipeline run in
the Axemere console (e.g. `label:run_id=20260818145233`). `run_id` is generated
once in `run_pipeline()` (`datetime.now().strftime("%Y%m%d%H%M%S")`) and set by
`_llm.py` automatically on every call so agent code doesn't need to pass it
explicitly. The same value also names the run's output directory
(`output/<run_id>/`) — see [docs/report-format.md](report-format.md).

### Teaching comment template for attribution decisions

```python
# [AXEMERE] attribution.labels — per-call metadata
# We use labels for agent name and pipeline run ID (run_id).
# run_id is a 14-char local-time timestamp added by _llm.py to every call in
# a pipeline run, enabling filtering all records from one run in the Axemere
# console; it also doubles as the run's output directory name.
# project_id is intentionally NOT a label — it is a first-class attribution
# field resolved per agent role via LCLGConfig.project_id_for(role).
# Alternatives:
#   A) Set default_project_id on the workload in the console — then the
#      calling code never needs to specify project_id at all.
#   B) One project for the whole demo — simpler, but collapses all agents'
#      spend into a single line item with no per-role cost breakdown.
# Docs: https://axemere.ai/docs/attribution
```

---

## Workload and Project Registration

In self-hosted mode, workloads and projects must be registered with the
gateway before use. In managed mode, both are created in the Axemere console.

**One workload** is shared by all five agents — it identifies "the
research-report pipeline" as a single call site:

```
wl_research_report_demo
```

This defaults to the `WORKLOAD` constant in `src/lclg/config.py`, but can be
overridden with the `AXEMERE_WORKLOAD_ID` environment variable.

**Five projects**, one per agent role, give each agent its own
cost/usage attribution and credential-scoping boundary:

| Project ID | Agent | Env var override |
|------------|-------|-------------------|
| `prj_research_planner` | PlannerAgent | `LCLG_PROJECT_ID_PLANNER` |
| `prj_research_researcher` | ResearchAgent | `LCLG_PROJECT_ID_RESEARCHER` |
| `prj_research_analyst` | AnalysisAgent | `LCLG_PROJECT_ID_ANALYST` |
| `prj_research_comparator` | ComparatorAgent | `LCLG_PROJECT_ID_COMPARATOR` |
| `prj_research_reporter` | ReportAgent | `LCLG_PROJECT_ID_REPORTER` |

Each falls back to the shared `AXEMERE_PROJECT_ID` when its env var is unset,
so the demo runs out-of-the-box with just one project — see
[docs/prerequisites.md](prerequisites.md) for console setup.

---

## Related Documents

- [docs/architecture.md](architecture.md) — pipeline overview and diagrams
- [docs/gateway-integration.md](gateway-integration.md) — how agents connect to the gateway
- [docs/glossary.md](glossary.md) — term definitions
