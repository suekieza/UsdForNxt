"""Rebuild the USD Working Group CC0 Teapot through the layered NXT graph."""

from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil

import nxt
from pxr import Sdf, Usd, UsdGeom

def build_teapot(source, output):
    """Extract the upstream look inputs and run the NXT asset build."""
    materials = Sdf.Layer.FindOrOpen(str(source / "Teapot_Materials.usd"))
    entry = Usd.Stage.Open(str(source / "Teapot.usd"), Usd.Stage.LoadNone)
    entry.SetEditTarget(entry.GetSessionLayer())
    with TemporaryDirectory() as workspace:
        workspace = Path(workspace)
        inputs = workspace / "inputs"
        for folder in ("geo", "cards", "textures"):
            shutil.copytree(source / folder, inputs / folder)

        config = {"meters_per_unit": 1, "default_model": "Utah", "models": {}}
        for variant in ("Utah", "Fancy"):
            entry.GetDefaultPrim().GetVariantSets().SetSelection("modelVariant", variant)
            model = UsdGeom.ModelAPI(entry.GetDefaultPrim())
            spec = {"geo": {"path": f"geo/{variant}Teapot.usd", "prim": f"/{variant}Teapot"},
                    "extents": [list(v) for v in model.GetExtentsHint()],
                    "cards": {face: getattr(model, f"GetModelCardTexture{face}Attr")().Get().path
                              for face in ("XPos", "XNeg", "YPos", "YNeg", "ZPos", "ZNeg")},
                    "looks": {}}
            model_path = Sdf.Path(f"/Teapot{{modelVariant={variant}}}")
            outer = materials.GetPrimAtPath(model_path)
            for look in outer.variantSets["shadingVariant"].variants.keys():
                file = inputs / f"{variant}_{look}.usda"
                stage = Usd.Stage.CreateNew(str(file))
                stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/Teapot").GetPrim())
                UsdGeom.SetStageUpAxis(stage, "Y")
                UsdGeom.SetStageMetersPerUnit(stage, 1)
                layer = stage.GetRootLayer()
                shading_path = model_path.AppendVariantSelection("shadingVariant", look)
                for src in (model_path.AppendChild("Materials"), shading_path.AppendChild("Geometry")):
                    if not Sdf.CopySpec(materials, src, layer, Sdf.Path("/Teapot").AppendChild(src.name)):
                        raise RuntimeError(f"Could not extract upstream look spec {src}")
                shade = materials.GetPrimAtPath(shading_path)
                if "model:drawModeColor" in shade.attributes:
                    Sdf.CopySpec(materials, shading_path.AppendProperty("model:drawModeColor"), layer,
                                 Sdf.Path("/Teapot.model:drawModeColor"))
                layer.Save()
                spec["looks"][look] = file.name
            spec["default_look"] = outer.variantSelections["shadingVariant"]
            config["models"][variant] = spec

        manifest = inputs / "Teapot.json"
        manifest.write_text(json.dumps(config))
        graph = Path(__file__).with_name("AssembleAsset.nxt")
        nxt.execute_graph(str(graph), parameters={
            "/AssembleAsset.asset_name": "Teapot",
            "/AssembleAsset.manifest_path": str(manifest),
            "/AssembleAsset.output_path": str(output),
        })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to full_assets/Teapot in usd-wg/assets")
    parser.add_argument("output", type=Path, help="Path to Teapot.usd in a new directory")
    args = parser.parse_args()
    build_teapot(args.source.resolve(), args.output.resolve())
