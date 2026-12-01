"""References, payloads, sublayers and variants."""

from pxr import Usd, UsdGeom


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
