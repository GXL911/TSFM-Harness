"""Guard the intentionally small first-read package facades."""

from __future__ import annotations

import tsfm_lab.benchmark as benchmark
import tsfm_lab.evaluation as evaluation
import tsfm_lab.execution as execution


def test_benchmark_public_surface_is_intentionally_small():
    assert set(benchmark.__all__) == {
        "AcceptancePolicy",
        "AcceptanceReport",
        "BenchmarkCaseSpec",
        "BenchmarkSpec",
        "ComparisonSet",
        "ExperimentEvidence",
        "ExperimentPlan",
        "ExperimentSpec",
        "FileBenchmarkStore",
        "SystemUnderTestSpec",
        "build_comparison_set",
        "evaluate_acceptance",
        "execute_plan_cell",
        "materialize_experiment_plan",
        "resolve_experiment_evidence",
    }
    assert "ExperimentCell" not in benchmark.__all__
    assert "CellResolution" not in benchmark.__all__
    assert "ComparisonMember" not in benchmark.__all__


def test_evaluation_public_surface_is_intentionally_small():
    assert set(evaluation.__all__) == {
        "EvaluationEvidence",
        "EvaluationPlan",
        "EvaluationRequest",
        "EvaluationTarget",
        "FileEvaluationStore",
        "MetricSpec",
        "build_evaluation_evidence",
        "build_evaluation_request",
        "default_evaluation_plan",
        "evaluate_request",
    }
    assert "MetricRecord" not in evaluation.__all__
    assert "AggregateRecord" not in evaluation.__all__
    assert "split_single_holdout" not in evaluation.__all__
    assert "forecast_result_artifact_bytes" not in evaluation.__all__


def test_execution_public_surface_is_intentionally_small():
    assert set(execution.__all__) == {
        "CancellationToken",
        "ExecutionContext",
        "ExecutionCoordinator",
        "ExecutionError",
        "ExecutionProvider",
        "ExecutionResult",
        "InProcessProvider",
        "PythonSubprocessProvider",
    }
    assert "ProviderDescriptor" not in execution.__all__
    assert "ProviderKind" not in execution.__all__
    assert "ExecutionTimeoutError" not in execution.__all__
