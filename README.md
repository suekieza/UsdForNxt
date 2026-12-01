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
