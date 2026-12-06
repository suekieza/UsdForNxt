# UsdForNxt

NXT graphs for working with OpenUSD stages, geometry, variants, metadata, and composition.

## Quickstart

From the repository root, create and activate a Python 3.12 virtual environment.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

Install the headless dependencies and run the asset assembly graph.

```sh
python -m pip install -e . -r requirements.txt
python -c "import nxt; nxt.execute_graph('examples/AssembleAsset.nxt')"
```

The graph prints a JSON report and writes a component package under
`examples/output/DemoAsset/`. Choose a new package directory to rerun the graph.
Existing output files are protected.

To use the visual editor, install it into the same environment, run `nxt ui`,
open `examples/AssembleAsset.nxt`, and execute the **AssembleAsset** node.
Adjust its model, look, asset name, and output attributes to use your own files.

```sh
python -m pip install -e . -r requirements.txt nxt-editor==4.7.0
nxt ui
```

The headless setup was verified on Linux with Python 3.12.

## Publish a component asset

The asset graph publishes a component package following the
[USD Working Group asset structure guidelines](https://github.com/usd-wg/assets/blob/main/docs/asset-structure-guidelines.md).
That document is the source of the conventions used here; this repository
implements the conventions without copying the upstream guide.

### Credits

Asset terminology and package conventions are credited to the USD Working
Group's [Guidelines for Structuring USD Assets](https://github.com/usd-wg/assets/blob/main/docs/asset-structure-guidelines.md).

```text
DemoAsset/
  DemoAsset.usd       default-prim component, class inheritance, payload arc
  payload.usd         component root and role-layer composition
  geo/geo.usd         crate layer with the geometry scope
  mtl/mtl.usd         crate layer with materials and their bindings
```

The root prim is an Xform with component kind, assetInfo, and inheritance from
`/__class__/DemoAsset`. Heavy contents sit behind `payload.usd`; that layer
composes the geometry and material role layers. The package uses relative paths
so it can move as a directory. The model and optional look inputs are composed
at one root before their prims are organized into `geo` and `mtl`, which keeps
material binding targets aligned with the geometry namespace. Material bindings
and shaders live in the stronger `mtl` layer, while geometry remains in `geo`.
Resolvable file assets such as textures are copied into `mtl/maps` or `geo/data`
and rebased to relative paths; unresolved resolver dependencies are reported.
All published layers use the crate `.usd` format. Input stages need a valid default prim.
Composition errors block output; unexpected input units or up axis are reported
as warnings, and the graph does not rescale or reorient source geometry.

Run the same workflow without NXT.

```sh
python asset_workflow.py examples/assets/Model.usda examples/output/CustomAsset/CustomAsset.usd --name CustomAsset
python asset_workflow.py examples/assets/BrokenModel.usda examples/output/Broken/Broken.usd --name Broken
```

The second command reports a missing reference, exits with status 1, and leaves
no output file.

## Assemble a set

Open `examples/AssembleSet.nxt` and execute **AssembleSet**, or run it headless
from the repository root:

```sh
python -c "import nxt; nxt.execute_graph('examples/AssembleSet.nxt')"
```

The graph takes a JSON placement manifest and writes a new `set.usd` with
`/World` as its default prim and assembly root. The assembly root inherits from
`/__class__/World`; intermediate namespace parents use group kind. Run
**AssembleAsset** first to publish each reusable component. The set graph accepts
published components and assemblies, then references their entry points:

```json
[
  {"prim_path": "/World/Chair", "asset_path": "assets/chair/chair.usd", "translate": [0, 0, 0]},
  {"prim_path": "/World/Furniture/Table", "asset_path": "assets/table/table.usd", "translate": [150, 0, 0]}
]
```

Input paths are relative to the manifest. Published references are relative
to the set layer. `translate` is optional and uses stage units (centimeters
for the default Y-up setup). The graph preserves the asset's own transform
ops and puts placement in the set layer. Intermediate prims are groups.
As with the asset graph, composition errors prevent publication and existing
output files are protected.

## Node library

See [the node reference and original examples](Example.md). **OpenExisting**
opens a USD layer and reports failure. **CreateNew** creates a stage.
**OpenOrFind** retains the open-or-create behavior used by older graphs.

The inspection and conversion nodes require the corresponding OpenUSD tools
on PATH. For `usdview`, use a full OpenUSD build with imaging and its UI
dependencies.

## Python library

The editable install exposes `usd_for_nxt` from `python/usd_for_nxt/`.
NXT nodes import these modules and pass graph attributes as arguments. You can
also import them from a regular Python process with OpenUSD installed.

```python
from usd_for_nxt.asset_workflow import assemble_asset

report = assemble_asset("model.usda", "output/Asset/Asset.usd", "Asset")
```

Keep the Python function signatures and graph inputs and outputs stable when
changing implementation details. Restart NXT after editing a Python module so
the next run loads the updated module.
