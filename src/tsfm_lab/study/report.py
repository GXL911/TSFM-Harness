"""Render study summaries without performing scoring or analysis."""

from __future__ import annotations

from tsfm_lab.study.analysis import summarize as summarize


def render_markdown(config, summary):
    counts = summary["status_counts"]
    lines = [
        f"# {config['name']}",
        "",
        config.get("description", ""),
        "",
        f"Planned cells: **{summary['expected_cells']}**. Status counts: `{counts}`.",
        "",
        "Required metric and execution completeness is checked per model run in report.json. This automatic completeness check is separate from project acceptance review.",
        "",
        "## Scores",
        "",
        "Micro pools sufficient statistics; macro averages window scores. Sources stay separate. Missing or undefined metrics keep their denominators.",
        "",
        "| Source / case | Model | Windows | Point source | Metric | Micro | Window macro |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for group in summary["groups"]:
        for metric in group["metrics"]:

            def value(mode):
                raw = metric[mode]
                return f"{raw['value']:.6f}" if raw else "N/A"

            lines.append(
                f"| {group['source_id']} / {group['case_id']} | {group['model_key']} | {metric['computed_windows']}/{metric['expected_windows']} | {', '.join(group['point_kinds']) or 'N/A'} | {metric['spec']['name']} | {value('micro')} | {value('macro')} |"
            )
    lines += [
        "",
        "## Paired comparisons",
        "",
        "Differences are right minus left. Negative values favor the right side. All planned pairs, including failures, are retained in report.json.",
        "",
        "| Comparison | Metric | Pairs | Mean window difference | Right wins / ties / losses |",
        "| --- | --- | --- | --- | --- |",
    ]
    for comparison in summary["comparisons"]:
        for diff in comparison["differences"]:
            mean = diff["mean_window_difference"]
            value = f"{mean:+.6f}" if mean is not None else "N/A"
            lines.append(
                f"| {comparison['name']} | {diff['metric']} | {diff['paired_windows']}/{diff['expected_windows']} | {value} | {diff['right_wins']} / {diff['ties']} / {diff['right_losses']} |"
            )
    lines += [
        "",
        "## Execution costs",
        "",
        "Cold includes loading; warm measures provider execution. Scoring and persistence are excluded. These CPU timings are observations, not general speed claims.",
        "",
        "| Model | Cold calls / seconds | Warm calls | Warm median seconds |",
        "| --- | --- | --- | --- |",
    ]
    for cost in summary["costs"]:
        cold = ", ".join(f"{s:.6f}" for s in cost["cold_seconds"]) or "N/A"
        warm = cost["warm_median_seconds"]
        lines.append(
            f"| {cost['model_key']} | {cost['cold_calls']} / {cold} | {cost['warm_calls']} | {warm:.6f} |"
            if warm is not None
            else f"| {cost['model_key']} | {cost['cold_calls']} / {cold} | 0 | N/A |"
        )
    lines += [
        "",
        "## Error by prediction step and target",
        "",
        "| Case | Model | Target | Steps | Windows | MAE | RMSE | Bias |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for group in summary["groups"]:
        for step in group["step_groups"]:

            def fmt(key):
                return f"{step[key]:.6f}" if step[key] is not None else "N/A"

            lines.append(
                f"| {group['case_id']} | {group['model_key']} | {step['feature']} | {step['steps'][0]}–{step['steps'][1]} | {step['scored_windows']}/{step['expected_windows']} | {fmt('mae')} | {fmt('rmse')} | {fmt('bias_prediction_minus_truth')} |"
            )
    lines += ["", "## Failures", ""]
    lines.extend(
        f"- {r['case_id']} / {r['model_key']} / {r['job_id']}: {r['error_type']}: {r['error']}"
        for r in summary["failures"]
    )
    if not summary["failures"]:
        lines.append("None.")
    if "mechanism_probes" in summary:
        lines += [
            "",
            "## Mechanism probes",
            "",
            "These separate counterfactual jobs do not contribute to accuracy scores or their denominator.",
            "",
        ]
        for probe in summary["mechanism_probes"]:
            lines.append(
                f"- {probe['probe_id']}: {probe['checks']['status']}; {probe['status_counts']}, planned {probe['expected_cells']} jobs. Full checks, failures and costs are in report.json."
            )
    lines += [
        "",
        "## Scope and replay",
        "",
        "Probabilistic availability and native forecast semantics are saved in report.json. A point-only forecast leaves quantile metrics explicitly not applicable; baseline quantiles may be synthetic.",
        "",
        "Replay recomputes legal windows from retained source CSVs, verifies the frozen plan and durable events, and scores the committed predictions without loading a model. report.json contains record IDs, full paired results and metric status counts.",
        "",
        "Scalar counts are not independent sample sizes. No significance claim is made; repeated inference is not an additional statistical sample.",
        "",
    ]
    lines.extend(f"- {limitation}" for limitation in summary["limitations"])
    return "\n".join(lines) + "\n"
