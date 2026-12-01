"""Prim authoring and attribute operations."""

from pxr import Kind, Sdf, Usd, UsdGeom


def define_prim(stage, path, type_name):
    return stage.DefinePrim(path, type_name)


def override_prim(stage, path):
    return stage.OverridePrim(path)


def define_geometry(stage, path, schema_name):
    return getattr(UsdGeom, schema_name).Define(stage, path)


def set_purpose(prim, purpose):
    return prim.CreatePurposeAttr().Set(getattr(UsdGeom.Tokens, purpose))


def property_names(prim):
    return prim.GetPropertyNames()


def get_attribute(prim, name):
    attribute = prim.GetAttribute(name)
    if not attribute:
        raise ValueError(f"Attribute {name!r} was not found on {prim.GetPath()}")
    return attribute


def read_attribute(prim, name):
    attribute = get_attribute(prim, name)
    return attribute, attribute.Get()


def write_attribute(prim, name, value):
    attribute = get_attribute(prim, name)
    if not attribute.Set(value):
        raise ValueError(f"Could not set attribute {name!r}")
    return attribute


def create_class(stage, root, name):
    return stage.CreateClassPrim(root.AppendChild(name))


def add_inherit(prim, class_prim):
    return prim.GetInherits().AddInherit(class_prim.GetPath())


def add_specialize(prim, specialize_prim):
    return prim.GetSpecializes().AddSpecialize(specialize_prim.GetPath())


def remove_specialize(prim, specialize_prim):
    return prim.GetSpecializes().RemoveSpecialize(specialize_prim.GetPath())


def model_api(prim):
    return Usd.ModelAPI(prim)


def set_kind(model, kind):
    prefix = "Kind.Tokens."
    if isinstance(kind, str) and kind.startswith(prefix):
        kind = getattr(Kind.Tokens, kind[len(prefix):])
    return model.SetKind(kind)


def set_asset_name(model, name):
    return model.SetAssetName(name)


def set_asset_version(model, version):
    return model.SetAssetVersion(version)


def set_asset_identifier(model, identifier):
    return model.SetAssetIdentifier(Sdf.AssetPath(identifier))


def set_payload_dependencies(model, paths):
    return model.SetPayloadAssetDependencies(Sdf.AssetPathArray([Sdf.AssetPath(path) for path in paths]))


def create_attribute(prim, name, type_name, custom=True):
    """Declare a typed attribute in the current edit target."""
    value_type = Sdf.ValueTypeNames.Find(type_name)
    if not value_type:
        raise ValueError(f"Unknown USD attribute type: {type_name!r}")
    existing = prim.GetAttribute(name)
    if existing and existing.GetTypeName() != value_type:
        raise ValueError(f"Attribute {name!r} already has type {existing.GetTypeName()}")
    attribute = prim.CreateAttribute(name, value_type, custom)
    if not attribute:
        raise RuntimeError(f"Could not create attribute {name!r} on {prim.GetPath()}")
    return attribute


def set_visibility_in_layer(stage, layer, prim, visibility):
    """Author visibility and restore the stage's exact prior edit target."""
    from .stages import local_edit_target

    if visibility not in (UsdGeom.Tokens.inherited, UsdGeom.Tokens.invisible):
        raise ValueError(f"Invalid visibility token: {visibility!r}")
    if not prim or prim.GetStage() != stage or not UsdGeom.Imageable(prim):
        raise ValueError("Visibility requires an imageable prim on the given stage.")
    with Usd.EditContext(stage, local_edit_target(stage, layer)):
        return write_attribute(prim, "visibility", visibility)
