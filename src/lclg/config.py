"""LCLG configuration: wraps AiGatewayConfig with pipeline-specific settings."""

from __future__ import annotations

import dataclasses
import os
from dataclasses import dataclass

from axemere.gateway import AiGatewayConfig

# [AXEMERE] Workload vs project attribution
# One workload_id identifies "the research-report pipeline" as a call site — it
# is shared by every agent. Cost/usage attribution instead varies per agent role
# via a distinct project_id per role: projects are both the billing/attribution
# boundary and the credential-scoping boundary on the managed gateway, so each
# agent's calls can be billed and credentialed independently.
#
# The Python SDK has no per-call project_id override on ChatAiGateway or
# AiGatewayClient.execute() (unlike the TypeScript SDK's ExecuteParams) — passing
# project_id as a stray kwarg would silently leak into the provider request body
# instead of attribution. gateway_for() works around this by building a per-role
# copy of the shared AiGatewayConfig via dataclasses.replace() before each agent's
# ChatAiGateway is constructed.
#
# Alternatives:
#   A) One workload per role (this demo's previous design) — filterable by role
#      in the console, but conflates "who is calling" with "what should this
#      cost against," and requires N workload registrations instead of one.
#   B) One project for the whole demo — simplest, but all five agents' spend
#      collapses into a single line item with no per-role cost breakdown.
# Docs: https://axemere.ai/docs/guides/configuration/workloads
WORKLOAD = "wl_research_report_demo"

_ROLE_PROJECT_ENV = {
    "planner": "LCLG_PROJECT_ID_PLANNER",
    "researcher": "LCLG_PROJECT_ID_RESEARCHER",
    "analyst": "LCLG_PROJECT_ID_ANALYST",
    "comparator": "LCLG_PROJECT_ID_COMPARATOR",
    "reporter": "LCLG_PROJECT_ID_REPORTER",
}

VALID_MODES = frozenset(
    ["explicit-managed", "explicit-selfhosted", "proxy-managed", "proxy-selfhosted"]
)


@dataclass
class LCLGConfig:
    """Runtime configuration for the LCLG pipeline."""

    gateway: AiGatewayConfig
    mode: str = "explicit-managed"
    max_sub_questions: int = 4
    output_dir: str = "./output"
    tavily_api_key: str | None = None
    # Set by run_pipeline() so every gateway call carries a run_id label,
    # making it easy to filter all records belonging to one pipeline run.
    run_id: str | None = None

    # Optional admin token for the self-hosted / Docker gateway.
    # When set, the pipeline fetches full gateway metering (tokens, cost, provider)
    # for streaming agents (analyst, reporter) where llm_output=None.
    # For managed gateway runs, leave unset — the token is not available to users.
    admin_token: str | None = None

    def __post_init__(self) -> None:
        if self.mode not in VALID_MODES:
            raise ValueError(
                f"Invalid LCLG_MODE {self.mode!r}. Valid values: {sorted(VALID_MODES)}"
            )

    @classmethod
    def from_env(cls) -> LCLGConfig:
        """Load configuration from environment variables / .env file."""
        # AiGatewayConfig.from_env() reads all AXEMERE_* variables.
        # load_dotenv() should be called by the caller (e.g. __main__.py) before this.
        gateway = AiGatewayConfig.from_env()

        mode = os.environ.get("LCLG_MODE", "explicit-managed")
        max_sq = int(os.environ.get("LCLG_MAX_SUB_QUESTIONS", "4"))
        output_dir = os.environ.get("LCLG_OUTPUT_DIR", "./output")
        tavily_key = os.environ.get("TAVILY_API_KEY") or None
        admin_token = os.environ.get("MVGC_ADMIN_TOKEN") or None

        return cls(
            gateway=gateway,
            mode=mode,
            max_sub_questions=max(1, min(max_sq, 10)),
            output_dir=output_dir,
            tavily_api_key=tavily_key,
            admin_token=admin_token,
        )

    def gateway_for(self, role: str) -> AiGatewayConfig:
        """Return a per-role copy of self.gateway with workload_id and project_id set.

        role's project_id comes from its LCLG_PROJECT_ID_* env var, falling back to
        the shared AXEMERE_PROJECT_ID (self.gateway.project_id) when unset — see the
        [AXEMERE] Workload vs project attribution comment above.
        """
        env_var = _ROLE_PROJECT_ENV[role]
        project_id = os.environ.get(env_var) or self.gateway.project_id
        # self.gateway.workload_id is already populated from AXEMERE_WORKLOAD_ID by
        # AiGatewayConfig.from_env() when that var is set — only fall back to the
        # WORKLOAD default here, don't clobber an explicit env override.
        workload_id = self.gateway.workload_id or WORKLOAD
        return dataclasses.replace(self.gateway, workload_id=workload_id, project_id=project_id)

    @property
    def is_managed(self) -> bool:
        """True for modes that use the Axemere managed cloud gateway."""
        return self.mode.endswith("-managed")

    @property
    def is_explicit(self) -> bool:
        """True for modes that use ChatAiGateway (POST /v1/actions:execute)."""
        return self.mode.startswith("explicit-")

    @property
    def is_proxy(self) -> bool:
        """True for modes that route native LangChain providers through the gateway proxy."""
        return self.mode.startswith("proxy-")
