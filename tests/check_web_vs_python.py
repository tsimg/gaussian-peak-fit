#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Georgios Tsiminis
"""
check_web_vs_python.py: confirm that index.html and python/fit_peaks.py give the same results.

Three checks:
  D. Single-peak regression: a folder of spectra, Auto window then Add at largest residual (one
     Gaussian), unweighted, background order 0/1/none — the same web vs Python comparison as v01,
     now through the v04 engine.
  A. Torch 320: background order 0, Gaussian, ranges 300-340/400-480/600-680 nm, sqrt(y) weights.
  B. ErYb reflection: 745-900 nm, unweighted, linear background, dips, Gaussian, Auto add.

A and B need their own data files (not part of this repository) and are skipped if not given.
Run this after changing either the page or the script.

    python tests/check_web_vs_python.py path/to/spectra_folder
    python tests/check_web_vs_python.py path/to/spectra_folder \\
        --torch path/to/UVTorch_New_320.csv --eryb path/to/ErYb-14_..._Reflection__0__8.txt

Needs: numpy, playwright (pip install playwright, then: python -m playwright install chromium).
Option --plotly-js FILE serves Plotly from a local file instead of the CDN (for offline use).
"""
import argparse, csv, json, os, subprocess, sys, tempfile, pathlib

try:
    sys.stdout.reconfigure(encoding='utf-8')   # so sigma/squared/middle-dot print on a cp1252 console
except AttributeError:
    pass

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / 'index.html'
SCRIPT = ROOT / 'python' / 'fit_peaks.py'
TOL = 1e-4   # relative tolerance; the two optimisers stop at slightly different points


def read_csv(p):
    with open(p, encoding='utf-8-sig', newline='') as fh:
        return list(csv.reader(fh))


def compare(web, py, label):
    head = web[0]
    assert py[0][:len(head)] == head, f'{label}: header mismatch\n web: {head}\n py:  {py[0][:len(head)]}'
    assert len(web) == len(py), f'{label}: {len(web)-1} web row(s), {len(py)-1} Python row(s)'
    worst, bad = 0.0, []
    for w, p in zip(web[1:], py[1:]):
        for h, a, b in zip(head, w, p):
            if a == b:
                continue
            try:
                rel = abs(float(a) - float(b)) / max(abs(float(a)), 1e-9)
            except ValueError:
                bad.append(f'{w[0]} / {h}: {a!r} vs {b!r}'); continue
            worst = max(worst, rel)
            if rel > TOL:
                bad.append(f'{w[0]} / {h}: {a} vs {b}')
    status = 'OK  ' if not bad else 'FAIL'
    print(f'{status} {label}: {len(web) - 1} row(s), worst relative difference {worst:.1e}')
    for line in bad:
        print('     ', line)
    return not bad


def web_export_csv(page, tmp, name):
    path = os.path.join(tmp, f'{name}.csv')
    with page.expect_download() as dl:
        page.click('#fitExportBtn')
    dl.value.save_as(path)
    return path


