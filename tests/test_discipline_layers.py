import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

import nxt
from pxr import Usd, UsdGeom, UsdShade, UsdSkel

GRAPH = Path(__file__).resolve().parents[1] / "examples" / "AssembleAsset.nxt"


class TestDisciplineLayers(unittest.TestCase):
    def test_nested_variants_and_optional_disciplines_relocate(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = root / "inputs"
            inputs.mkdir()

            def source(name, body):
                path = inputs / (name + ".usda")
                path.write_text(
                    '#usda 1.0\n(defaultPrim = "Source"; metersPerUnit = 0.01; upAxis = "Y")\n'
                    'def Xform "Source" {\n' + body + '\n}\n',
                    encoding="utf-8",
                )
                return path.name

            utah = source("Utah", 'def Sphere "Body" {\n double radius = 2\n}')
            fancy = source("Fancy", 'def Cube "Body" {\n double size = 3\n}')
            uv = source("UV", 'over "Body" {\n texCoord2f[] primvars:st = [(0, 0)]\n}')
            rig = source("Rig", 'def Skeleton "Skeleton" {}')
            fx = source("FX", 'def Volume "Smoke" {}')

            def look(name):
                return source(name, f'''
                    def Scope "Materials" {{
                        def Material "{name}" {{}}
                    }}
                    over "Body" (
                        prepend apiSchemas = ["MaterialBindingAPI"]
                    ) {{
                        rel material:binding = </Source/Materials/{name}>
                    }}
                ''')

            manifest = inputs / "variants.json"
            manifest.write_text(json.dumps({
                "models": {
                    "Utah": {"geo": utah, "uv": uv, "looks": {
                        "Stone": look("Stone"), "Blue": look("Blue"),
                    }, "default_look": "Blue",
                        "extents": [[-2, -2, -2], [2, 2, 2]]},
                    "Fancy": {"geo": fancy, "looks": {"Glass": look("Glass")}},
                },
                "default_model": "Utah",
                "rig": rig,
                "fx": fx,
            }), encoding="utf-8")
            output = root / "package" / "Sample.usd"
            nxt.execute_graph(str(GRAPH), parameters={
                "/AssembleAsset.asset_name": "Sample",
                "/AssembleAsset.manifest_path": str(manifest),
                "/AssembleAsset.output_path": str(output),
            })

            relocated = root / "relocated"
            shutil.move(output.parent, relocated)
            shutil.rmtree(inputs)
            stage = Usd.Stage.Open(str(relocated / output.name), Usd.Stage.LoadNone)
            asset = stage.GetDefaultPrim()
            self.assertTrue(asset.IsA(UsdSkel.Root))
            self.assertEqual(asset.GetVariantSets().GetVariantSelection("modelVariant"), "Utah")
            self.assertEqual(len(UsdGeom.ModelAPI(asset).GetExtentsHint()), 2)
            self.assertFalse(stage.GetPrimAtPath("/Sample/Body"))
            stage.Load()
            body = stage.GetPrimAtPath("/Sample/Body")
            self.assertTrue(body.IsA(UsdGeom.Sphere))
            self.assertTrue(UsdGeom.PrimvarsAPI(body).GetPrimvar("st").HasValue())
            self.assertEqual(asset.GetVariantSets().GetVariantSelection("shadingVariant"), "Blue")
            material, _ = UsdShade.MaterialBindingAPI(body).ComputeBoundMaterial()
            self.assertEqual(material.GetPath().name, "Blue")
            self.assertTrue(stage.GetPrimAtPath("/Sample/Skeleton"))
            self.assertTrue(stage.GetPrimAtPath("/Sample/Smoke"))
            stage.SetEditTarget(stage.GetSessionLayer())
            asset.GetVariantSets().SetSelection("modelVariant", "Fancy")
            self.assertTrue(body.IsA(UsdGeom.Cube))
            material, _ = UsdShade.MaterialBindingAPI(body).ComputeBoundMaterial()
            self.assertEqual(material.GetPath().name, "Glass")
            self.assertFalse(stage.GetCompositionErrors())
