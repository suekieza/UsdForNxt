"""Author the individual layers in a Teapot-style component package."""

from pathlib import Path
import json
import shutil
from tempfile import TemporaryDirectory

from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, UsdSkel, UsdUtils

from .asset_workflow import relative_reference


class Package:
    """Keep authored layers and dependencies together until validation succeeds."""

    def __init__(self, output_path, name, model_path, look_path="", manifest_path="",
                 uv_path="", rig_path="", fx_path=""):
        self.output = Path(output_path).resolve()
        if self.output.suffix != ".usd" or not Sdf.Path.IsValidIdentifier(name):
            raise ValueError("Use a .usd output and a valid USD prim name.")
        self.name = name
        self.root_path = Sdf.Path("/").AppendChild(name)
        manifest = Path(manifest_path).resolve() if manifest_path else None
        model = Path(model_path).resolve()
        self.source_root = manifest.parent if manifest else model.parent
        config = json.loads(manifest.read_text()) if manifest else {}
        self.models = config.get("models", {"default": {
            "geo": str(model),
            "uv": uv_path,
            "looks": {"default": look_path} if look_path else {},
        }})
        self.default_model = config.get("default_model", next(iter(self.models), ""))
        if self.default_model not in self.models:
            raise ValueError("A default model variant must name an existing model.")
        for model_name, spec in self.models.items():
            looks = spec.get("looks", {})
            default_look = spec.get("default_look", next(iter(looks), ""))
            if looks and default_look not in looks:
                raise ValueError(f"Invalid default shading variant for {model_name}.")
        self.optional = {
            "Rig": rig_path or config.get("rig", ""),
            "FX": fx_path or config.get("fx", ""),
        }
        self.units = float(config.get("meters_per_unit", 0.01))
        self.up_axis = config.get("up_axis", "Y")
        self.fps = float(config.get("fps", 24))
        self.stages = {}
        self.paths = {
            "Asset": Path(self.output.name),
            **{role: Path(f"{name}_{role}.usd") for role in (
                "Geometry", "Rig", "FX", "Materials", "Payload",
            )},
        }
        if self.output.parent.exists():
            raise FileExistsError(f"Choose a new package directory: {self.output.parent}")
        self.output.parent.parent.mkdir(parents=True, exist_ok=True)
        self.temp = TemporaryDirectory(dir=self.output.parent.parent, prefix=".asset-")
        self.directory = Path(self.temp.name) / self.output.parent.name
        self.directory.mkdir()
        self.sources = {}
        self.copied = set()

    def create_layer(self, role):
        stage = Usd.Stage.CreateNew(str(self.directory / self.paths[role]))
        stage.SetFramesPerSecond(self.fps)
        stage.SetTimeCodesPerSecond(self.fps)
        UsdGeom.SetStageUpAxis(stage, self.up_axis)
        UsdGeom.SetStageMetersPerUnit(stage, self.units)
        self.stages[role] = stage
        return stage

    def define_root(self, role):
        stage = self.stages[role]
        if role in ("Rig", "FX"):
            root = stage.OverridePrim(self.root_path)
        elif role == "Asset" and self.optional["Rig"]:
            root = UsdSkel.Root.Define(stage, self.root_path).GetPrim()
        else:
            root = UsdGeom.Xform.Define(stage, self.root_path).GetPrim()
        stage.SetDefaultPrim(root)
        return root

    def root(self, role):
        return self.stages[role].GetPrimAtPath(self.root_path)

    def save(self, role):
        if not self.stages[role].GetRootLayer().Save():
            raise RuntimeError(f"Could not save {role} layer.")

    def bundle(self, path):
        source = (self.source_root / path).resolve()
        try:
            relative = source.relative_to(self.source_root)
        except ValueError as error:
            raise ValueError(f"Dependency must be under {self.source_root}: {source}") from error
        destination = self.directory / relative
        if relative in self.paths.values():
            raise ValueError(f"Dependency conflicts with a generated layer: {relative}")
        if source not in self.copied:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            self.copied.add(source)
        return destination

    def source_reference(self, value, role):
        spec = value if isinstance(value, dict) else {"path": value}
        source = (self.source_root / spec["path"]).resolve()
        requested_prim = spec.get("prim")
        if source not in self.sources:
            stage = Usd.Stage.Open(str(source))
            if not stage:
                raise ValueError(f"Could not open source stage: {source}")
            errors = stage.GetCompositionErrors()
            if errors:
                raise ValueError(f"{source}: " + "; ".join(map(str, errors)))
            if (UsdGeom.GetStageUpAxis(stage) != self.up_axis
                    or abs(UsdGeom.GetStageMetersPerUnit(stage) - self.units) > 1e-8):
                raise ValueError(f"Source units or up axis differ from the package: {source}")
            layers, assets, unresolved = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(str(source)))
            if unresolved:
                raise ValueError(f"{source}: unresolved dependencies {unresolved}")
            for dependency in [layer.realPath for layer in layers] + list(assets):
                self.bundle(dependency)
            self.sources[source] = (self.bundle(source), stage)
        destination, stage = self.sources[source]
        prim = stage.GetPrimAtPath(requested_prim) if requested_prim else stage.GetDefaultPrim()
        if not prim:
            raise ValueError(f"{source}: missing {requested_prim or 'default prim'}")
        return relative_reference(destination, self.directory / self.paths[role]), prim.GetPath()