def web_session_for_active(page, tmp, name):
    """Serialise the active trace's current model into a v04 session fit_peaks.py can load."""
    file_entry = page.evaluate("""
        () => {
          const f = getActive();
          syncSpecFromModel(f);
          return {name: f.name, text: f.text, traceName: f.traceName, skipRows: f.skipRows,
                  delimiter: f.delimiter, hasHeader: f.hasHeader, visible: true,
                  wavelengthCol: f.wavelengthCol, intensityCol: f.intensityCol,
                  xMin: f.xMin, xMax: f.xMax, fitModel: f.fitModel};
        }
    """)
    path = os.path.join(tmp, f'{name}_session.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump({'version': 2, 'files': [file_entry], 'activeIndex': 0}, fh)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder', help='folder of spectrum files (.csv .txt .tsv .dat) for the single-peak regression (D)')
    ap.add_argument('--torch', help='UVTorch_New_320 csv, for case A (skipped if not given)')
    ap.add_argument('--eryb', help='ErYb reflection txt, for case B (skipped if not given)')
    ap.add_argument('--plotly-js', help='local plotly.min.js to use instead of the CDN')
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright

    files = sorted(str(p) for p in pathlib.Path(a.folder).iterdir()
                   if p.suffix.lower() in ('.csv', '.txt', '.tsv', '.dat'))
    if not files:
        sys.exit(f'no spectrum files in {a.folder}')
    ok = True
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={'width': 1400, 'height': 900})
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        if a.plotly_js:
            page.route('https://cdn.plot.ly/**', lambda r: r.fulfill(path=a.plotly_js, content_type='application/javascript'))
        page.goto(PAGE.as_uri())

        # ---- D: single-peak regression, one range (Auto window) + one component (Add at --------
        # largest residual), unweighted, across background order 0 / 1 / none ---------------------
        page.set_input_files('#fileInput', files)
        page.wait_for_function(f'state.files.length === {len(files)}')   # loading is async
        page.click('[data-tab="tab-fit"]')
        for order in ('0', '1', '-1'):
            page.evaluate(f"""
                () => {{
                  for (let i = 0; i < state.files.length; i++) {{
                    state.activeIndex = i;
                    const f = state.files[i];
                    f.fitModel = defaultFitModel();
                    f._model = null;
                    f.fitModel.background.order = {order};
                    f.fitModel.weighting = 'none';
                    syncFitInputs();
                    els.fitAutoWindowBtn.click();
                    els.fitAddResidualBtn.click();
                  }}
                  plotAll();
                }}
            """)
            web_csv = web_export_csv(page, tmp, f'web_D_order{order}')
            py_csv = os.path.join(tmp, f'py_D_order{order}.csv')
            baseline = {'0': 'constant', '1': 'linear', '-1': 'none'}[order]
            subprocess.run([sys.executable, str(SCRIPT), *files, '--baseline', baseline,
                             '--weighting', 'none', '-o', py_csv, '-q'], check=False)
            ok &= compare(read_csv(web_csv), read_csv(py_csv), f'D background order {order}')

        # ---- A: torch 320, three ranges, sqrt(y) weights ---------------------------------------
        if a.torch:
            page.evaluate("state.files = []; state.activeIndex = -1; refreshFileList();")
            page.set_input_files('#fileInput', [a.torch])
            page.evaluate("""
                () => {
                  state.activeIndex = state.files.length - 1;
                  const f = getActive();
                  f.fitModel = defaultFitModel();
                  addRangeTo(f, 280, 700);
                  f.fitModel.background.order = 0;
                  f.fitModel.weighting = 'poisson';
                  restructureModel(f);
                  for (const [lo, hi] of [[300,340],[400,480],[600,680]]) addComponentInRange(f, lo, hi);
                  syncFitInputs(); plotAll();
                }
            """)
            web_csv = web_export_csv(page, tmp, 'web_A')
            session_path = web_session_for_active(page, tmp, 'A')
            py_csv = os.path.join(tmp, 'py_A.csv')
            subprocess.run([sys.executable, str(SCRIPT), session_path, '-o', py_csv, '-q'], check=False)
            ok &= compare(read_csv(web_csv), read_csv(py_csv), 'A torch 320')
        else:
            print('SKIP  A torch 320: no --torch file given')

        # ---- B: ErYb reflection, dips, Auto add ------------------------------------------------
        if a.eryb:
            page.evaluate("state.files = []; state.activeIndex = -1; refreshFileList();")
            page.set_input_files('#fileInput', [a.eryb])
            page.evaluate("""
                () => {
                  state.activeIndex = state.files.length - 1;
                  const f = getActive();
                  f.fitModel = defaultFitModel();
                  addRangeTo(f, 745, 900);
                  f.fitModel.background.order = 1;
                  f.fitModel.weighting = 'none';
                  restructureModel(f);
                  setNewSign(-1);
                  PeakFit.autoAdd(getModel(f), 'gaussian', -1, 8, null);
                  syncSpecFromModel(f);
                  syncFitInputs(); plotAll();
                }
            """)
            web_csv = web_export_csv(page, tmp, 'web_B')
            session_path = web_session_for_active(page, tmp, 'B')
            py_csv = os.path.join(tmp, 'py_B.csv')
            subprocess.run([sys.executable, str(SCRIPT), session_path, '-o', py_csv, '-q'], check=False)
            ok &= compare(read_csv(web_csv), read_csv(py_csv), 'B ErYb reflection')
        else:
            print('SKIP  B ErYb reflection: no --eryb file given')

        browser.close()
        if errors:
            ok = False
            print('FAIL page errors:', *errors, sep='\n      ')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
