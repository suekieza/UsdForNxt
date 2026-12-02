"""Assemble a USD asset entry point and report composition problems."""

import json
import math
import os
from pathlib import Path

from pxr import Kind, Sdf, Usd, UsdGeom


def inspect_stage(stage):
    """Return diagnostics for the currently composed stage."""
    errors = [str(error) for error in stage.GetCompositionErrors()]
    if not stage.GetDefaultPrim():
        errors.append("Stage has no valid default prim.")
    warnings = []
    if UsdGeom.GetStageUpAxis(stage) != UsdGeom.Tokens.y:
        warnings.append("Expected Y up.")
    if not math.isclose(UsdGeom.GetStageMetersPerUnit(stage), 0.01):
        warnings.append("Expected metersPerUnit of 0.01.")
    return {"errors": errors, "warnings": warnings}


def relative_reference(source, output):
    try:
        relative = Path(os.path.relpath(source, output.parent)).as_posix()
    except ValueError as error:
        raise ValueError("Input and output must be on the same drive.") from error
    return "./" + relative if not relative.startswith("../") else relative


def write_validated_layer(layer, output, report):
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        try:
            stream.write(layer.ExportToString())
            stream.flush()
        except Exception:
            stream.close()
            output.unlink()
            raise
    try:
        diagnostics = inspect_stage(Usd.Stage.Open(str(output)))
    except Exception:
        output.unlink()
        raise
    for severity in ("errors", "warnings"):
        report[severity].extend(diagnostics[severity])
    if report["errors"]:
        output.unlink()
    return report


def assemble_asset(model_path, output_path, asset_name, look_path=None):
    """Reference the model and optional stronger look, then export a new USDA."""
    if not model_path:
        raise ValueError("A model layer is required.")
    output = Path(output_path).resolve()
    if output.suffix.lower() != ".usda":
        raise ValueError("Use a .usda output path.")
    if not Sdf.Path.IsValidIdentifier(asset_name):
        raise ValueError(f"Invalid USD prim name: {asset_name!r}")

    report = {"output": str(output), "errors": [], "warnings": []}
    references = []
    for filename in (model_path, look_path):
        if filename is None or filename == "":
            continue
        source = Path(filename).resolve()
        if not source.is_file():
            report["errors"].append(f"Input layer does not exist: {source}")
            continue
        if source == output:
            raise ValueError("Output must differ from input layers.")
        stage = Usd.Stage.Open(str(source))
        if not stage:
            report["errors"].append(f"Unable to open USD stage: {source}")
            continue
        diagnostics = inspect_stage(stage)
        for severity in ("errors", "warnings"):
            report[severity].extend(f"{source}: {item}" for item in diagnostics[severity])
        references.append(relative_reference(source, output))
    if report["errors"]:
        return report

    stage = Usd.Stage.CreateInMemory()
    asset = UsdGeom.Xform.Define(stage, "/" + asset_name).GetPrim()
    stage.SetDefaultPrim(asset)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 0.01)
    model = Usd.ModelAPI(asset)
    model.SetKind(Kind.Tokens.component)
    model.SetAssetName(asset_name)

    root_layer = Sdf.Layer.CreateAnonymous("asset.usda")
    root_layer.TransferContent(stage.GetRootLayer())
    asset_path = asset.GetPath()
    spec = root_layer.GetPrimAtPath(asset_path)
    spec.referenceList.prependedItems = [
        Sdf.Reference(path) for path in reversed(references)
    ]

    return write_validated_layer(root_layer, output, report)


def assemble_and_report(model_path, output_path, asset_name, look_path=None):
    """Assemble an asset and print its diagnostic report for a graph run."""
    report = assemble_asset(model_path, output_path, asset_name, look_path)
    print(json.dumps(report, indent=2))
    if report["errors"]:
        raise RuntimeError("Asset validation failed. See the report above.")
    return report


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("output")
    parser.add_argument("--name", default="DemoAsset")
    parser.add_argument("--look")
    args = parser.parse_args()
    report = assemble_asset(args.model, args.output, args.name, args.look)
    print(json.dumps(report, indent=2))
    return bool(report["errors"])


if __name__ == "__main__":
    raise SystemExit(main())
