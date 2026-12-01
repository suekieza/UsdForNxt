"""Setup and reporting for the edit-target example graph."""

import json
import os
from pathlib import Path

from pxr import Sdf

from . import composition, inspection, prims, stages


def create_example_stage(output_dir):
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    for name in ("Asset.usda", "Overrides.usda"):
        if (directory / name).exists():
            raise FileExistsError(f"Choose an empty output directory: {directory / name} exists.")
    return stages.create_stage(str(directory / "Asset.usda"))


def add_override_layer(stage):
    root = stage.GetRootLayer()
    layer = Sdf.Layer.CreateNew(str(Path(root.realPath).with_name("Overrides.usda")))
    composition.add_sublayer_path(root, "./Overrides.usda", index=0)
    return layer


def reference_example_model(stage, asset_path):
    asset = prims.define_prim(stage, "/Asset", "Xform")
    stages.set_default_prim(stage, asset)
    relative_path = Path(os.path.relpath(asset_path, Path(stage.GetRootLayer().realPath).parent)).as_posix()
    if not relative_path.startswith("../"):
        relative_path = "./" + relative_path
    if not composition.add_reference_path(asset, relative_path, "/Model"):
        raise RuntimeError(f"Could not author reference to {asset_path}")
    return stages.get_prim(stage, "/Asset/geom")


def print_report(stage, prim):
    report = {
        "edit_layer": stages.get_edit_target(stage).GetLayer().identifier,
        "prim_stack": inspection.inspect_prim_stack(prim),
        "errors": inspection.report_composition_errors(stage),
    }
    print(json.dumps(report, indent=2))
    return report