def add_model_variants(package, role):
    variants = package.root(role).GetVariantSets().AddVariantSet("modelVariant")
    for name in package.models:
        variants.AddVariant(name)
    variants.SetVariantSelection(package.default_model)


def reference_model_inputs(package, key):
    role = "Geometry"
    root = package.root(role)
    variants = root.GetVariantSets().GetVariantSet("modelVariant")
    for name, spec in package.models.items():
        path = spec.get(key)
        if not path:
            if key == "geo":
                raise ValueError(f"Missing geometry for model variant {name}.")
            continue
        reference, prim = package.source_reference(path, role)
        variants.SetVariantSelection(name)
        with variants.GetVariantEditContext():
            position = Usd.ListPositionFrontOfPrependList
            root.GetReferences().AddReference(reference, prim, position=position)
    variants.SetVariantSelection(package.default_model)


def reference_optional(package, role):
    reference, prim = package.source_reference(package.optional[role], role)
    package.root(role).GetReferences().AddReference(reference, prim)


def reference_discipline(package, role):
    reference = relative_reference(
        package.directory / package.paths[role], package.directory / package.paths["Materials"],
    )
    package.root("Materials").GetReferences().AddReference(reference, package.root_path)


def add_shading_variants(package):
    root = package.root("Materials")
    models = root.GetVariantSets().GetVariantSet("modelVariant")
    for name, spec in package.models.items():
        looks = spec.get("looks", {})
        if not looks:
            continue
        models.SetVariantSelection(name)
        with models.GetVariantEditContext():
            variants = root.GetVariantSets().AddVariantSet("shadingVariant")
            for look in looks:
                variants.AddVariant(look)
            variants.SetVariantSelection(spec.get("default_look", next(iter(looks))))
    models.SetVariantSelection(package.default_model)


def reference_looks(package):
    role = "Materials"
    root = package.root(role)
    models = root.GetVariantSets().GetVariantSet("modelVariant")
    for name, spec in package.models.items():
        looks = spec.get("looks", {})
        if not looks:
            continue
        models.SetVariantSelection(name)
        with models.GetVariantEditContext():
            variants = root.GetVariantSets().GetVariantSet("shadingVariant")
            for look, path in looks.items():
                variants.SetVariantSelection(look)
                reference, prim = package.source_reference(path, role)
                with variants.GetVariantEditContext():
                    root.GetReferences().AddReference(reference, prim)
            variants.SetVariantSelection(spec.get("default_look", next(iter(looks))))
    models.SetVariantSelection(package.default_model)


