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

The graph prints a JSON report and writes `examples/output/DemoAsset.usda`.
Choose a new output filename to rerun the graph. Existing output files are protected.

To use the visual editor, install it into the same environment, run `nxt ui`,
open `examples/AssembleAsset.nxt`, and execute the **AssembleAsset** node.
Adjust its model, look, asset name, and output attributes to use your own files.

```sh
python -m pip install -e . -r requirements.txt nxt-editor==4.7.0
nxt ui
```

The headless setup was verified on Linux with Python 3.12.

## Assemble and validate a USD asset

The example writes the asset prim, stage metadata, and relative references into
the output root layer. The optional look reference is stronger than the model
reference. Input stages need a valid default prim. Composition errors block
output, while unexpected input units or up axis are reported as warnings.
The graph does not rescale or reorient source geometry.

Run the same workflow without NXT.

```sh
python asset_workflow.py examples/assets/Model.usda examples/output/CustomAsset.usda --name CustomAsset
python asset_workflow.py examples/assets/BrokenModel.usda examples/output/Broken.usda
```

The second command reports a missing reference, exits with status 1, and leaves
no output file.

## Assemble a set

Open `examples/AssembleSet.nxt` and execute **AssembleSet**, or run it headless
from the repository root:

```sh
python -c "import nxt; nxt.execute_graph('examples/AssembleSet.nxt')"
```

The graph takes a JSON placement manifest and writes a new `set.usda` with
`/World` as its default prim and assembly root. Run **AssembleAsset** first to
publish each reusable component with its model and look. Then list the
published asset entry points and their placements:

```json
[
  {"prim_path": "/World/Chair", "asset_path": "assets/chair/chair.usda", "translate": [0, 0, 0]},
  {"prim_path": "/World/Furniture/Table", "asset_path": "assets/table/table.usda", "translate": [150, 0, 0]}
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

report = assemble_asset("model.usda", "output/Asset.usda", "Asset")
```

Keep the Python function signatures and graph inputs and outputs stable when
changing implementation details. Restart NXT after editing a Python module so
the next run loads the updated module.
