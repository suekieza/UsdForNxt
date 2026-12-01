"""Stage and layer operations."""

from pxr import Sdf, Usd, UsdGeom


def create_stage(path):
    return Usd.Stage.CreateNew(path)


def open_stage(layer_or_path):
    return Usd.Stage.Open(layer_or_path)


def open_layer(path, *, create=False, strict=True):
    if not Usd.Stage.IsSupportedFile(path):
        message = f"Unsupported USD file: {path}"
        if strict:
            raise ValueError(message)
        print(message)
        return None
    layer = Sdf.Layer.FindOrOpen(path)
    if layer:
        return layer
    if create:
        return Sdf.Layer.CreateNew(path)
    raise ValueError(f"Could not open USD layer: {path}")


def save_root_layer(stage):
    stage.GetRootLayer().Save()


def print_root_layer(stage):
    print(stage.GetRootLayer().ExportToString())


def root_path():
    return Sdf.Path.absoluteRootPath


def get_default_prim(stage):
    return stage.GetDefaultPrim()


def set_default_prim(stage, prim):
    return stage.SetDefaultPrim(prim)


def get_prim(stage, path):
    return stage.GetPrimAtPath(path)


def get_axis(stage):
    return UsdGeom.GetStageUpAxis(stage)


def set_axis(stage, axis):
    return UsdGeom.SetStageUpAxis(stage, getattr(UsdGeom.Tokens, axis))


def get_meters_per_unit(stage):
    return UsdGeom.GetStageMetersPerUnit(stage)


def set_meters_per_unit(stage, meters):
    return UsdGeom.SetStageMetersPerUnit(stage, float(meters))


def has_authored_units(stage):
    return UsdGeom.HasAuthoredMetersPerUnit(stage)