def sublayer_materials(package):
    layer = package.stages["Payload"].GetRootLayer()
    layer.defaultPrim = package.name
    layer.subLayerPaths = ["./" + package.paths["Materials"].as_posix()]


def set_asset_info(package, version):
    model = Usd.ModelAPI(package.root("Asset"))
    model.SetAssetName(package.name)
    model.SetAssetIdentifier(Sdf.AssetPath("./" + package.output.name))
    model.SetAssetVersion(str(version))


def add_class_inherit(package):
    path = Sdf.Path("/__class__")
    stage = package.stages["Asset"]
    stage.CreateClassPrim(path)
    prim = stage.CreateClassPrim(path.AppendChild(package.name))
    package.root("Asset").GetInherits().AddInherit(prim.GetPath())


def author_draw_mode(package):
    root = package.root("Asset")
    variants = root.GetVariantSets().GetVariantSet("modelVariant")
    for name, spec in package.models.items():
        variants.SetVariantSelection(name)
        with variants.GetVariantEditContext():
            model = UsdGeom.ModelAPI.Apply(root)
            if "extents" in spec:
                model.SetExtentsHint([Gf.Vec3f(*point) for point in spec["extents"]])
            for face, filename in spec.get("cards", {}).items():
                path = relative_reference(package.bundle(filename), package.directory / package.paths["Asset"])
                attribute = getattr(model, f"CreateModelCardTexture{face}Attr")
                attribute(Sdf.AssetPath(path))
    variants.SetVariantSelection(package.default_model)


def validate(package):
    entry = str(package.directory / package.paths["Asset"])
    stage = Usd.Stage.Open(entry, Usd.Stage.LoadNone)
    root = stage.GetDefaultPrim()
    if not root or root.GetPath() != package.root_path or not root.IsModel() or root.IsLoaded():
        raise ValueError("Expected an unloaded component default prim.")
    # Put validation selections in the session layer so published defaults stay intact.
    stage.SetEditTarget(stage.GetSessionLayer())
    combinations = []
    for name, spec in package.models.items():
        root.GetVariantSets().SetSelection("modelVariant", name)
        stage.Load(package.root_path)
        for look in spec.get("looks") or {"": None}:
            if look and not root.GetVariantSets().SetSelection("shadingVariant", look):
                raise ValueError(f"Missing shading variant {name}/{look}")
            errors = stage.GetCompositionErrors()
            if errors:
                raise ValueError(f"{name}/{look}: " + "; ".join(map(str, errors)))
            if not any(prim.IsA(UsdGeom.Gprim) for prim in Usd.PrimRange(root)):
                raise ValueError(f"No geometry composed for {name}/{look}")
            for prim in Usd.PrimRange(root):
                for rel in prim.GetRelationships():
                    if rel.GetName().startswith("material:binding"):
                        for target in rel.GetTargets():
                            if target.IsPrimPath() and not stage.GetPrimAtPath(target).IsA(UsdShade.Material):
                                raise ValueError(f"{name}/{look}: missing material {target}")
            combinations.append({"model": name, "shading": look})
        root.GetVariantSets().GetVariantSet("shadingVariant").ClearVariantSelection()
    layers, assets, unresolved = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(entry))
    dependencies = [layer.realPath for layer in layers] + list(assets)
    outside = [path for path in dependencies
               if not Path(path).resolve().is_relative_to(package.directory)]
    if unresolved or outside:
        raise ValueError(f"Package must be self-contained: unresolved={unresolved}, external={outside}")
    return {"output": str(package.output), "variants": combinations}


def publish(package):
    # Reserve the destination before moving files so competing builds cannot overwrite it.
    target = package.output.parent
    target.mkdir()
    try:
        entry = package.directory / package.output.name
        for child in package.directory.iterdir():
            if child != entry:
                child.rename(target / child.name)
        entry.rename(package.output)
    except Exception:
        shutil.rmtree(target)
        raise
    finally:
        package.temp.cleanup()
