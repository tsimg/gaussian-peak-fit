# Changelog

## Unreleased

- **Heights no longer show as 0 on small-valued data.** The component table and the All traces
  table show height to 4 significant figures (whole numbers once ≥ 1000) instead of rounding to an
  integer, which only suited raw counts — net-signal data around 0.02 showed every height as 0.
  χ² and reduced χ² get the same treatment in the Fit statistics panel, the Fit status message and
  `fit_peaks.py`'s summary table and plot titles (unweighted net-signal fits showed them as 0).
- **Full-precision heights and areas in exports.** Export CSV / Copy table (and `fit_peaks.py`'s
  results CSV) write height, area, their 1σ, χ² and reduced χ² at full precision instead of 2–3 decimals.
- **Add in range…: click a peak's top to add it.** A single click now adds a component there, with
  the guess range running from the click out to the nearest local minimum of the smoothed residual
  on each side. Dragging across a feature works as before; the two-click range is gone for this
  mode (Pick from plot still has it).
- **Click-to-add follows the feature, not the noise.** The click range is found on the unsmoothed
  residual with a windowed climb (highest point within ±max(3, n/100) points, repeated) and a walk
  out to each side's minimum that tolerates noise up to 3σ, where σ is estimated from the median
  absolute point-to-point difference. On small, noisy spectra (e.g. 109 points), noise no longer
  stops the climb or the walk early, which had merged neighbouring peaks into one broad one.
- **Noise gate on every new component.** A guess whose height is below 3σ of the residual's noise
  is refused (page and `fit_peaks.py`), so a click on an already-fitted peak's flank no longer splits
  it in two. The click status reads "No feature above the noise there", and a refused add no
  longer leaves an empty Undo step.

## v04 (6 November 2026)

New multi-peak engine, replacing v03's — same-window multi-peak fitting turned out to need a
different foundation, not more patches on the old one (see "Why v03 fails" in `gaussian-peak-fit.md`).

- **Persistent model per trace.** A trace's fit (ranges, background, components) is stored and
  edited directly; fits always start from the current values. The page only refits on a user
  action (Add, Fit, Undo, an edited value, a change of ranges or background order) — it never
  refits just to redraw the plot.
- **Weighted least squares.** Fits minimise Σ((y−f)/σ)², with σ = max(√y, 1) for raw-count data
  (`√y (counts)` weighting) or σ = 1 (unweighted); `Auto` picks counts weighting when every active
  point is a whole number. This is the actual fix for the problem v03 could not solve: a weak
  peak's counting-noise floor is now comparable to a strong peak's, instead of being swamped by its
  absolute residual.
- **Bounded, not neighbour-constrained.** Bounds are physical only — height ≥ 0 for peaks / ≤ 0 for
  dips, centre inside the active span, each half-width between ~1 point and the active span.
  v03's neighbour-midpoint bounds, which could rule out a shoulder or a broad-under-narrow pair,
  are gone.
- **Four shapes, any mix, peaks or dips.** Gaussian, Lorentzian, Pseudo-Voigt, Split Gaussian (was
  "Asymmetric Gaussian"). Each component picks its own shape and sign (peak or dip) — a reflectance
  spectrum's absorption dips, for instance, no longer have to be forced through a positive-only peak.
- **Active ranges, not one window.** A trace can have several active ranges; only the points inside
  them count toward the fit and its statistics, and gaps between ranges are not bridged by the fit
  curve.
- **New ways to add a component**: click-drag a sub-region and guess inside it ("Add in range…"),
  add at the largest residual, or Auto add (repeats the latter while BIC keeps improving). The v03
  seed list, Detect and prominence code are gone — this replaces them.
- **Component table**: one row per component (shape, sign, centre/FWHM/height/area with
  uncertainties, an at-bound flag), click to edit a value or free/freeze a parameter, ✕ to delete.
  Fit statistics panel: χ², reduced χ², R², BIC, points, free parameters, weighting, iterations.
- **Plot**: components, the total fit, the background, and — when weighting is on — a *weighted*
  residual panel (in σ, which is what the fit actually minimises).
- Sessions and CSV exports updated for the new model (one CSV row per component). v01-v03 sessions
  load and migrate automatically: v03's seeded peaks become components guessed within ±(half the
  gap to their neighbours) then fit, under the new engine's weighting; v01/v02 (no seeds) become
  one range with one auto-added peak.
- `python/fit_peaks.py` ported to the same engine and session format; verified against the page to
  a relative 1e-4 or better on every case (single-peak regression, the torch three-peak case, and
  the ErYb eight-dip case) — see `tests/check_web_vs_python.py`.
- Added an MIT `LICENSE`; SPDX headers on `index.html`, `python/fit_peaks.py` and the test script;
  a Licence section in the README.
- Provenance: built from a from-scratch prototype and specification, described in this project's
  own terms (see `gaussian-peak-fit.md`); the solver is standard Levenberg–Marquardt (Levenberg
  1944; Marquardt 1963), not sourced from any other peak-fitting program.

**Fixes from first real use (round 2):**
- **Fixed: Auto add on several components froze the tab for up to ~15 seconds.** The Jacobian
  evaluated the *entire* model (every component) to get the derivative for just one parameter, so
  cost grew with the square of the component count. Since the model is background plus independent
  components, perturbing one parameter only changes the one term it belongs to — every other term
  cancels exactly in the central difference — so the Jacobian now evaluates only that term. Same
  numbers, ~15x faster on an 8-component fit (confirmed against the full regression suite).
