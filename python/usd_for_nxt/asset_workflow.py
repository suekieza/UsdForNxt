"""Publish a portable component asset package from model and look layers."""

import hashlib
import json
import math
import os
from pathlib import Path
import shutil

from pxr import Kind, Sdf, Usd, UsdGeom, UsdShade, UsdUtils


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
    """Write a new crate layer and include its composition diagnostics."""
    output = Path(output)
    if output.suffix.lower() != ".usd":
        raise ValueError("Published USD layers must use the .usd extension.")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Reserve the path so a graph never silently overwrites a published layer.
    with output.open("xb"):
        pass
    try:
        if not layer.Export(str(output)):
            raise RuntimeError(f"Could not write USD layer: {output}")
        diagnostics = inspect_stage(Usd.Stage.Open(str(output)))
    except Exception:
        output.unlink(missing_ok=True)
        raise
    for severity in ("errors", "warnings"):
        report[severity].extend(diagnostics[severity])
    if report["errors"]:
        output.unlink(missing_ok=True)
    return report


def _write_crate_layer(layer, output):
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb"):
        pass
    try:
        if not layer.Export(str(output)):
            raise RuntimeError(f"Could not write USD layer: {output}")
    except Exception:
        output.unlink(missing_ok=True)
        raise


def _author_component_composition(model_path, look_path, asset_name):
    """Compose inputs at one root, then organize their prims into geo/mtl scopes."""
    stage = Usd.Stage.CreateInMemory()
    root_path = Sdf.Path("/").AppendChild(asset_name)
    root = UsdGeom.Xform.Define(stage, root_path).GetPrim()
    stage.SetDefaultPrim(root)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 0.01)

    # The look contribution is stronger than the geometry contribution.
    paths = [Path(model_path).resolve()]
    if look_path:
        paths.append(Path(look_path).resolve())
    root_spec = stage.GetRootLayer().GetPrimAtPath(root_path)
    root_spec.referenceList.prependedItems = [
        Sdf.Reference(str(path)) for path in reversed(paths)
    ]
    composed = Usd.Stage.Open(stage.Flatten())
    if not composed:
        raise RuntimeError("Could not compose the model and look layers.")
    root = composed.GetPrimAtPath(root_path)
    if not root:
        raise RuntimeError(f"Composed asset root was not created: {root_path}")

    geo_path = root_path.AppendChild("geo")
    mtl_path = root_path.AppendChild("mtl")
    if composed.GetPrimAtPath(geo_path) or composed.GetPrimAtPath(mtl_path):
        raise ValueError("Input layers already use the reserved geo or mtl root scope.")
    UsdGeom.Scope.Define(composed, geo_path)
    UsdGeom.Scope.Define(composed, mtl_path)

    children = list(root.GetChildren())
    for child in children:
        path = child.GetPath()
        if path in (geo_path, mtl_path):
            continue
        contains_material = any(
            prim.IsA(UsdShade.Material) for prim in Usd.PrimRange(child)
        )
        parent = mtl_path if contains_material else geo_path
        destination = parent.AppendChild(path.name)
        if composed.GetPrimAtPath(destination):
            raise ValueError(f"Asset scope destination already exists: {destination}")
        editor = Usd.NamespaceEditor(composed)
        if not editor.MovePrimAtPath(path, destination):
            raise RuntimeError(f"Could not move asset prim {path} to {destination}.")
        can_apply = editor.CanApplyEdits()
        if not can_apply:
            raise RuntimeError(f"Could not organize asset scopes: {can_apply}")
        if not editor.ApplyEdits():
            raise RuntimeError(f"USD could not move {path} into its role scope.")
    diagnostics = inspect_stage(composed)
    if diagnostics["errors"]:
        raise RuntimeError("Composed asset is invalid: " + "; ".join(diagnostics["errors"]))
    return composed, diagnostics["warnings"]


def _copy_prim(source_layer, source_path, destination_layer, destination_path):
    destination_parent = destination_path.GetParentPath()
    if destination_parent != Sdf.Path.absoluteRootPath:
        Sdf.CreatePrimInLayer(destination_layer, destination_parent)
    if not Sdf.CopySpec(source_layer, source_path, destination_layer, destination_path):
        raise RuntimeError(f"Could not copy USD prim {source_path} to {destination_path}.")


def _delete_prim(layer, path):
    edits = Sdf.BatchNamespaceEdit()
    edits.Add(path, Sdf.Path.emptyPath)
    if not layer.Apply(edits):
        raise RuntimeError(f"Could not remove {path} from the payload layer.")


def _copy_property(source_layer, source_path, destination_layer, destination_path):
    destination_prim = destination_path.GetPrimPath()
    if destination_prim != Sdf.Path.absoluteRootPath:
        Sdf.CreatePrimInLayer(destination_layer, destination_prim)
    if not Sdf.CopySpec(source_layer, source_path, destination_layer, destination_path):
        raise RuntimeError(f"Could not copy USD property {source_path} to {destination_path}.")


