"""Run inside Fusion after reconstructing the input as a solid."""

import re
from pathlib import Path

import adsk.core
import adsk.fusion


def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    design = adsk.fusion.Design.cast(app.activeProduct)
    if not design:
        raise ValueError("Open a reconstructed design first")
    case, cancelled = ui.inputBox(
        "Case ID for " + app.activeDocument.name, "Assisted STEP export", "001-stl"
    )
    if cancelled:
        return
    if not re.fullmatch(r"[0-9]{3}-(stl|npy|scan|xyz)", case):
        raise ValueError("Invalid case")
    dialog = ui.createFolderDialog()
    dialog.title = "Choose outputs root"
    if dialog.showDialog() != adsk.core.DialogResults.DialogOK:
        return
    dest = Path(dialog.folder) / case
    dest.mkdir()
    pending = dest / "export.step"
    manager = design.exportManager
    if (
        not manager.execute(manager.createSTEPExportOptions(str(pending)))
        or not pending.stat().st_size
    ):
        raise RuntimeError("Export failed. Convert the mesh into a BRep first.")
    pending.rename(dest / "model.step")
    ui.messageBox("Assisted STEP export complete for " + case)