- **Fixed: Fit/Add/Auto add/Undo/Clear gave no visible confirmation.** Several of them also set a
  specific status message *before* calling `plotAll()`, which ends by setting its own generic
  "Plotting N trace(s)" — silently overwriting it. All of these now report what happened (reduced
  χ², R², how many components added/cleared) after the plot redraws, not before.
- **Added: changing an existing component's shape.** "Shape for new components" only ever applied
  to the *next* component added — by design, but not what it looks like from the shape buttons
  alone, and there was no way to change one already on the plot without deleting and re-adding it.
  The component editor now has its own Shape dropdown that converts and refits that one component in place.
- **Added: an "All traces" results table** next to Copy table / Export CSV, one row per component
  across every loaded file — the per-trace component table only ever showed the selected trace, so
  there was no single table to export when working with more than one file.

## v03 (6 November 2026)

Web tool only — multi-peak fitting.

- A fit window can now hold more than one peak. All peaks in a window share the current shape and baseline, but each has its own amplitude, centre and width, fitted simultaneously (not one at a time) so overlapping or closely spaced peaks are deconvolved together.
- Peaks tab controls: click each peak's apex in turn (**Add peak**), or let **Detect** seed them automatically from local maxima; **Clear** or a peak's own **✕** removes them. Setting a new window clears the peak list.
- New **Peak components** toggle draws each peak's own curve (dotted) alongside the combined fit, so you can see how the fit splits between overlapping peaks.
- Centre/FWHM labels and guide lines are now drawn per peak. Results panel, results table and Export CSV now report one row per peak (with a Peak # column), alongside the combined fit's R², AIC and window-level figures.
- Verified against a synthetic two-peak trace built from two real torch spectra: a single-peak fit over the combined window gives R²=0.637, the simultaneous 2-peak fit gives R²=0.999 and recovers both known centres to within 0.6 nm.
- Fixed: a peak seeded on a noise-level feature (far weaker than another peak in the same window) could have its centre and width diverge to numerically extreme values during fitting, instead of settling near its seed or correctly reporting a small/negative amplitude. Each peak's centre and width are now confined to its own neighbourhood — the midpoints to its immediate seed-neighbours, or the window edges for the outermost peak — so a weak peak can no longer wander off to help fit a much stronger one elsewhere in the window.
- Fixed: a peak's amplitude could fit negative (a downward dip modelled as a "peak"), which isn't physically meaningful for an emission/reflection feature and let pairs of nearby peaks cancel each other out to overfit noise instead of describing real features. Amplitude is now held at or above zero for every shape, every iteration, like the other bounded parameters.
- Fixed: `Detect` could seed a peak on a small local wiggle sitting on the slope of a much bigger feature — technically higher than its immediate neighbours, but not a real bump. It now requires prominence (height above the deeper of the two valleys on either side, not just height above its immediate neighbours) of at least 10% of the window's tallest feature, the same threshold as before but applied correctly.
- `python/fit_peaks.py` and `tests/check_web_vs_python.py` are unchanged — still single-peak Gaussian-only; porting is deferred.

## v02 (6 November 2026)

Web tool only — peak labels, peak shapes, and plot guide lines.

- Peak labels: adjustable vertical and horizontal offset (10 px steps), adjustable font size, format changed to `centre ± FWHM nm`.
- Peak shape choice, per fit: Gaussian, Lorentzian, pseudo-Voigt (shared-FWHM, fitted mixing η), asymmetric Gaussian (independent blue/red σ), or Auto (fits all four and keeps the lowest AIC). Fitting engine refactored to a shape-agnostic Levenberg–Marquardt solver with a numeric (central-difference) Jacobian, so each new shape needs no hand-derived gradient. FWHM uncertainty for multi-parameter shapes uses the delta method.
- Optional dashed guide lines: a vertical line at the fitted centre, a horizontal line at the fitted FWHM (asymmetric left/right for the asymmetric-Gaussian shape), each with its own on/off toggle. Fixed on this version: under a log-scaled Y axis the two lines were mispositioned (Plotly shapes take raw data values, not the log10-transformed values annotations need).
- Results table, CSV export and README updated for the new shape and AIC columns.
- `python/fit_peaks.py` and `tests/check_web_vs_python.py` are unchanged from v01 — still Gaussian-only; porting the shape choice is deferred.

## v01 (6 November 2026)

First version.

- Web tool (`index.html`) built from Spectra Viewer: same top bar, Files tab, Plot options tab, session format and PNG export. The Process tab is replaced by a Peak fit tab.
- Peak fit tab: per-trace fit window, set by dragging or clicking on the plot, by typing, or automatically from the measured FWHM (Auto, Auto-window all). Gaussian plus a constant, linear or zero baseline. Levenberg–Marquardt fit with 1σ uncertainties from the covariance. Shows windows, fit curves, centre labels and a residual panel. Results table, Copy table (for Excel) and Export CSV.
- Save data CSV exports wavelength, raw, fit and residual per trace. Sessions store fit windows and settings, and Spectra Viewer sessions load directly.
- `python/fit_peaks.py`: command-line batch fitter with the same parser, auto-window rule, model and output columns. Reads and writes session files, and writes optional plots, a data CSV and a session.
- `tests/check_web_vs_python.py`: checks that the page and the script agree.
- Engine checked against `scipy.optimize.curve_fit`: centre, FWHM and their uncertainties agree to better than 10⁻⁴ nm.