def _delete_property(layer, path):
    edits = Sdf.BatchNamespaceEdit()
    edits.Add(path, Sdf.Path.emptyPath)
    if not layer.Apply(edits):
        raise RuntimeError(f"Could not remove {path} from the geometry layer.")


def _asset_values(value):
    if isinstance(value, Sdf.AssetPath):
        yield value
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _asset_values(item)


def _copy_dependencies(stage, asset_name, output):
    """Bundle resolvable file assets beside the role layer that uses them."""
    root_path = Sdf.Path("/").AppendChild(asset_name)
    role_maps = {"geo": {}, "mtl": {}}
    dependencies = {}
    warnings = []
    for prim in stage.Traverse():
        path = prim.GetPath()
        role = "geo" if path.HasPrefix(root_path.AppendChild("geo")) else "mtl"
        for attribute in prim.GetAttributes():
            if attribute.GetTypeName() not in (
                Sdf.ValueTypeNames.Asset, Sdf.ValueTypeNames.AssetArray,
            ):
                continue
            values = [attribute.Get()]
            values.extend(attribute.Get(Usd.TimeCode(time)) for time in attribute.GetTimeSamples())
            for sample in values:
                for asset in _asset_values(sample):
                    if not asset.path:
                        continue
                    resolved = asset.resolvedPath
                    if not resolved or not Path(resolved).is_file():
                        warnings.append(
                            f"External asset dependency was not bundled: {asset.path}"
                        )
                        continue
                    source = Path(resolved).resolve()
                    key = (role, asset.path)
                    if key in dependencies:
                        continue
                    digest = hashlib.sha256(str(source).encode("utf-8")).hexdigest()[:10]
                    filename = f"{digest}-{source.name}"
                    subfolder = "data" if role == "geo" else "maps"
                    relative = f"./{subfolder}/{filename}"
                    destination = output.parent / role / subfolder / filename
                    dependencies[key] = (source, destination)
                    role_maps[role][asset.path] = relative
    return role_maps, dependencies, sorted(set(warnings))


def _asset_layers(composed, asset_name, output):
    """Build the entry, payload, geometry, and material crate layers."""
    root_path = Sdf.Path("/").AppendChild(asset_name)
    geo_path = root_path.AppendChild("geo")
    mtl_path = root_path.AppendChild("mtl")
    flattened = composed.GetRootLayer()

    geo_layer = Sdf.Layer.CreateAnonymous("geo.usd")
    _copy_prim(flattened, geo_path, geo_layer, geo_path)

    mtl_layer = Sdf.Layer.CreateAnonymous("mtl.usd")
    _copy_prim(flattened, mtl_path, mtl_layer, mtl_path)
    # Bindings are material opinions on geometry; author them in the stronger
    # mtl contribution while keeping the geo layer focused on geometry.
    for prim in composed.Traverse():
        if not prim.GetPath().HasPrefix(geo_path):
            continue
        for relationship in prim.GetRelationships():
            if relationship.GetName().startswith("material:binding"):
                path = relationship.GetPath()
                _copy_property(flattened, path, mtl_layer, path)
                _delete_property(geo_layer, path)

    role_maps, dependencies, warnings = _copy_dependencies(composed, asset_name, output)
    for role, layer in (("geo", geo_layer), ("mtl", mtl_layer)):
        UsdUtils.ModifyAssetPaths(layer, lambda path, mapping=role_maps[role]: mapping.get(path, path))

    payload_layer = Sdf.Layer.CreateAnonymous("payload.usd")
    _copy_prim(flattened, root_path, payload_layer, root_path)
    _delete_prim(payload_layer, geo_path)
    _delete_prim(payload_layer, mtl_path)
    payload_layer.subLayerPaths = ["./mtl/mtl.usd", "./geo/geo.usd"]
    payload_layer.defaultPrim = asset_name
    payload_layer.upAxis = UsdGeom.Tokens.y
    payload_layer.metersPerUnit = 0.01
    for layer in (geo_layer, mtl_layer):
        layer.upAxis = UsdGeom.Tokens.y
        layer.metersPerUnit = 0.01

    asset_layer = Sdf.Layer.CreateAnonymous(output.name)
    asset_layer.defaultPrim = asset_name
    asset_layer.upAxis = UsdGeom.Tokens.y
    asset_layer.metersPerUnit = 0.01
    asset_spec = Sdf.CreatePrimInLayer(asset_layer, root_path)
    asset_spec.specifier = Sdf.SpecifierDef
    asset_spec.typeName = "Xform"
    asset_spec.SetInfo("kind", Kind.Tokens.component)
    asset_spec.SetInfo("assetInfo", {
        "identifier": Sdf.AssetPath("./" + output.name),
        "name": asset_name,
    })
    asset_spec.inheritPathList.prependedItems = [
        Sdf.Path("/__class__").AppendChild(asset_name)
    ]
    asset_spec.payloadList.prependedItems = [Sdf.Payload("./payload.usd", root_path)]
    class_root = Sdf.CreatePrimInLayer(asset_layer, Sdf.Path("/__class__"))
    class_root.specifier = Sdf.SpecifierClass
    class_prim = Sdf.CreatePrimInLayer(
        asset_layer, Sdf.Path("/__class__").AppendChild(asset_name)
    )
    class_prim.specifier = Sdf.SpecifierClass

    return {
        output.parent / "geo" / "geo.usd": geo_layer,
        output.parent / "mtl" / "mtl.usd": mtl_layer,
        output.parent / "payload.usd": payload_layer,
        output: asset_layer,
    }, dependencies, warnings


