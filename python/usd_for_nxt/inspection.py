"""Inspection and namespace editing utilities."""

from importlib import import_module

from pxr import Sdf, Usd, UsdUtils


def stage_stats(stage):
    return UsdUtils.ComputeUsdStageStats(stage)


def list_module_members(module_name):
    module = import_module(f"pxr.{module_name}")
    print("Module:", module_name)
    for name in dir(module):
        if not name.startswith("_"):
            print("Main Attribute:", name)
            print("Sub List:", [item for item in dir(getattr(module, name)) if not item.startswith("_")])


def apply_namespace_edit(layer, source, operation, *, destination=None, parent=None):
    source = source.GetPath() if isinstance(source, Usd.Prim) else Sdf.Path(source)
    if operation == "remove":
        target = Sdf.Path.emptyPath
    elif operation == "rename":
        target = Sdf.Path(destination)
    elif operation == "reparent":
        target = source.ReplacePrefix(source.GetParentPath(), Sdf.Path(parent))
    else:
        raise ValueError(f"Unknown namespace operation: {operation!r}")

    edit = Sdf.BatchNamespaceEdit()
    edit.Add(source, target)
    if not layer.Apply(edit):
        raise ValueError(f"Could not {operation} {source} in {layer.identifier}")
