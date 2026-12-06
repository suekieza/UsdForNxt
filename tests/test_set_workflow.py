import json
from pathlib import Path
import shutil
import tempfile
import unittest

from pxr import Gf, Kind, Usd, UsdGeom

from usd_for_nxt.asset_workflow import assemble_asset
from usd_for_nxt.set_workflow import assemble_set


class AssembleSetTests(unittest.TestCase):
    def test_component_references_keep_look_and_placement(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            package = home / "package"
            assets = package / "assets" / "chair"
            assets.mkdir(parents=True)
            model = assets / "model.usda"
            look = assets / "look.usda"
            model.write_text(
                '#usda 1.0\n(defaultPrim = "Model"; upAxis = "Y"; metersPerUnit = 0.01)\n'
                'def Xform "Model" {\ndouble3 xformOp:translate = (2, 0, 0)\n'
                'uniform token[] xformOpOrder = ["xformOp:translate"]\n'
                'def Sphere "Geom" {\ndouble radius = 1\n}\n}\n', encoding="utf-8",
            )
            look.write_text(
                '#usda 1.0\n(defaultPrim = "Model"; upAxis = "Y"; metersPerUnit = 0.01)\n'
                'def Xform "Model" {\nover "Geom" {\ndouble radius = 3\n}\n}\n', encoding="utf-8",
            )
            asset = assets / "chair.usd"
            self.assertFalse(assemble_asset(model, asset, "Chair", look)["errors"])
            manifest = package / "placements.json"
            manifest.write_text(json.dumps([
                {"prim_path": "/World/Furniture/Chair", "asset_path": "assets/chair/chair.usd", "translate": [8, 0, 0]},
                {"prim_path": "/World/Spare", "asset_path": "assets/chair/chair.usd"},
            ]), encoding="utf-8")
            output = package / "set.usd"
            self.assertFalse(assemble_set(manifest, output)["errors"])
            with self.assertRaises(FileExistsError):
                assemble_set(manifest, output)
            moved = home / "relocated"
            shutil.move(str(package), str(moved))
            stage = Usd.Stage.Open(str(moved / "set.usda"))
            self.assertEqual(stage.GetDefaultPrim().GetPath().pathString, "/World")
            group = stage.GetPrimAtPath("/World/Furniture")
            self.assertEqual(Usd.ModelAPI(group).GetKind(), Kind.Tokens.group)
            placed = stage.GetPrimAtPath("/World/Furniture/Chair")
            self.assertEqual(Usd.ModelAPI(placed).GetKind(), Kind.Tokens.component)
            matrix = UsdGeom.XformCache().GetLocalToWorldTransform(placed)
            self.assertEqual(matrix.ExtractTranslation(), Gf.Vec3d(10, 0, 0))
            self.assertEqual(UsdGeom.Sphere.Get(stage, "/World/Furniture/Chair/geo/Geom").GetRadiusAttr().Get(), 3)
            self.assertTrue(stage.GetPrimAtPath("/World/Spare/geo/Geom"))

    def test_missing_reference_leaves_no_set(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "placements.json"
            manifest.write_text('[{"prim_path": "/World/Missing", "asset_path": "missing.usda"}]', encoding="utf-8")
            output = root / "set.usd"
            self.assertTrue(assemble_set(manifest, output)["errors"])
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