def _validate_published_asset(output, asset_name):
    stage = Usd.Stage.Open(str(output))
    if not stage:
        raise RuntimeError(f"Could not reopen published asset: {output}")
    root_path = Sdf.Path("/").AppendChild(asset_name)
    root = stage.GetDefaultPrim()
    if root.GetPath() != root_path:
        raise RuntimeError(f"Published asset default prim must be {root_path}.")
    if Usd.ModelAPI(root).GetKind() != Kind.Tokens.component:
        raise RuntimeError("Published asset root must use component kind.")
    if not root.HasAuthoredPayloads():
        raise RuntimeError("Published component must keep its contents behind a payload.")
    if not root.GetInherits().GetAllDirectInherits():
        raise RuntimeError("Published component must inherit from a class prim.")
    for name, role in (("geo", "geometry"), ("mtl", "materials")):
        scope = stage.GetPrimAtPath(root_path.AppendChild(name))
        if not scope or scope.GetTypeName() != "Scope":
            raise RuntimeError(f"Published component has no {role} scope.")
    return inspect_stage(stage)


def assemble_asset(model_path, output_path, asset_name, look_path=None):
    """Publish an asset.usd component and its payload and role layers."""
    if not model_path:
        raise ValueError("A model layer is required.")
    output = Path(output_path).resolve()
    if output.suffix.lower() != ".usd":
        raise ValueError("Use a .usd output path for a published asset.")
    if not Sdf.Path.IsValidIdentifier(asset_name):
        raise ValueError(f"Invalid USD prim name: {asset_name!r}")

    report = {"output": str(output), "errors": [], "warnings": []}
    sources = [Path(model_path).resolve()]
    if look_path:
        sources.append(Path(look_path).resolve())
    for source in sources:
        if not source.is_file():
            report["errors"].append(f"Input layer does not exist: {source}")
            continue
        if source == output:
            raise ValueError("Output must differ from input layers.")
        source_stage = Usd.Stage.Open(str(source))
        if not source_stage:
            report["errors"].append(f"Unable to open USD stage: {source}")
            continue
        diagnostics = inspect_stage(source_stage)
        for severity in ("errors", "warnings"):
            report[severity].extend(f"{source}: {item}" for item in diagnostics[severity])
    if report["errors"]:
        return report

    package_paths = [
        output,
        output.parent / "payload.usd",
        output.parent / "geo" / "geo.usd",
        output.parent / "mtl" / "mtl.usd",
    ]
    if any(path.exists() for path in package_paths):
        raise FileExistsError("Asset package files already exist; choose a new output directory.")

    composed, warnings = _author_component_composition(model_path, look_path, asset_name)
    report["warnings"].extend(warnings)
    layers, dependencies, dependency_warnings = _asset_layers(composed, asset_name, output)
    report["warnings"].extend(dependency_warnings)
    created = []
    made_directories = []
    try:
        for path in package_paths:
            missing = []
            directory = path.parent
            while not directory.exists():
                missing.append(directory)
                directory = directory.parent
            for directory in reversed(missing):
                directory.mkdir()
                made_directories.append(directory)
        for source, destination in dependencies.values():
            missing = []
            directory = destination.parent
            while not directory.exists():
                missing.append(directory)
                directory = directory.parent
            for directory in reversed(missing):
                directory.mkdir()
                made_directories.append(directory)
            if destination.exists():
                raise FileExistsError(destination)
            shutil.copy2(source, destination)
            created.append(destination)
        for path, layer in layers.items():
            _write_crate_layer(layer, path)
            created.append(path)
        diagnostics = _validate_published_asset(output, asset_name)
        report["errors"].extend(diagnostics["errors"])
        report["warnings"].extend(diagnostics["warnings"])
        if report["errors"]:
            raise RuntimeError("Published asset failed validation.")
    except Exception:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        for directory in reversed(made_directories):
            try:
                directory.rmdir()
            except OSError:
                pass
        raise
    return report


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
