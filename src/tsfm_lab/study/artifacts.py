"""Study layout; shared artifact IO imports remain compatible."""

from tsfm_lab._internal.artifact_io import (
    read_json as read_json,
    write_json as write_json,
    write_manifest as write_manifest,
    verify_manifest as verify_manifest,
)


def run_id_for(plan):
    return "study-" + plan.experiment.suts[0].sut_id


def cell_path(output, cell):
    return output / "cells" / f"{cell.cell_id}.json"
