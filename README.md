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
  DemoAsset.usd             default prim, class inheritance, payload arc
  DemoAsset_Payload.usd     payload layer with a materials sublayer
  DemoAsset_Materials.usd   look variants and discipline references
  DemoAsset_Geometry.usd    model variants with geometry and UV references
```

The NXT reference stack is **Asset → Look → FX → Rig → Model**. Model owns
geometry and UV inputs. Each discipline contributes individual nodes, with
the visible build sequence starting at **AssembleAsset**, then Model, Rig,
FX, Look, and finally **BuildPackage**.

The graph writes `DemoAsset.usd`, `DemoAsset_Payload.usd`,
`DemoAsset_Materials.usd`, and `DemoAsset_Geometry.usd`. The entry layer
payloads the payload layer. The payload sublayers the material layer, and
the material layer references the contributed discipline layers. Rig and FX
files are authored when inputs are supplied. The rig option puts the asset
under a `SkelRoot` so a pre-authored skeleton and its bindings can compose.
Rig and FX inputs should already contain their USD opinions, such as skin
bindings or volume fields.

For multiple models, pass `manifest_path` on **AssembleAsset**. A manifest can
provide model choices, a UV overlay per model, and per-model shading choices:

```json
{
  "default_model": "Utah",
  "meters_per_unit": 1,
  "models": {
    "Utah": {
      "geo": "geo/UtahTeapot.usd",
      "uv": "geo/UtahUV.usda",
      "looks": {"Ceramic": "looks/UtahCeramic.usda"}
    },
    "Fancy": {
      "geo": {"path": "geo/FancyTeapot.usd", "prim": "/FancyTeapot"},
      "looks": {"Porcelain": "looks/FancyPorcelain.usda"}
    }
  }
}
```

The graph preserves each input's namespace below its source prim. Author UV,
shading, and rig binding opinions against the corresponding geometry paths.
Use relative dependencies inside the manifest directory, or inside the model
directory for the single-model graph inputs. Inputs must use the package's
units and up axis. The graph validates the saved layers and all variant
combinations before moving the entry USD into the new publish directory.

### Rebuild the Working Group Teapot

Point the example at `full_assets/Teapot` from a checkout of
[usd-wg/assets](https://github.com/usd-wg/assets). The script supplies the
original geometry, extracted look contributions, card textures, and bounds
to the same NXT graph.

```sh
python examples/rebuild_teapot.py /path/to/assets/full_assets/Teapot examples/output/Teapot/Teapot.usd
```

The upstream Teapot asset is CC0. See the [Teapot credits](https://github.com/usd-wg/assets/tree/main/full_assets/Teapot)
for the contributions from Chris Rydalch, SideFX, and Poly Haven.

The legacy Python workflow is also available through `asset_workflow.py`.
Its component packaging layout differs from the layered NXT example.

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
