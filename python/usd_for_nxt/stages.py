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


def get_edit_target(stage):
    """Return the current edit target, including its path mapping."""
    return stage.GetEditTarget()


def local_edit_target(stage, layer):
    """Resolve a layer in the stage's local layer stack to an edit target."""
    if not layer or not stage.HasLocalLayer(layer):
        raise ValueError("The edit layer must belong to the stage's local layer stack.")
    if not layer.permissionToEdit:
        raise ValueError(f"Layer does not allow editing: {layer.identifier}")
    return stage.GetEditTargetForLocalLayer(layer)


def set_edit_target(stage, layer):
    """Set the target to a local layer and return the previous target."""
    previous = get_edit_target(stage)
    stage.SetEditTarget(local_edit_target(stage, layer))
    return previous


def save_layer(layer):
    """Save only the specified file-backed layer."""
    if not layer or layer.anonymous:
        raise ValueError("Saving requires a file-backed layer.")
    if not layer.Save():
        raise RuntimeError(f"Could not save layer: {layer.identifier}")
