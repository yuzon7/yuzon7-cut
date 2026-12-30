# Vertical Event Preset (Optional Example)

This example demonstrates how to customize `resolve-video-workflow` for multi-performer vertical live events (concerts, dance stages, sports events).

## Conventions Demonstrated
1. **Date-First Folder Hierarchy**:
   - Rough cuts: `Exports/Drafts/<YYYYMMDD>/`
   - Masters: `Exports/Masters/<YYYYMMDD>/<category>/` (categories are decided dynamically after footage analysis, e.g. `solo-compilations/`, `full-performances/`, `single-shorts/`).
2. **Single-Performer Compilations**:
   - A solo compilation must contain clips of the same performer only.
3. **Clean De-Numbered Master Filenames**:
   - Strip internal index prefixes (`C01_`, `P01_`, `S01_`) when exporting final masters.
   - Normalize performer aliases using `members.example.json` (copy to `members.json` locally and keep ignored by git).
