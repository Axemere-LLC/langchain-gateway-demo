"""Tests for LCLGConfig.gateway_for() — per-role project_id resolution."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from axemere.gateway import AiGatewayConfig

from lclg.config import WORKLOAD, LCLGConfig

_ROLE_ENV_VARS = [
    "LCLG_PROJECT_ID_PLANNER",
    "LCLG_PROJECT_ID_RESEARCHER",
    "LCLG_PROJECT_ID_ANALYST",
    "LCLG_PROJECT_ID_COMPARATOR",
    "LCLG_PROJECT_ID_REPORTER",
]


@pytest.fixture(autouse=True)
def _clean_role_env() -> Iterator[None]:
    saved = {var: os.environ.pop(var, None) for var in _ROLE_ENV_VARS}
    yield
    for var, value in saved.items():
        if value is not None:
            os.environ[var] = value
        else:
            os.environ.pop(var, None)


class TestGatewayFor:
    def test_falls_back_to_shared_project_id(self, cfg: LCLGConfig) -> None:
        role_gateway = cfg.gateway_for("planner")
        assert role_gateway.project_id == cfg.gateway.project_id

    def test_honors_explicit_workload_id_from_gateway_config(self, cfg: LCLGConfig) -> None:
        # cfg's gateway fixture sets workload_id="wl_lclg_test" (as if AXEMERE_WORKLOAD_ID
        # were set in the environment) — gateway_for() must not clobber it.
        role_gateway = cfg.gateway_for("researcher")
        assert role_gateway.workload_id == "wl_lclg_test"

    def test_falls_back_to_default_workload_id_when_unset(self) -> None:
        gateway = AiGatewayConfig(
            gateway_url="http://localhost:7080",
            gateway_token=None,
            workload_id=None,
            project_id="prj_test",
            customer_id="",
            account_id="",
        )
        cfg = LCLGConfig(gateway=gateway, mode="explicit-selfhosted")
        role_gateway = cfg.gateway_for("researcher")
        assert role_gateway.workload_id == WORKLOAD

    def test_role_env_var_overrides_shared_project_id(self, cfg: LCLGConfig) -> None:
        os.environ["LCLG_PROJECT_ID_ANALYST"] = "prj_research_analyst"
        role_gateway = cfg.gateway_for("analyst")
        assert role_gateway.project_id == "prj_research_analyst"

    def test_override_does_not_leak_to_other_roles(self, cfg: LCLGConfig) -> None:
        os.environ["LCLG_PROJECT_ID_COMPARATOR"] = "prj_research_comparator"
        assert cfg.gateway_for("reporter").project_id == cfg.gateway.project_id

    def test_does_not_mutate_shared_gateway_config(self, cfg: LCLGConfig) -> None:
        os.environ["LCLG_PROJECT_ID_PLANNER"] = "prj_research_planner"
        cfg.gateway_for("planner")
        assert cfg.gateway.project_id != "prj_research_planner"

    def test_returns_new_ai_gateway_config_instance(self, cfg: LCLGConfig) -> None:
        role_gateway = cfg.gateway_for("planner")
        assert isinstance(role_gateway, AiGatewayConfig)
        assert role_gateway is not cfg.gateway
