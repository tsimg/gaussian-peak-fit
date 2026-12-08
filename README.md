# Gaussian Peak Fit

A self-contained, browser-based tool for fitting peaks (or dips) to spectra. Load one or more spectra, mark the active range(s) around the feature(s) of interest, and read off the central wavelength and FWHM with uncertainties. A trace can hold more than one component — overlapping or widely separated features are fitted together in one weighted model rather than one at a time, so a strong peak and a much weaker one in the same spectrum don't have to be fitted separately to both come out right.

The file loading, plot options, session format and export follow [Spectra Viewer](https://github.com/tsimg/spectra-plot), so the two tools work the same way and share session files.

Built with [Plotly.js](https://plotly.com/javascript/) by Georgios Tsiminis 2026.

---

## Getting started

Run it from your browser window by clicking on https://tsimg.github.io/gaussian-peak-fit/.

OR, download `index.html` and open it in your browser.

A typical session:

1. Load your spectra in the **Files** tab.
2. Open the **Peak fit** tab. For each trace, add an active range — **Auto window**, **⊕ Pick from plot** (drag across the peak), or type λ start/end and **Add typed range**.
3. Add a component: **Add at largest residual** for the obvious peak, **Add in range…** for a specific feature, or **Auto add** for a quick first pass. Switch **Weighting** to √y (counts) — or leave it on Auto for raw-count data — before adding a feature much weaker than another one already in the model.
4. Read the results in **Fit statistics** and the component table, then **Copy table** into Excel or **Export CSV**.

For batches, or to check results outside the browser, use the Python script in `python/` (see [Python batch tool](#python-batch-tool)). It gives the same numbers as the page and reads and writes the same session files.

---

## Loading files

Spectra files can be loaded in two ways:

- **Click the drop zone** in the Files tab to open a file picker. Multiple files can be selected at once.
- **Drag and drop** one or more files directly onto the drop zone.

Accepted formats are plain-text tabular files: `.txt`, `.csv`, `.tsv`, `.dat`, or any file containing whitespace- or delimiter-separated numeric columns. The viewer auto-detects the delimiter and the row at which data begins, so most files will load correctly without any manual configuration.

---

## Interface overview

The interface has three main areas:

- **Top bar**: app title, status messages, and global action buttons (theme toggle, replot, save/load session, save data CSV, save PNG)
- **Sidebar**: all controls, split into three tabs: **Files**, **Plot options**, and **Peak fit**. The sidebar can be resized by dragging its right edge, or hidden entirely using the **‹** collapse button on its border.
- **Plot area**: the interactive Plotly chart, which fills all remaining space.

---

## Files tab

### File list

Loaded files appear as cards in the file list. Each card shows the filename and the current trace name (legend entry).

- **Click** a card to select it and load its settings into the File settings panel below.
- **Double-click the trace name** to rename it inline. Press **Enter** or click away to confirm; press **Escape** to cancel. The plot legend updates immediately.
- **Click the colour swatch** (small square on the left of each card) to open a colour picker and change the trace colour. The plot updates immediately.
- **Drag** a card by its grip handle (three horizontal lines, visible on hover) to reorder the traces. The legend order in the plot matches the list order.
- **Remove** — removes the currently selected file.
- **Clear all** — removes all loaded files.

### File settings

These settings apply to whichever file is currently selected in the list. After changing any setting, press **Apply** to update the plot. Use **Preview** to refresh the data preview without replotting.

| Setting | Description |
|---|---|
| **Trace name** | The label shown in the plot legend for this file. Can also be edited inline in the file list. |
| **Skip N lines** | Number of lines to discard from the top of the file before parsing begins. Useful for skipping instrument metadata or comment blocks. Auto-detected on load. |
| **Delimiter** | Column separator used in the file. **Auto** detects the most consistent delimiter from the first few rows. Options: Auto, Tab, Comma, Semicolon, Whitespace. |
| **X column** | Which parsed column to use as the X axis (e.g. wavelength). |
| **Y column** | Which parsed column to use as the Y axis (e.g. intensity). |
| **X min trim / X max trim** | Restrict the plotted range of this trace to a sub-range of its X data. Use **Full range** to reset both values to the data's actual extent. |
| **First remaining line is header** | Tick this if the first non-skipped line contains column names rather than data. The column selectors will then show those names instead of `col_0`, `col_1`, etc. |
| **Show this trace** | Untick to hide this trace from the plot without removing it from the file list. |
| **Plot on right Y-axis** | Assigns this trace to a second, independent Y axis on the right side of the plot. Useful for overlaying spectra with very different intensity scales without normalising. |

### Data preview

Shows the first 20 rows of the parsed table for the selected file, reflecting current Skip, Delimiter, and Header settings. Useful for diagnosing parsing problems before hitting Apply.

---

## Plot options tab

### Labels

| Field | Description |
|---|---|
| **Plot title** | Text shown above the plot. Also used as the base filename when saving a PNG or session. |
| **X-axis label** | Label on the horizontal axis. |
| **Left Y-axis label** | Label on the left vertical axis. Automatically replaced with "Normalised intensity (0–1)" when normalisation is on. |
| **Right Y-axis label** | Label on the right vertical axis, shown only when at least one trace is assigned to the right axis. Displayed rotated top-to-bottom. |

### Font sizes

Independent size controls (in points) for:

| Field | Affects |
|---|---|
| **Title** | The plot title |
| **Axis labels** | The X-axis, left Y-axis, and right Y-axis labels |
| **Tick labels** | The numbered tick marks on all axes |
| **Legend** | The legend entries |

### Trace style

| Setting | Description |
|---|---|
| **Line width** | Thickness of all trace lines in pixels. |
| **Normalise** | When on, every trace is independently scaled to the 0–1 range before plotting. This applies globally across all traces regardless of which Y axis they are on. The Y-axis label updates automatically. |
| **Markers** | When on, individual data points are shown as circles on top of each line. |

### Axes

| Toggle | Description |
|---|---|
| **Log X** | Switches the X axis to a logarithmic scale. |
| **Log Y** | Switches both Y axes to a logarithmic scale. |
| **Frame** | Draws a complete bounding box around the plot area (mirrors ticks on all four sides). Not available when a right Y axis is active. |

### Global X trim

Overrides per-file X trim settings and applies a single X range to all visible traces at once.

| Setting | Description |
|---|---|
| **Apply to all traces** | Toggle button. When on, the Min/Max values below are applied to every trace instead of each file's individual trim settings. When first enabled, the values are pre-filled from the currently selected file. |
| **Min / Max** | The global X trim boundaries. |

### Legend

**Position** — controls where the legend is placed relative to the plot. Options: top right, top left, bottom right, bottom left, right, left, middle right, middle left.

### Layout & export

| Setting | Description |
|---|---|
| **Aspect ratio** | Constrains the plot to a fixed width-to-height ratio using CSS. Options: free (fills available space), 1:1, 4:3, 16:9, 3:2, 21:9. |
| **Export scale** | Resolution multiplier for PNG export. 2× produces an image twice the screen pixel dimensions; 4× is suitable for print. |

---

## Peak fit tab

Each trace has its own **model**: a shared background plus a list of components (peaks or dips), fitted over one or more active ranges. The model is persistent — it holds its current values between edits, and only actually re-fits when you ask it to (Add, Fit, Auto add, Undo, an edited value, or a change to the ranges, background order or weighting). The **Trace** selector at the top of the tab and the selected card in the Files tab are the same selection.

### Active ranges

Only points inside an active range count toward the fit and its statistics; everything else is ignored, not just dimmed.

| Control | Description |
|---|---|
| **Trace** | The trace whose ranges and components you are editing. Also selects it in the Files tab. |
| **λ start / λ end + Add typed range** | Type a range and add it. |
| **⊕ Pick from plot** | Drag across a region, or click once at the start and once at the end, to add it as a range. Press **Escape** to cancel. |
| **Auto window** | Adds one range: the tallest point in the trace ± the width (in multiples of its measured FWHM) typed next to the button. A convenience for a trace with one obvious feature. |
| **Clear all ranges** | Removes every range (and so every component) for the selected trace. |
| **✕ next to a range** | Removes just that one range. |

A trace can have several ranges — e.g. one around a main peak and a separate one around a weak feature far away in wavelength — so each gets its own appropriately-scaled fit rather than sharing one background across a span that doesn't suit either.

### Model

| Control | Description |
|---|---|
| **Shape for new components** | Gaussian, Lorentzian, Pseudo-Voigt (shared half-width, fitted mixing η) or Split Gaussian (independent blue/red half-widths, for a one-sided tail). Applies to the *next* component you add — existing ones keep their own shape. |
| **Feature type** | Peaks (height ≥ 0) or Dips (height ≤ 0), for the next component you add. Use Dips for absorption features on a reflectance/transmission continuum. |
| **Background order** | None, Constant, Linear, Quadratic or Cubic, fitted over the active ranges. |
| **Weighting** | **Auto** (the default) uses counting-statistics weights (σ = √y) when every active point is a whole number (raw counts), otherwise none; **√y (counts)** and **None** force one or the other. The panel below the dropdowns says which was actually used. |

Weighting matters more than it looks: with a strong and a weak feature in the same ranges, unweighted least squares lets the strong one's own fit error (no shape is ever perfectly right) swamp the weak feature entirely. √y weighting puts both on a comparable footing, since it judges each point's error against its own counting noise rather than the dataset's biggest number.

### Components

| Control | Description |
|---|---|
| **⊕ Add in range…** | Click a peak's top, or drag across a sub-region. A click finds the top of the feature nearest the click, then takes the range out to the nearest local minimum of the residual on each side (ignoring noise-level wiggles); a click where nothing stands above the noise (3σ) is refused with "No feature above the noise there"; either way the model guesses one component from the residual inside it, fits that component alone, then fits everything that's free. The best way to add a weak feature you can see but Auto add might miss or misplace. |
| **Add at largest residual** | Same guess-then-fit, searched over the whole active span — finds whatever the model least explains right now. |
| **Auto add, up to N** | Repeats "Add at largest residual" while BIC keeps improving by a meaningful margin, up to N components. A convenience, not a substitute for looking at the plot — see Known limits below. |
| **Fit** | Re-fits every free parameter from the current values. |
| **Undo** | Reverts the last Add/Fit/Auto add/Clear/delete/edit. |
| **Clear** | Removes every component (keeps the ranges). |

The component table lists one row per component (shape, centre ± 1σ, FWHM, height to 4 significant figures — a ⚠ marks one with a parameter sitting at its bound). Click a row to open its editor below the table: a **Shape** dropdown that converts *this* component and refits it (unlike "Shape for new components" above, which only affects the next one you add), then every raw parameter (height, centre, half-width(s), and η for Pseudo-Voigt) with an editable value and a **free** checkbox — unchecking it freezes that parameter at its current value for the next Fit. A manually edited value shows no uncertainty until the next Fit.

### Show on plot

| Toggle | What it shows |
|---|---|
| **Ranges** | A shaded band over each active range, in the trace's colour. The selected trace's bands are stronger. |
| **Total fit** | Background plus every component, dashed, across each active range (gaps between ranges are not bridged). |
| **Components** | Each component's own curve, dotted, so you can see how the total splits between overlapping features. No effect with only one component. |
| **Background** | The fitted background alone, dash-dot. |
| **Centre labels** | `centre ± FWHM nm` above each component. **Label offset X/Y** move it clear of the trace (10 px per click/arrow; type a value for finer control), **Label font size** sets its point size. |
| **Residuals** | A panel under the plot for the selected trace: data minus the total fit, in σ (**weighted residual**) when weighting is on, in counts otherwise. Structure here (an S-shape, a hump) means the model is a poor match for the data. |
| **Fits in legend** | Adds the total-fit curves to the legend, for exported figures. |
| **Selected only** | Shows ranges, fits and labels for the selected trace only. Useful when traces overlap. |

### Fit statistics

The panel reports, for the selected trace: weighting used, χ² and reduced χ² (4 significant figures), R², BIC, points and free parameters, LM iterations, and the number of components — plus a warning if any parameter is at its bound. Below it, an **All traces** table lists every fitted component across every loaded file, so there's always one table to look at (and export) even when working with more than one trace; click a row to select that trace.

- **Copy table** copies every trace's component rows as tab-separated text that pastes straight into Excel.
- **Export CSV** downloads the same table: one row per component — trace, sign (peak/dip), shape, centre, FWHM, height, area (each with 1σ where applicable; height and area at full precision), an at-bound flag, the weighting used, and that trace's χ², reduced χ² (both at full precision), R², BIC, points and free-parameter count.

---

## Top bar actions

| Button | Description |
|---|---|
| **☀ Light / 🌙 Dark** | Toggles between light and dark themes for both the UI and the plot. Light mode is the default. |
| **↺ Replot** | Forces a full redraw of the plot. |
| **↓ Save session** | Downloads a `.json` file with all loaded file contents, per-file settings (including each trace's peak fit model), plot options and Peak fit settings. |
| **↑ Load session** | Restores a saved session. Spectra Viewer session files load too: their spectra and plot settings come across, and their Process settings are ignored. |
| **↓ Save data CSV** | Exports, for each visible trace, wavelength, raw counts, the fitted curve (inside the window) and the residual. |
| **↓ Save PNG** | Exports the current plot as a PNG at the resolution set by the Export scale option. |

---

## Tips

**Higher diffraction orders** — a grating spectrometer shows a weaker copy of each peak at 2λ (and sometimes 3λ). Auto window keeps to the first-order peak by default, because it's the tallest; include a second-order peak deliberately with its own range if you want it fitted too (see weighting, below).

**A strong and a weak feature together need √y weighting** — with Weighting set to None (or a non-count dataset, where Auto resolves to None), a dominant peak's own residuals can be larger than an entire weak feature elsewhere in the same ranges, so the weak component ends up absorbing that residual structure instead of fitting its real local bump. Switch Weighting to **√y (counts)** (or leave it on Auto for raw-count data) before adding the weak component — it puts both features on a comparable footing. If a component still won't fit cleanly after that (e.g. because the background can't describe such a wide span at once — see Known limits), give the weak feature its own narrower range, or its own trace copy from the Files tab.

**Window size matters for asymmetric peaks** — LED emission is rarely a perfectly symmetric line. With a long red tail, a wider range pulls the fitted centre redwards and broadens the FWHM; a Split Gaussian or Pseudo-Voigt component tracks the real shape far better than a plain Gaussian. For a set of sources, use the same range width for all of them and check the residual panel.

**Background order** — if the range edges sit at different heights (e.g. on a tail), Linear usually gives a better R² and a flatter residual than Constant. Prefer the lowest order that leaves no structure in the residual — a high order can trade off against a real component instead of just describing the continuum (see Known limits).

**Zooming while you work** — the plot keeps your zoom when you change ranges or toggles. Double-click the plot to reset it.

**Fitting overlapping peaks** — add a range that covers every peak you want fitted together first (Pick from plot, Auto window, or type λ start/end), then use Add in range, Add at largest residual, or Auto add. Adding components before the range covers them all gives poor initial guesses and a messier fit.

**Known limits** — Auto add can spend extra components on a strong peak's own shape mismatch before it reaches a weak feature elsewhere; add the weak one by range instead of relying on Auto add alone. A high background order (quadratic/cubic) can trade off against a real, broad component — prefer the lowest order that leaves the residual flat. Reflectance/absorption features are dips on a continuum: fit them as Dips, not as peaks in the gaps between them.

---

## Python batch tool

`python/fit_peaks.py` fits spectra from the command line with the same engine, session format and output columns as the page — ported from the same specification, not a parallel re-implementation, so the two agree by construction. `tests/check_web_vs_python.py` checks this directly (last run: worst relative difference below 1e-9; heights and areas are compared at full precision).

### Install

```
pip install -r python/requirements.txt
```

Only numpy is required; matplotlib is needed only for `--plots`.

### Usage

```
python python/fit_peaks.py INPUTS [options]
```

`INPUTS` can be spectrum files (`.csv .txt .tsv .dat`), folders, wildcards such as `data/*.csv` (expanded by the script, so they work in Windows shells), or session `.json` files saved from this page or from Spectra Viewer.

Without a session, each spectrum gets one range (Auto window) and one auto-added Gaussian component — the simple default. A session's own ranges, background, weighting and components are used as saved; `--baseline`/`--weighting` only apply where a spectrum has no session model (or with `--refit-auto`).

| Option | Description |
|---|---|
| `-o FILE` | Results CSV. Default `peak_fit_results.csv`. One row per component: trace, sign, shape, centre/FWHM/height/area with 1σ, at-bound flag, weighting, fit statistics, plus `Source file`, `Range source` and `Warnings`. |
| `--baseline constant\|linear\|none` | Background order when no session model applies. Default constant. |
| `--weighting auto\|poisson\|none` | Weighting when no session model applies. Default auto (√y for raw-count data). |
| `--window START END` | One active range (nm) for every spectrum. |
| `--windows FILE` | Per-spectrum ranges from a CSV with rows `file,start,end`. `file` can be the file name, its stem, or the trace name. |
| `--auto-width K` | Auto range half-width in multiples of the measured FWHM. Default 1.5. |
| `--search START END` | Look for the auto-range peak only within this range. Use when a higher-order or unrelated peak is taller. |
| `--refit-auto` | Ignore ranges/components stored in sessions and auto-window a single peak instead. |
| `--trim MIN MAX` | X trim applied before fitting. |
| `--xcol`, `--ycol` | Columns to use: index from 0, or header name. Default 0 and 1. Sessions use their stored columns. |
| `--fits-csv FILE` | Also write wavelength, raw, fit and residual per spectrum (the page's Save data CSV). |
| `--plots FOLDER` | Also save a PNG per spectrum (data, ranges, fit, residuals). |
| `--log-y` | Log intensity axis in the plots. |
| `--session-out FILE` | Also write a v04 session holding the spectra and models, to open in the page with **↑ Load session**. |
| `-q` | No summary table on screen. |

Range priority, highest first: `--window`, then `--windows`, then a session's own model, then auto.

### Examples

```
python python/fit_peaks.py D:\data\20261104 --baseline linear --plots plots
python python/fit_peaks.py session.json -o results.csv
python python/fit_peaks.py data/*.csv --search 240 400 --session-out check.json
```

A useful loop: build the model by eye in the page, **↓ Save session**, then re-run that session in Python whenever you need the numbers again. Or fit a whole folder in Python with `--session-out`, and open the session in the page to inspect any fit that looks wrong.

The exit code is 0 when every spectrum has at least one fitted component, 1 otherwise, so the script can be used in other batch jobs.

---

## Folder layout

| Path | Contents |
|---|---|
| `index.html` | The web tool. This is the file GitHub Pages serves. |
| `python/fit_peaks.py` | Command-line batch fitter. |
| `python/requirements.txt` | Python dependencies. |
| `tests/check_web_vs_python.py` | Drives the page in a headless browser (single-peak regression, plus the torch and ErYb cases when given their files), exports results, runs `fit_peaks.py` on the same models and compares every column. Needs `pip install playwright` and `python -m playwright install chromium`. |
| `LICENSE`, `CHANGELOG.md` | MIT licence text; version history. |

The repository holds no data. `.gitignore` keeps spectra, sessions, result files and the `dev/` working prompt/prototype out.

---

## Technical notes

- Fitting is bounded Levenberg–Marquardt (Levenberg 1944; Marquardt 1963), minimising Σ((y−f)/σ)² over the points inside the active ranges, with σ = max(√y, 1) for counting-statistics weighting or 1 for none.
- Uncertainties are 1σ from S/(n−k)·(JᵀJ)⁻¹ on the free, non-pinned parameters; a parameter at a bound is reported "at bound", not as a number. FWHM and area uncertainties use the delta method, since they can mix two correlated parameters (e.g. a Split Gaussian's two half-widths).
- Runs entirely in the browser. No data is sent to any server.
- Requires an internet connection on first load to fetch Plotly.js and the IBM Plex fonts from CDNs. Once loaded, the page functions offline until refreshed.
- The HTML file is self-contained apart from the two CDN dependencies and can be committed as a single file to a repository.

### Relationship to Spectra Viewer

This tool is Spectra Viewer with the Process tab replaced by a Peak fit tab. The fit code sits in clearly marked blocks (`Peak fit helpers`, `Gaussian fitting engine`, `Peak fit: ranges, total/background/component curves…` inside `plotAll`, and `Peak fit tab event handlers`), and each file's model is stored as `fitModel` (ranges, weighting, background, components) on the file entry, so the tab can be added to Spectra Viewer as a fourth tab later.

---

## Licence

MIT — see `LICENSE`. Plotly.js (MIT) and the IBM Plex fonts (SIL Open Font License) are loaded from CDNs at runtime and are not part of this repository. `python/fit_peaks.py` uses numpy (and matplotlib, only for `--plots`), installed separately (see `python/requirements.txt`); they are not bundled either.

---

*Georgios Tsiminis, 2026*
