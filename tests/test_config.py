"""Tests for LCLGConfig.project_id_for() and LCLGConfig.workload_id."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from axemere.gateway import AiGatewayConfig

from lclg.config import LCLGConfig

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


class TestProjectIdFor:
    def test_falls_back_to_shared_project_id(self, cfg: LCLGConfig) -> None:
        assert cfg.project_id_for("planner") == cfg.gateway.project_id

    def test_role_env_var_overrides_shared_project_id(self, cfg: LCLGConfig) -> None:
        os.environ["LCLG_PROJECT_ID_ANALYST"] = "prj_research_analyst"
        assert cfg.project_id_for("analyst") == "prj_research_analyst"

    def test_override_does_not_leak_to_other_roles(self, cfg: LCLGConfig) -> None:
        os.environ["LCLG_PROJECT_ID_COMPARATOR"] = "prj_research_comparator"
        assert cfg.project_id_for("reporter") == cfg.gateway.project_id

    def test_does_not_mutate_shared_gateway_config(self, cfg: LCLGConfig) -> None:
        os.environ["LCLG_PROJECT_ID_PLANNER"] = "prj_research_planner"
        cfg.project_id_for("planner")
        assert cfg.gateway.project_id != "prj_research_planner"


class TestWorkloadId:
    def _cfg(self, workload_id: str | None) -> LCLGConfig:
        gateway = AiGatewayConfig(
            gateway_url="http://localhost:7080",
            gateway_token=None,
            workload_id=workload_id,
            project_id="prj_test",
            customer_id="",
            account_id="",
        )
        return LCLGConfig(gateway=gateway, mode="explicit-selfhosted")

    def test_falls_back_to_workload_constant_when_env_unset(self) -> None:
        cfg = self._cfg(workload_id=None)
        assert cfg.workload_id == "wl_research_report_demo"

    def test_axemere_workload_id_env_overrides_constant(self) -> None:
        cfg = self._cfg(workload_id="wl_custom_from_env")
        assert cfg.workload_id == "wl_custom_from_env"
