"""Shared fixtures. The scenario and the surveillance month are deterministic and built once per test session."""

from __future__ import annotations

import pytest

from icp.scenario import Scenario, build_scenario
from icp.surveillance import detectors
from icp.surveillance.data import SurveillanceData
from icp.surveillance.simulate import simulate_month


@pytest.fixture(scope="session")
def scenario() -> Scenario:
    return build_scenario()


@pytest.fixture(scope="session")
def month(scenario: Scenario) -> SurveillanceData:
    return simulate_month(scenario)


@pytest.fixture(scope="session")
def detector_run(month: SurveillanceData) -> detectors.DetectorRun:
    return detectors.run(month)


@pytest.fixture(scope="session")
def shadow_report(scenario: Scenario):
    from icp.pretrade.shadow import Shadow

    return Shadow(scenario).run()
