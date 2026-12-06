"""Compose reusable USD assets into a set with a /World default prim."""

import json
import math
from pathlib import Path

from pxr import Gf, Kind, Sdf, Usd, UsdGeom

from .asset_workflow import inspect_stage, relative_reference, write_validated_layer


WORLD = Sdf.Path("/World")


def assemble_set(placements_path, output_path):
    manifest = Path(placements_path).resolve()
    output = Path(output_path).resolve()
    if output.suffix.lower() != ".usd":
        raise ValueError("Use a .usd output path for a published set.")
    placements = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(placements, list) or not placements:
        raise ValueError("The placement manifest needs at least one asset.")
    report = {"output": str(output), "errors": [], "warnings": []}
    paths = set()
    sources = {}
    entries = []
    for placement in placements:
        path = Sdf.Path(placement["prim_path"])
        if not path.IsPrimPath() or path.ContainsPrimVariantSelection() or path == WORLD or not path.HasPrefix(WORLD):
            raise ValueError(f"Set placement must be a prim below /World: {path}")
        if any(path.HasPrefix(other) or other.HasPrefix(path) for other in paths):
            raise ValueError(f"Duplicate or nested asset placement: {path}")
        paths.add(path)
        source = (manifest.parent / placement["asset_path"]).resolve()
        if source == output:
            raise ValueError("The set cannot reference its own output.")
        translation = placement.get("translate", [0, 0, 0])
        if not isinstance(translation, list) or len(translation) != 3 or any(
            type(value) not in (int, float) or not math.isfinite(value) for value in translation
        ):
            raise ValueError(f"Expected three finite translation values for {path}")
        if source not in sources:
            if not source.is_file():
                report["errors"].append(f"Input layer does not exist: {source}")
                sources[source] = None
            else:
                asset = Usd.Stage.Open(str(source))
                sources[source] = asset
                if not asset:
                    report["errors"].append(f"Unable to open USD stage: {source}")
                    continue
                for severity, messages in inspect_stage(asset).items():
                    report[severity].extend(f"{source}: {message}" for message in messages)
                kind = Usd.ModelAPI(asset.GetDefaultPrim()).GetKind()
                if kind not in (Kind.Tokens.component, Kind.Tokens.assembly):
                    report["errors"].append(
                        f"Set assets must be published components or assemblies: {source}"
                    )
        entries.append((path, source, translation))
    if report["errors"]:
        return report

    stage = Usd.Stage.CreateInMemory()
    world = UsdGeom.Xform.Define(stage, WORLD).GetPrim()
    stage.SetDefaultPrim(world)
    model = Usd.ModelAPI(world)
    model.SetKind(Kind.Tokens.assembly)
    model.SetAssetName("World")
    model.SetAssetIdentifier(Sdf.AssetPath("./" + output.name))
    stage.CreateClassPrim("/__class__")
    stage.CreateClassPrim("/__class__/World")
    world.GetInherits().AddInherit(Sdf.Path("/__class__/World"))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 0.01)
    for path, source, translation in entries:
        for parent in path.GetPrefixes()[1:-1]:
            group = UsdGeom.Xform.Define(stage, parent).GetPrim()
            Usd.ModelAPI(group).SetKind(Kind.Tokens.group)
        prim = stage.DefinePrim(path)
        original = sources[source].GetDefaultPrim()
        if any(translation):
            if not UsdGeom.Xformable(original):
                raise ValueError(f"The asset default prim cannot be transformed: {source}")
            order = original.GetAttribute("xformOpOrder")
            original_ops = list(order.Get() or []) if order else []
            if order and order.GetNumTimeSamples():
                raise ValueError(f"Animated xform op order cannot be used for placement: {source}")
            op_name = "xformOp:translate:setPlacement"
            suffix = 1
            while original.HasAttribute(op_name):
                op_name = f"xformOp:translate:setPlacement{suffix}"
                suffix += 1
            prim.CreateAttribute(op_name, Sdf.ValueTypeNames.Double3, custom=False).Set(Gf.Vec3d(*translation))
            first_op = 1 if original_ops and original_ops[0] == "!resetXformStack!" else 0
            original_ops.insert(first_op, op_name)
            prim.CreateAttribute(
                "xformOpOrder", Sdf.ValueTypeNames.TokenArray, custom=False,
                variability=Sdf.VariabilityUniform,
            ).Set(original_ops)
    # Author references on a detached layer so they resolve only after publishing.
    layer = Sdf.Layer.CreateAnonymous("set.usda")
    layer.TransferContent(stage.GetRootLayer())
    for path, source, _ in entries:
        layer.GetPrimAtPath(path).referenceList.prependedItems = [Sdf.Reference(relative_reference(source, output))]
    return write_validated_layer(layer, output, report)


def assemble_and_report(placements_path, output_path):
    report = assemble_set(placements_path, output_path)
    print(json.dumps(report, indent=2))
    if report["errors"]:
        raise RuntimeError("Set validation failed. See the report above.")
    return report
