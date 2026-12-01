"""References, payloads, sublayers and variants."""

from pxr import Sdf, Usd, UsdGeom


def add_payload(prim, source_stage, position):
    return prim.GetPayloads().AddPayload(
        assetPath=source_stage.GetRootLayer().identifier,
        primPath=prim.GetPath(),
        position=getattr(Usd, f"ListPosition{position}OfPrependList"),
    )


def add_reference(prim, source_stage, position):
    return prim.GetReferences().AddReference(
        assetPath=source_stage.GetRootLayer().identifier,
        primPath=prim.GetPath(),
        position=getattr(Usd, f"ListPosition{position}OfPrependList"),
    )


def add_sublayer(stage, target_layer, source_layer):
    if not stage.HasLocalLayer(source_layer):
        target_layer.subLayerPaths.append(source_layer.identifier)


def add_variant_set(prim, name):
    return prim.GetVariantSets().AddVariantSet(name)


def add_variant(variant_set, name):
    return variant_set.AddVariant(name)


def select_variant(variant_set, name):
    return variant_set.SetVariantSelection(name)


def variant_edit_context(variant_set):
    return variant_set.GetVariantEditContext()


def describe_variants(prim):
    sets = prim.GetVariantSets()
    names = sets.GetNames()
    selections = {name: sets.GetVariantSet(name).GetVariantSelection() for name in names}
    options = {name: sets.GetVariantSet(name).GetVariantNames() for name in names}
    return names, selections, options


def clear_display_color(stage, path):
    color = UsdGeom.Gprim.Get(stage, path).GetDisplayColorAttr()
    color.Clear()
    return color


def set_variant_color(variant_set, attribute, rgb):
    with variant_edit_context(variant_set):
        attribute.Set([rgb])


def _external_arc(asset_path, source_prim_path, position, operation):
    if not asset_path:
        raise ValueError("Provide an external asset path.")
    path = Sdf.Path(source_prim_path) if source_prim_path else Sdf.Path.emptyPath
    if source_prim_path and not path.IsAbsoluteRootOrPrimPath():
        raise ValueError("The source must be an absolute prim path.")
    if path == Sdf.Path.absoluteRootPath:
        raise ValueError("The pseudo-root cannot be used as the source prim.")
    return operation(assetPath=asset_path, primPath=path, position=position)


def add_reference_path(prim, asset_path, source_prim_path="", position=Usd.ListPositionBackOfPrependList):
    """Author a reference onto a prim at the current edit target."""
    return _external_arc(asset_path, source_prim_path, position, prim.GetReferences().AddReference)


def add_payload_path(prim, asset_path, source_prim_path="", position=Usd.ListPositionBackOfPrependList):
    """Author a payload onto a prim at the current edit target."""
    return _external_arc(asset_path, source_prim_path, position, prim.GetPayloads().AddPayload)


def add_sublayer_path(layer, asset_path, index=None):
    """Author a sublayer path, keeping the position of an existing entry."""
    if not asset_path or asset_path in (layer.identifier, layer.realPath):
        raise ValueError("Provide a sublayer path distinct from the parent layer.")
    paths = layer.subLayerPaths
    if asset_path in paths:
        return False
    if index is None:
        paths.append(asset_path)
    else:
        if not 0 <= index <= len(paths):
            raise IndexError("Sublayer index is outside the layer list.")
        paths.insert(index, asset_path)
    return True
