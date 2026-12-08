#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Georgios Tsiminis
"""
fit_peaks.py: batch multi-peak fitting for spectra, the command-line companion to
Gaussian Peak Fit (index.html).

It uses the same file parsing, model and output columns as the web tool, so results agree with
the page to rounding. It can also read and write the page's session files: build a multi-peak
model by eye in the browser and re-run it here, or fit a folder here and open the result in the
browser to check it.

Model: a background polynomial plus a list of components (Gaussian, Lorentzian, Pseudo-Voigt or
Split Gaussian), each with its own height, centre and width(s); a component's height can be
negative (a dip) or positive (a peak). Every fit starts from the model's current parameter values
(a session loaded from the browser carries its fitted values over unchanged until re-fit).
Fitting: bounded Levenberg-Marquardt (Levenberg 1944; Marquardt 1963) minimising
sum(((y-f)/sigma)^2), sigma = max(sqrt(y), 1) for raw-count data or 1 for unweighted. 1sigma
uncertainties from the covariance scaled by the residual variance; a parameter at its bound has no
uncertainty (reported "at bound" rather than a number).

Examples
    python fit_peaks.py spectra/                         auto window, one peak, on every spectrum
    python fit_peaks.py *.csv --baseline linear          sloped background
    python fit_peaks.py a.csv b.csv --window 240 275     one active range for all files
    python fit_peaks.py spectra/ --windows windows.csv   per-file active ranges (columns: file,start,end)
    python fit_peaks.py session.json                     ranges, components and settings from a saved session
    python fit_peaks.py spectra/ --plots plots/ --session-out check.json

Requires numpy; matplotlib only for --plots.
Georgios Tsiminis, 2026.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import os
import re
import sys
from dataclasses import dataclass, field

import numpy as np

__version__ = '2.0'

SPECTRUM_EXTS = ('.csv', '.txt', '.tsv', '.dat')

# Same columns, in the same order, as the web tool's Export CSV, plus the source file.
RESULT_HEAD = ['Trace', 'Sign', 'Shape', 'Centre (nm)', 'Centre 1σ (nm)', 'FWHM (nm)',
               'Height (counts)', 'Height 1σ (counts)', 'Area (counts·nm)', 'Area 1σ (counts·nm)',
               'At bound', 'Weighting', 'Chi2', 'Reduced chi2', 'R2', 'BIC', 'Points', 'Free params',
               'Source file', 'Range source', 'Warnings']


# ================================================================================================
# Parsing: a port of the web tool's parser, so the same columns and rows are read
# ================================================================================================
def _is_num(s: str) -> bool:
    try:
        return math.isfinite(float(s))
    except ValueError:
        return False


def _js_round(v: float, dec: int = 0) -> float:
    """Round half up, as JavaScript's Math.round does (Python's round() rounds half to even)."""
    k = 10 ** dec
    return math.floor(v * k + 0.5) / k


def sniff_delim(text: str):
    lines = [l for l in text.splitlines() if l.strip()][:12]
    if not lines:
        return None
    scored = []
    for d in ['\t', ',', ';', ' ']:
        counts = [len(l.strip().split()) if d == ' ' else len(l.split(d)) for l in lines]
        scored.append((-min(counts), max(counts) - min(counts), -sum(counts) / len(counts), d))
    scored.sort(key=lambda t: t[:3])
    best = scored[0]
    return best[3] if -best[0] > 1 else None


def guess_data_start(lines: list[str]) -> int:
    for i, l in enumerate(lines):
        if 'Begin Spectral Data' in l:
            return i + 1
    for i, l in enumerate(lines):
        l = l.strip()
        if not l:
            continue
        parts = [p for p in l.replace(',', ' ').split()[:3] if p != '']
        if sum(_is_num(p) for p in parts) >= 2:
            return i
    return 0


def _split(line: str, mode: str) -> list[str]:
    if mode == 'Whitespace':
        return line.strip().split()
    return line.split({'Tab': '\t', 'Comma': ',', 'Semicolon': ';'}[mode])


def parse_table(text: str, skip: int, delimiter: str = 'Auto', has_header: bool = False):
    lines = text.splitlines()
    body = [l for l in lines[skip:] if l.strip()]
    if not body:
        return [], []
    mode = delimiter
    if delimiter == 'Auto':
        g = sniff_delim('\n'.join(body[:12]))
        mode = {'\t': 'Tab', ',': 'Comma', ';': 'Semicolon'}.get(g, 'Whitespace')
    rows = [[p.strip() for p in _split(l, mode)] for l in body]
    rows = [r for r in rows if any(p != '' for p in r)]
    if not rows:
        return [], []
    ncol = max(len(r) for r in rows)
    rows = [r + [''] * (ncol - len(r)) for r in rows]
    if has_header:
        cols = [n or f'col_{i}' for i, n in enumerate(rows[0])]
        rows = rows[1:]
    else:
        cols = [f'col_{i}' for i in range(ncol)]
    return cols, rows


def detect_layout(text: str):
    """Skip rows and header flag, as the web tool decides them when a file is loaded."""
    lines = text.splitlines()
    skip = guess_data_start(lines)
    has_header = False
    if skip > 0 and skip < len(lines):
        h, d = lines[skip - 1].strip(), lines[skip].strip()
        if h and d:
            delim = sniff_delim(h + '\n' + d)
            sp = (lambda l: l.strip().split()) if delim in (None, ' ') else (lambda l: l.split(delim))
            hp, dp = [p.strip() for p in sp(h)], [p.strip() for p in sp(d)]
            if len(hp) == len(dp) and len(hp) >= 2 and all(p != '' and not _is_num(p) for p in hp):
                skip, has_header = skip - 1, True
    return skip, has_header


def extract_xy(cols, rows, xcol, ycol):
    def resolve(c, default):
        if c is None:
            return default
        if isinstance(c, int) or (isinstance(c, str) and c.isdigit()):
            return int(c)
        if c in cols:
            return cols.index(c)
        raise ValueError(f'column {c!r} not found (columns: {", ".join(cols)})')
    xi, yi = resolve(xcol, 0), resolve(ycol, 1 if len(cols) > 1 else 0)
    if max(xi, yi) >= len(cols):
        raise ValueError(f'file has {len(cols)} column(s); asked for column {max(xi, yi)}')
    pts = []
    for r in rows:
        if _is_num(r[xi]) and _is_num(r[yi]):
            pts.append((float(r[xi]), float(r[yi])))
    pts.sort(key=lambda p: p[0])            # stable, like the web tool
    x = np.array([p[0] for p in pts]); y = np.array([p[1] for p in pts])
    return x, y


# ================================================================================================
# Engine: ported line-for-line from dev/multipeak-engine/multipeak_engine_prototype.py (and from
# there into index.html's "Gaussian fitting engine") so the page and this script agree.
# ================================================================================================
LN2 = math.log(2.0)
SQRT_PI_LN2 = math.sqrt(math.pi / LN2)


def _gauss(x, p):
    h, c, w = p[0], p[1], p[2]
    return h * np.exp(-LN2 * ((x - c) / w) ** 2)


def _lor(x, p):
    h, c, w = p[0], p[1], p[2]
    return h / (1 + ((x - c) / w) ** 2)


def _pv(x, p):
    h, c, w, eta = p
    u2 = ((x - c) / w) ** 2
    return h * (eta / (1 + u2) + (1 - eta) * np.exp(-LN2 * u2))


def _splitg(x, p):
    h, c, wl, wr = p
    w = np.where(x < c, wl, wr)
    return h * np.exp(-LN2 * ((x - c) / w) ** 2)


SHAPES = {
    'gaussian':      dict(f=_gauss,  n=3, label='Gaussian'),
    'lorentzian':    dict(f=_lor,    n=3, label='Lorentzian'),
    'pseudovoigt':   dict(f=_pv,     n=4, label='Pseudo-Voigt'),
    'splitgaussian': dict(f=_splitg, n=4, label='Split Gaussian'),
}
# v01-v03 sessions call the asymmetric shape "asymgaussian"; it maps onto Split Gaussian.
LEGACY_SHAPE_MAP = {'gaussian': 'gaussian', 'lorentzian': 'lorentzian', 'pseudovoigt': 'pseudovoigt',
                     'asymgaussian': 'splitgaussian', 'auto': 'gaussian'}


def fwhm_of(shape, p):
    return p[2] + p[3] if shape == 'splitgaussian' else 2 * p[2]


def fwhm_grad_of(shape, n):
    if shape == 'splitgaussian':
        return np.array([0, 0, 1, 1])
    g = np.zeros(n); g[2] = 2
    return g


def area_of(shape, p):
    if shape == 'gaussian':
        return p[0] * p[2] * SQRT_PI_LN2
    if shape == 'lorentzian':
        return p[0] * p[2] * math.pi
    if shape == 'pseudovoigt':
        h, _, w, eta = p
        return h * w * (eta * math.pi + (1 - eta) * SQRT_PI_LN2)
    h, _, wl, wr = p  # splitgaussian
    return h * SQRT_PI_LN2 * (wl + wr) / 2


def area_grad_of(shape, p):
    if shape == 'gaussian':
        return np.array([p[2] * SQRT_PI_LN2, 0, p[0] * SQRT_PI_LN2])
    if shape == 'lorentzian':
        return np.array([p[2] * math.pi, 0, p[0] * math.pi])
    if shape == 'pseudovoigt':
        h, _, w, eta = p
        k = eta * math.pi + (1 - eta) * SQRT_PI_LN2
        return np.array([w * k, 0, h * k, h * w * (math.pi - SQRT_PI_LN2)])
    h, _, wl, wr = p  # splitgaussian
    return np.array([SQRT_PI_LN2 * (wl + wr) / 2, 0, h * SQRT_PI_LN2 / 2, h * SQRT_PI_LN2 / 2])


def noise_sigma(r):
    """Robust noise level: median absolute first difference scaled to sigma (as the page's noiseSigma)."""
    d = sorted(abs(float(r[i]) - float(r[i - 1])) for i in range(1, len(r)))
    return d[len(d) // 2] / (0.6745 * math.sqrt(2)) if d else 0.0


def _is_close(a, b):
    return math.isfinite(b) and abs(a - b) <= 1e-8 + 1e-5 * abs(b)


class Model:
    def __init__(self, x, y, ranges, bg_order=1, weighting='poisson'):
        x = np.asarray(x, float); y = np.asarray(y, float)
        m = np.zeros_like(x, bool)
        for lo, hi in ranges:
            m |= (x >= lo) & (x <= hi)
        self.x, self.y = x[m], y[m]                      # active points only (union of ranges)
        self.lo, self.hi = self.x.min(), self.x.max()
        self.xm = 0.5 * (self.lo + self.hi); self.xs = 0.5 * (self.hi - self.lo)
        self.dx = np.median(np.diff(self.x)) if len(self.x) > 1 else 1.0
        self.weighting = weighting
        if weighting == 'poisson':                      # counting statistics: sigma = max(sqrt(y), 1)
            self.sig = np.sqrt(np.maximum(self.y, 1.0))
        else:
            self.sig = np.ones_like(self.y)
        self.comps = []                                  # dicts: shape, p, free, lb, ub, sign
        self.err = None
        self.cov = None
        self.iterations = 0
        if bg_order < 0:
            self.bg = dict(p=np.zeros(0), free=np.zeros(0, bool))
        else:
            k = max(2, len(self.x) // 20)
            yl, yr = np.median(self.y[:k]), np.median(self.y[-k:])
            b = np.zeros(bg_order + 1); b[0] = 0.5 * (yl + yr)
            if bg_order >= 1: b[1] = 0.5 * (yr - yl)
            self.bg = dict(p=b, free=np.ones(bg_order + 1, bool))

    # ---- evaluation ------------------------------------------------------------------------------
    def background(self, x, b=None):
        b = self.bg['p'] if b is None else b
        u = (x - self.xm) / self.xs
        return sum(bi * u ** i for i, bi in enumerate(b)) if len(b) else np.zeros_like(np.asarray(x, float))

    def component(self, x, k, p=None):
        c = self.comps[k]
        return SHAPES[c['shape']]['f'](x, c['p'] if p is None else p)

    def value(self, x, vec=None):
        b, ps = self._unpack(vec)
        v = self.background(x, b)
        for k, c in enumerate(self.comps):
            v = v + SHAPES[c['shape']]['f'](x, ps[k])
        return v

    # ---- parameter vector <-> model -------------------------------------------------------------
    def _all(self):
        p = [self.bg['p']] + [c['p'] for c in self.comps]
        f = [self.bg['free']] + [c['free'] for c in self.comps]
        lb = [np.full(len(self.bg['p']), -np.inf)] + [c['lb'] for c in self.comps]
        ub = [np.full(len(self.bg['p']), np.inf)] + [c['ub'] for c in self.comps]
        return np.concatenate(p), np.concatenate(f), np.concatenate(lb), np.concatenate(ub)

    def _unpack(self, vec):
        if vec is None:
            return self.bg['p'], [c['p'] for c in self.comps]
        nb = len(self.bg['p']); b = vec[:nb]; ps = []; i = nb
        for c in self.comps:
            n = len(c['p']); ps.append(vec[i:i + n]); i += n
        return b, ps

    def _store(self, vec):
        b, ps = self._unpack(vec)
        self.bg['p'] = b.copy()
        for c, p in zip(self.comps, ps):
            c['p'] = p.copy()

    def chi2(self, vec=None):
        r = (self.y - self.value(self.x, vec)) / self.sig
        return float(r @ r)

    # ---- bounds: only physical ones, no neighbour constraints -----------------------------------
    def default_bounds(self, shape, sign):
        n = SHAPES[shape]['n']
        lb = np.full(n, -np.inf); ub = np.full(n, np.inf)
        if sign > 0: lb[0] = 0.0
        else: ub[0] = 0.0
        lb[1], ub[1] = self.lo, self.hi
        wmin, wmax = 0.5 * self.dx, self.hi - self.lo
        lb[2], ub[2] = wmin, wmax
        if shape == 'splitgaussian': lb[3], ub[3] = wmin, wmax
        if shape == 'pseudovoigt': lb[3], ub[3] = 0.0, 1.0
        return lb, ub

    # ---- guess on the residual (peak estimate from data minus current model) ------------------
    def guess(self, shape='gaussian', sign=+1, rng=None, smooth=None):
        x = self.x
        r = sign * (self.y - self.value(x))
        noise = noise_sigma(r)   # on the unsmoothed residual
        if smooth is None: smooth = max(1, len(x) // 300)
        if smooth > 1:
            ker = np.ones(2 * smooth + 1) / (2 * smooth + 1)
            r = np.convolve(np.pad(r, smooth, mode='edge'), ker, mode='valid')
        sel = np.ones_like(x, bool) if rng is None else (x >= rng[0]) & (x <= rng[1])
        idx = np.where(sel)[0]
        if not len(idx):
            return None
        a, b = idx[0], idx[-1]
        rr = r.copy()
        # If the highest point is at the range edge, ignore the points from that edge to the
        # nearest local minimum, and look again.
        for _ in range(4):
            i = a + int(np.argmax(rr[a:b + 1]))
            if i == a:
                j = a
                while j < b and rr[j + 1] <= rr[j]: j += 1
                a = j + 1
            elif i == b:
                j = b
                while j > a and rr[j - 1] <= rr[j]: j -= 1
                b = j - 1
            else:
                break
            if a >= b: return None
        h = r[i]
        if not h > 0: return None
        if abs(h) < 3 * noise: return None   # not above the noise
        # Half-width: walk out to half height on each side, linear interpolation.
        def walk(step):
            j = i
            while 0 < j < len(x) - 1 and r[j + step] > h / 2: j += step
            if not (0 < j < len(x) - 1) and r[j] > h / 2: return None
            k = j + step
            if not (0 <= k < len(x)): return None
            return abs((x[j] + (h / 2 - r[j]) * (x[k] - x[j]) / (r[k] - r[j])) - x[i])
        hl, hr = walk(-1), walk(+1)
        found = [v for v in (hl, hr) if v is not None]
        hw = np.mean(found) if found else (self.hi - self.lo) / 20
        hl = hl if hl is not None else hw; hr = hr if hr is not None else hw
        c = x[i]
        if 0 < i < len(x) - 1:                           # parabolic refinement of the apex
            den = r[i - 1] - 2 * r[i] + r[i + 1]
            if den != 0:
                d = 0.5 * (r[i - 1] - r[i + 1]) / den
                if abs(d) <= 1: c = x[i] + d * (x[i + 1] - x[i - 1]) / 2
        hw = max(hw, self.dx)
        p = {'gaussian': [h, c, hw], 'lorentzian': [h, c, hw],
             'pseudovoigt': [h, c, hw, 0.5], 'splitgaussian': [h, c, max(hl, self.dx), max(hr, self.dx)]}[shape]
        return np.array(p, float) * np.array([sign] + [1] * (len(p) - 1))

    def add(self, shape='gaussian', sign=+1, p=None, rng=None):
        p = self.guess(shape, sign, rng) if p is None else np.asarray(p, float)
        if p is None: return None
        lb, ub = self.default_bounds(shape, sign)
        p = np.clip(p, lb, ub)
        self.comps.append(dict(shape=shape, p=p, free=np.ones(len(p), bool), lb=lb, ub=ub, sign=sign))
        return len(self.comps) - 1

    # ---- bounded Levenberg-Marquardt ------------------------------------------------------------
    def fit(self, only=None, max_iter=500):
        """Fit free parameters. only=list of component indices to fit (others frozen, background free)."""
        p0, free, lb, ub = self._all()
        if only is not None:
            nb = len(self.bg['p']); mask = np.zeros_like(free); mask[:nb] = free[:nb]; i = nb
            for k, c in enumerate(self.comps):
                n = len(c['p'])
                if k in only: mask[i:i + n] = c['free']
                i += n
            free = mask
        p = np.clip(p0.copy(), lb, ub)
        fi = np.where(free)[0]
        x, y, s = self.x, self.y, self.sig

        def resid(v): return (y - self.value(x, v)) / s
        # The model is background + sum of independent components, so perturbing one parameter only
        # changes the one additive term it belongs to; every other term is identical at +h and -h and
        # cancels exactly in the central difference. Evaluating just the owning term (instead of the
        # whole model) turns an O(points x params x components) Jacobian into O(points x params).
        nb = len(self.bg['p'])
        def jac(v):
            J = np.empty((len(x), len(fi)))
            for col, a in enumerate(fi):
                h = 1e-6 * max(abs(v[a]), 1e-3)
                vp = v.copy(); vm = v.copy(); vp[a] += h; vm[a] -= h
                if a < nb:
                    bp, _ = self._unpack(vp); bm, _ = self._unpack(vm)
                    J[:, col] = (self.background(x, bp) - self.background(x, bm)) / (2 * h) / s
                else:
                    k = 0; acc = nb
                    while acc + len(self.comps[k]['p']) <= a:
                        acc += len(self.comps[k]['p']); k += 1
                    _, psp = self._unpack(vp); _, psm = self._unpack(vm)
                    f = SHAPES[self.comps[k]['shape']]['f']
                    J[:, col] = (f(x, psp[k]) - f(x, psm[k])) / (2 * h) / s
            return J

        it = 0
        if len(fi):
            r = resid(p); S = r @ r; lam = 1e-3; small = 0
            for it in range(1, max_iter + 1):
                J = jac(p); A = J.T @ J; g = J.T @ r            # step direction: +delta reduces S
                # active set: parameters sitting on a bound that the gradient pushes outward are held
                at_lo = (p[fi] <= lb[fi]) & (g < 0); at_hi = (p[fi] >= ub[fi]) & (g > 0)
                act = ~(at_lo | at_hi)
                if not act.any(): break
                Aa = A[np.ix_(act, act)]; ga = g[act]
                D = np.diag(np.maximum(np.diag(Aa), 1e-300))
                improved = False
                while lam < 1e15:
                    try:
                        d = np.linalg.solve(Aa + lam * D, ga)
                    except np.linalg.LinAlgError:
                        lam *= 10; continue
                    pn = p.copy(); pn[fi[act]] += d
                    pn = np.clip(pn, lb, ub)
                    rn = resid(pn); Sn = rn @ rn
                    if np.isfinite(Sn) and Sn < S:
                        rel = (S - Sn) / max(S, 1e-300)
                        p, r, S = pn, rn, Sn; lam = max(lam / 10, 1e-12); improved = True
                        small = small + 1 if rel < 1e-10 else 0
                        break
                    lam *= 10
                if not improved or small >= 2: break
        self._store(p)
        # Covariance on free parameters not pinned at a bound
        J = jac(p) if len(fi) else np.zeros((len(x), 0))
        pinned = (np.isclose(p[fi], lb[fi]) | np.isclose(p[fi], ub[fi])) if len(fi) else np.zeros(0, bool)
        use = ~pinned
        n = len(x)
        err = np.full(len(p), np.nan)
        cov_full = np.full((len(p), len(p)), np.nan)
        S = self.chi2()
        try:
            C = np.linalg.inv(J[:, use].T @ J[:, use])
            dof = max(n - len(fi), 1)
            cov = C * S / dof                              # sigma^2 = S/(n-p) * C^-1
            err[fi[use]] = np.sqrt(np.maximum(np.diag(cov), 0))
            cov_full[np.ix_(fi[use], fi[use])] = cov
        except np.linalg.LinAlgError:
            pass
        self.err = err; self.cov = cov_full; self.iterations = it
        return S

    # ---- statistics -------------------------------------------------------------------------------
    def nfree(self):
        return int(self._all()[1].sum())

    def stats(self):
        S = self.chi2(); n = len(self.x); k = self.nfree()
        res = self.y - self.value(self.x)
        sst = ((self.y - self.y.mean()) ** 2).sum()
        return dict(chi2=S, redchi2=S / max(n - k, 1), r2=1 - (res @ res) / sst if sst > 0 else float('nan'),
                    bic=S + k * np.log(n), aic=S + 2 * k, n=n, k=k)

    def report(self):
        """One row per component, sorted by centre, with delta-method FWHM/area uncertainties and
        an at-bound flag per parameter — the same shape as index.html's Model.report()."""
        err = self.err if self.err is not None else np.full(len(self._all()[0]), np.nan)
        cov = self.cov
        nb = len(self.bg['p']); i = nb; out = []
        for comp_index, c in enumerate(self.comps):
            n = len(c['p']); b_idx = i; e = err[i:i + n]; i += n
            at_bound = [bool(_is_close(v, c['lb'][a]) or _is_close(v, c['ub'][a])) for a, v in enumerate(c['p'])]

            def delta_err(grad):
                if cov is None: return float('nan')
                v = 0.0
                for a in range(len(grad)):
                    if grad[a] == 0: continue
                    for bb in range(len(grad)):
                        if grad[bb] == 0: continue
                        cv = cov[b_idx + a, b_idx + bb]
                        if not math.isfinite(cv): return float('nan')
                        v += grad[a] * cv * grad[bb]
                return math.sqrt(max(v, 0.0))

            out.append(dict(
                comp_index=comp_index, shape=c['shape'], sign=c['sign'], label=SHAPES[c['shape']]['label'],
                height=c['p'][0], height_err=e[0], center=c['p'][1], center_err=e[1],
                fwhm=fwhm_of(c['shape'], c['p']), fwhm_err=delta_err(fwhm_grad_of(c['shape'], n)),
                area=area_of(c['shape'], c['p']), area_err=delta_err(area_grad_of(c['shape'], c['p'])),
                params=c['p'].copy(), err=e.copy(), at_bound=at_bound,
            ))
        return sorted(out, key=lambda d: d['center'])


def add_and_fit(m, shape='gaussian', sign=+1, rng=None):
    """One step: guess a peak on the residual, fit it alone, then fit everything."""
    k = m.add(shape, sign, rng=rng)
    if k is None: return None
    m.fit(only=[k])
    m.fit()
    return k


def auto_add(m, shape='gaussian', sign=+1, max_peaks=8, rng=None):
    """Add peaks one at a time while BIC improves (convenience on top of adding by range)."""
    if not m.comps: m.fit()  # background only
    best = m.stats()['bic']
    for _ in range(max_peaks):
        saved = ([dict(c, p=c['p'].copy()) for c in m.comps], m.bg['p'].copy())
        k = add_and_fit(m, shape, sign, rng)
        if k is None: break
        bic = m.stats()['bic']
        if bic > best - 10:      # strong evidence threshold (delta BIC > 10)
            m.comps, m.bg['p'] = saved[0], saved[1]; m.fit()
            break
        best = bic
    return m


def resolve_weighting(x, y, ranges, weighting):
    """'auto': counting statistics (sqrt(y)) when every active point looks like raw counts (a
    whole number), otherwise unweighted — the same rule the web engine uses."""
    if weighting != 'auto':
        return weighting
    m = np.zeros_like(x, bool)
    for lo, hi in ranges:
        m |= (x >= lo) & (x <= hi)
    yy = y[m]
    return 'poisson' if np.all(np.isfinite(yy)) and np.all(np.abs(yy - np.round(yy)) < 1e-6) else 'none'


# ---- model-free metrics, for the default auto-window convenience only -----------------------
def direct_metrics(xs, ys, base):
    """Model-free peak position, FWHM, centroid and asymmetry above the given baseline."""
    n = len(xs)
    yb = ys - base(xs)
    im = int(np.argmax(yb))
    peak_x = float(xs[im])
    if 0 < im < n - 1:
        a, b, c = yb[im - 1], yb[im], yb[im + 1]
        den = a - 2 * b + c
        if den != 0:
            d = 0.5 * (a - c) / den
            if abs(d) <= 1:
                peak_x = float(xs[im] + d * (xs[im + 1] - xs[im - 1]) / 2)
    half = yb[im] / 2
    left = right = None
    for i in range(im, 0, -1):
        if yb[i - 1] <= half:
            left = xs[i - 1] + (half - yb[i - 1]) * (xs[i] - xs[i - 1]) / (yb[i] - yb[i - 1]); break
    for i in range(im, n - 1):
        if yb[i + 1] <= half:
            right = xs[i] + (yb[i] - half) * (xs[i + 1] - xs[i]) / (yb[i] - yb[i + 1]); break
    return {
        'peak_x': peak_x, 'peak_y': float(yb[im]),
        'fwhm': float(right - left) if left is not None and right is not None else None,
    }


def auto_window(x, y, search=None, factor=1.5):
    """Tallest point (within `search`), +/- factor x its measured FWHM. Returns (lo, hi) or None."""
    lo, hi = (search if search else (-np.inf, np.inf))
    m = (x >= lo) & (x <= hi)
    xs, ys = x[m], y[m]
    if len(xs) < 5:
        return None
    floor = np.sort(ys)[int(math.floor(len(ys) * 0.1))]
    d = direct_metrics(xs, ys, lambda v: floor)
    w = d['fwhm'] or (xs[-1] - xs[0]) / 10
    return (_js_round(max(d['peak_x'] - factor * w, x[0]), 2),
            _js_round(min(d['peak_x'] + factor * w, x[-1]), 2))


# ================================================================================================
# Inputs
# ================================================================================================
def default_fit_model():
    return {'ranges': [], 'weighting': 'auto', 'background': {'order': 0, 'p': [], 'free': []}, 'components': []}


@dataclass
class Spectrum:
    name: str            # trace name
    source: str          # file path, or "session.json › file name"
    text: str
    x: np.ndarray
    y: np.ndarray
    skip: int = 0
    delimiter: str = 'Auto'
    has_header: bool = False
    xcol: str | None = None
    ycol: str | None = None
    trim: tuple = (None, None)
    fit_model: dict = field(default_factory=default_fit_model)
    range_source: str = ''
    file_name: str | None = None
    visible: bool = True


def apply_trim(x, y, trim):
    lo, hi = trim
    m = np.ones(len(x), bool)
    if lo is not None: m &= x >= lo
    if hi is not None: m &= x <= hi
    return x[m], y[m]


def load_text_file(path, xcol, ycol, trim):
    with open(path, 'r', encoding='utf-8-sig', errors='replace') as fh:
        text = fh.read()
    skip, has_header = detect_layout(text)
    cols, rows = parse_table(text, skip, 'Auto', has_header)
    if len(cols) < 2:
        raise ValueError('no tabular data found')
    x, y = extract_xy(cols, rows, xcol, ycol)
    x, y = apply_trim(x, y, trim)
    if len(x) < 10:
        raise ValueError('fewer than 10 numeric rows')
    xname = cols[int(xcol)] if isinstance(xcol, int) or (isinstance(xcol, str) and xcol.isdigit()) else (xcol or cols[0])
    yname = cols[int(ycol)] if isinstance(ycol, int) or (isinstance(ycol, str) and ycol.isdigit()) else (ycol or cols[1])
    name = os.path.splitext(os.path.basename(path))[0]
    return Spectrum(name, path, text, x, y, skip, 'Auto', has_header, xname, yname, trim)


def migrate_legacy_fit_model(x, y, raw_f, session_fit_shape):
    """v01-v03 sessions have fitX1/fitX2 (+ fitPeakSeeds in v03) instead of fitModel. Mirrors
    migrateLegacyFitModel() in index.html: v03 seeds become components guessed within +/-(half the
    gap to their neighbours), then fit; v01/v02 (no seeds) become one range with one auto-added
    component. Uses auto-resolved weighting, not the old engine's always-unweighted fit."""
    fm = default_fit_model()
    x1, x2 = raw_f.get('fitX1'), raw_f.get('fitX2')
    if x1 is None or x2 is None or x1 == x2:
        return fm
    lo, hi = min(x1, x2), max(x1, x2)
    fm['ranges'] = [[lo, hi]]
    fm['weighting'] = 'auto'
    shape = LEGACY_SHAPE_MAP.get(session_fit_shape, 'gaussian')
    weighting = resolve_weighting(x, y, fm['ranges'], 'auto')
    m = Model(x, y, fm['ranges'], 0, weighting)
    seeds = sorted(raw_f.get('fitPeakSeeds') or [])
    if seeds:
        for i, seed_x in enumerate(seeds):
            left_gap = seed_x - seeds[i - 1] if i > 0 else seed_x - lo
            right_gap = seeds[i + 1] - seed_x if i < len(seeds) - 1 else hi - seed_x
            half = min(left_gap, right_gap) / 2 or (hi - lo) / 20
            add_and_fit(m, shape, +1, [seed_x - half, seed_x + half])
    else:
        add_and_fit(m, shape, +1, None)
    fm['background'] = {'order': len(m.bg['p']) - 1, 'p': m.bg['p'].tolist(), 'free': m.bg['free'].tolist()}
    fm['components'] = [{'shape': c['shape'], 'sign': c['sign'], 'p': c['p'].tolist(), 'free': c['free'].tolist()}
                         for c in m.comps]
    return fm


def load_session(path, xcol, ycol, trim):
    """Spectra Viewer or Gaussian Peak Fit session JSON. Returns (spectra, settings)."""
    with open(path, 'r', encoding='utf-8-sig') as fh:
        s = json.load(fh)
    if not isinstance(s, dict) or not isinstance(s.get('files'), list):
        raise ValueError('not a Spectra Viewer / Gaussian Peak Fit session file')
    legacy = int(s.get('version') or 1) < 2
    gtrim = (None, None)
    if s.get('useGlobalXTrim'):
        gtrim = tuple(float(v) if v not in ('', None) else None for v in (s.get('globalXMin'), s.get('globalXMax')))
    out = []
    for f in s['files']:
        cols, rows = parse_table(f.get('text', ''), int(f.get('skipRows') or 0), f.get('delimiter') or 'Auto', bool(f.get('hasHeader')))
        if len(cols) < 2:
            print(f'  skipped {f.get("name")}: no tabular data', file=sys.stderr); continue
        xc = xcol if xcol is not None else (f.get('wavelengthCol') or cols[0])
        yc = ycol if ycol is not None else (f.get('intensityCol') or cols[1])
        x, y = extract_xy(cols, rows, xc, yc)
        t = trim if trim != (None, None) else (gtrim if s.get('useGlobalXTrim') else (f.get('xMin'), f.get('xMax')))
        x, y = apply_trim(x, y, t)
        sp = Spectrum(f.get('traceName') or f.get('name'), f'{os.path.basename(path)} › {f.get("name")}', f.get('text', ''),
                      x, y, int(f.get('skipRows') or 0), f.get('delimiter') or 'Auto', bool(f.get('hasHeader')),
                      xc if isinstance(xc, str) else cols[xc], yc if isinstance(yc, str) else cols[yc], t)
        sp.file_name = f.get('name')
        sp.visible = f.get('visible', True)
        if legacy:
            sp.fit_model = migrate_legacy_fit_model(x, y, f, s.get('fitShape'))
            if sp.fit_model['ranges']: sp.range_source = 'session (migrated)'
        elif f.get('fitModel'):
            sp.fit_model = f['fitModel']
            if sp.fit_model.get('ranges'): sp.range_source = 'session'
        out.append(sp)
    return out, s


def expand_inputs(items):
    paths = []
    for it in items:
        if os.path.isdir(it):
            for fn in sorted(os.listdir(it), key=_natural):
                p = os.path.join(it, fn)
                if os.path.isfile(p) and fn.lower().endswith(SPECTRUM_EXTS):
                    paths.append(p)
        elif any(ch in it for ch in '*?['):
            paths.extend(sorted(glob.glob(it), key=_natural))   # Windows shells do not expand globs
        else:
            paths.append(it)
    return paths


def _natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', os.path.basename(s))]


def read_windows_file(path):
    """CSV with columns file,start,end (header optional). 'file' matches file name, stem or trace name."""
    out = {}
    with open(path, newline='', encoding='utf-8-sig') as fh:
        for row in csv.reader(fh):
            if len(row) < 3 or not _is_num(row[1]) or not _is_num(row[2]):
                continue
            out[row[0].strip()] = (float(row[1]), float(row[2]))
    return out


# ================================================================================================
# Outputs
# ================================================================================================
def fmt(v, dec):
    if v is None or not isinstance(v, (int, float, np.floating, np.integer)) or not math.isfinite(v):
        return ''
    return str(int(_js_round(v))) if dec == 0 else f'{v:.{dec}f}'


def fmt_full(v):
    """Full precision (shortest round-trip form), as the page's fmtFull."""
    if v is None or not isinstance(v, (int, float, np.floating, np.integer)) or not math.isfinite(v):
        return ''
    return repr(float(v))


def result_rows(sp: Spectrum, m: Model | None, error: str = ''):
    if m is None or not m.comps:
        return [[sp.name, '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', 0, 0,
                 sp.source, sp.range_source, error or 'No components fitted.']]
    s = m.stats()
    rows = []
    for c in m.report():
        rows.append([
            sp.name, 'peak' if c['sign'] > 0 else 'dip', c['label'],
            fmt(c['center'], 4), fmt(c['center_err'], 4), fmt(c['fwhm'], 4),
            fmt_full(c['height']), fmt_full(c['height_err']), fmt_full(c['area']), fmt_full(c['area_err']),
            'yes' if any(c['at_bound']) else '',
            'sqrt(y)' if m.weighting == 'poisson' else 'none',
            fmt_full(s['chi2']), fmt_full(s['redchi2']), fmt(s['r2'], 6), fmt(s['bic'], 1), s['n'], s['k'],
            sp.source, sp.range_source, '',
        ])
    return rows


def write_csv(path, header, rows):
    with open(path, 'w', newline='', encoding='utf-8-sig') as fh:   # BOM so Excel reads sigma, superscript-2, middle-dot correctly
        w = csv.writer(fh); w.writerow(header); w.writerows(rows)


def write_fits_csv(path, items):
    """Wavelength, raw, fit and residual per trace: the web tool's Save data CSV."""
    header, cols = [], []
    for sp, m in items:
        header += [f'{sp.name} - wavelength (nm)', f'{sp.name} - raw']
        c = [[fmt(v, 4) for v in sp.x], [fmt(v, 0) for v in sp.y]]
        if m is not None and m.comps:
            ranges = sp.fit_model['ranges']
            inwin = np.zeros(len(sp.x), bool)
            for lo, hi in ranges: inwin |= (sp.x >= lo) & (sp.x <= hi)
            fit = m.value(sp.x)
            header += [f'{sp.name} - fit', f'{sp.name} - residual']
            c += [[fmt(v, 2) if k else '' for v, k in zip(fit, inwin)],
                  [fmt(yv - v, 2) if k else '' for yv, v, k in zip(sp.y, fit, inwin)]]
        cols += c
    n = max(len(c) for c in cols)
    rows = [[c[i] if i < len(c) else '' for c in cols] for i in range(n)]
    write_csv(path, header, rows)


def write_session(path, items):
    """A Gaussian Peak Fit (v04) session holding these spectra and models, to open in the browser."""
    files = []
    for sp, m in items:
        fm = dict(sp.fit_model)
        if m is not None:
            fm = {'ranges': fm['ranges'], 'weighting': fm['weighting'],
                  'background': {'order': len(m.bg['p']) - 1, 'p': m.bg['p'].tolist(), 'free': m.bg['free'].tolist()},
                  'components': [{'shape': c['shape'], 'sign': c['sign'], 'p': c['p'].tolist(), 'free': c['free'].tolist()}
                                 for c in m.comps]}
        files.append({
            'name': sp.file_name or os.path.basename(sp.source), 'text': sp.text,
            'traceName': sp.name, 'skipRows': sp.skip, 'delimiter': sp.delimiter, 'hasHeader': sp.has_header,
            'visible': sp.visible, 'rightAxis': False,
            'wavelengthCol': sp.xcol, 'intensityCol': sp.ycol,
            'xMin': sp.trim[0], 'xMax': sp.trim[1], 'color': None, 'fitModel': fm,
        })
    session = {'version': 2, 'files': files, 'activeIndex': 0 if files else -1, 'theme': 'light',
               'plotTitle': 'Peak fits', 'xAxisLabel': 'Wavelength (nm)', 'yAxisLabel': 'Intensity',
               'fitShowRegion': True, 'fitShowCurve': True, 'fitShowCentre': True,
               'fitShowResid': False, 'fitInLegend': False, 'fitActiveOnly': False,
               'generatedBy': f'fit_peaks.py {__version__}'}
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(session, fh, indent=1)


def safe_stem(name):
    return re.sub(r'[^A-Za-z0-9]+', '_', name).strip('_') or 'trace'


def make_plots(folder, items, log_y=False):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    os.makedirs(folder, exist_ok=True)
    colours = plt.rcParams['axes.prop_cycle'].by_key()['color']
    written = []
    for i, (sp, m) in enumerate(items):
        col = colours[i % len(colours)]
        fig, (ax, axr) = plt.subplots(2, 1, figsize=(8, 6), sharex=False, gridspec_kw={'height_ratios': [3, 1]})
        ax.plot(sp.x, sp.y, color=col, lw=1.2, label='data')
        if m is not None and m.comps:
            ranges = sp.fit_model['ranges']
            lo, hi = min(r[0] for r in ranges), max(r[1] for r in ranges)
            pad = (hi - lo) * 1.0
            for rlo, rhi in ranges: ax.axvspan(rlo, rhi, color=col, alpha=0.10, lw=0)
            xf = np.linspace(lo, hi, 400)
            ax.plot(xf, m.value(xf), 'k--', lw=1.1, label='fit')
            s = m.stats()
            ax.set_title(f'{sp.name}\n{len(m.comps)} component(s),  reduced χ² = {s["redchi2"]:.4g},  R² = {s["r2"]:.4f}', fontsize=10)
            ax.set_xlim(max(sp.x[0], lo - pad), min(sp.x[-1], hi + pad))
            axr.axhline(0, color='0.6', lw=0.8)
            axr.plot(m.x, m.y - m.value(m.x), '.', color=col, ms=3)
            axr.set_xlim(ax.get_xlim())
        else:
            ax.set_title(f'{sp.name}\nno components fitted', fontsize=10)
        if log_y:
            ax.set_yscale('log')
        ax.set_ylabel('Counts'); axr.set_ylabel('Residual'); axr.set_xlabel('Wavelength (nm)')
        ax.legend(loc='upper right', fontsize=8, frameon=False)
        fig.tight_layout()
        out = os.path.join(folder, f'{safe_stem(sp.name)}_fit.png')
        fig.savefig(out, dpi=150); plt.close(fig); written.append(out)
    return written


# ================================================================================================
# Main
# ================================================================================================
def main(argv=None):
    ap = argparse.ArgumentParser(
        description='Batch multi-peak fitting for spectra (companion to Gaussian Peak Fit).',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='Range priority: --window, then --windows file, then ranges saved in a session, then auto.')
    ap.add_argument('inputs', nargs='+', help='spectrum files, folders, wildcards, or session .json files')
    ap.add_argument('-o', '--out', default='peak_fit_results.csv', help='results CSV (default: %(default)s)')
    ap.add_argument('--baseline', choices=['constant', 'linear', 'none'], default='constant',
                    help='background under the peak when no session model is given (default: %(default)s)')
    ap.add_argument('--weighting', choices=['auto', 'poisson', 'none'], default='auto',
                    help='fit weighting when no session model is given (default: %(default)s)')
    ap.add_argument('--window', nargs=2, type=float, metavar=('START', 'END'), help='one active range (nm) for every spectrum')
    ap.add_argument('--windows', metavar='CSV', help='per-spectrum active ranges: rows of file,start,end')
    ap.add_argument('--auto-width', type=float, default=1.5,
                    help='auto range half-width in multiples of the measured FWHM (default: %(default)s)')
    ap.add_argument('--search', nargs=2, type=float, metavar=('START', 'END'),
                    help='look for the auto-range peak only within this range (nm)')
    ap.add_argument('--refit-auto', action='store_true', help='ignore ranges/components saved in sessions and auto-window a single peak instead')
    ap.add_argument('--trim', nargs=2, type=float, metavar=('MIN', 'MAX'), help='X trim applied before fitting')
    ap.add_argument('--xcol', help='X column: index from 0 or header name (default 0)')
    ap.add_argument('--ycol', help='Y column: index from 0 or header name (default 1)')
    ap.add_argument('--fits-csv', metavar='CSV', help='also write wavelength, raw, fit and residual per spectrum')
    ap.add_argument('--plots', metavar='FOLDER', help='also save a PNG per spectrum (needs matplotlib)')
    ap.add_argument('--log-y', action='store_true', help='log intensity axis in the plots')
    ap.add_argument('--session-out', metavar='JSON', help='also write a session to open in Gaussian Peak Fit')
    ap.add_argument('-q', '--quiet', action='store_true', help='no summary table')
    ap.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    a = ap.parse_args(argv)

    trim = tuple(a.trim) if a.trim else (None, None)
    spectra = []
    for path in expand_inputs(a.inputs):
        try:
            if path.lower().endswith('.json'):
                items, _s = load_session(path, a.xcol, a.ycol, trim)
                spectra += items
            else:
                spectra.append(load_text_file(path, a.xcol, a.ycol, trim))
        except (OSError, ValueError, json.JSONDecodeError) as e:
            print(f'  skipped {path}: {e}', file=sys.stderr)
    if not spectra:
        ap.error('no spectra could be read from the inputs')

    per_file = read_windows_file(a.windows) if a.windows else {}
    bg_order = {'constant': 0, 'linear': 1, 'none': -1}[a.baseline]

    def fresh_fit_model():
        fm = default_fit_model()
        fm['background']['order'] = bg_order
        fm['weighting'] = a.weighting
        return fm

    items = []
    for sp in spectra:
        keys = {sp.name, os.path.basename(sp.source), os.path.splitext(os.path.basename(sp.source))[0], sp.file_name or ''}
        has_session_model = bool(sp.fit_model['ranges']) and sp.range_source.startswith('session')
        if a.window:
            sp.fit_model = fresh_fit_model(); sp.fit_model['ranges'] = [list(a.window)]; sp.range_source = '--window'
        elif per_file and keys & per_file.keys():
            w = per_file[next(iter(keys & per_file.keys()))]
            sp.fit_model = fresh_fit_model(); sp.fit_model['ranges'] = [list(w)]; sp.range_source = '--windows'
        elif not has_session_model or a.refit_auto:
            w = auto_window(sp.x, sp.y, tuple(a.search) if a.search else None, a.auto_width)
            if w:
                sp.fit_model = fresh_fit_model(); sp.fit_model['ranges'] = [list(w)]
                sp.range_source = f'auto x{a.auto_width:g}'
            else:
                sp.fit_model = fresh_fit_model(); sp.range_source = 'none'

        fm = sp.fit_model
        m = None
        if fm['ranges']:
            weighting = resolve_weighting(sp.x, sp.y, fm['ranges'], fm.get('weighting') or a.weighting)
            m = Model(sp.x, sp.y, fm['ranges'], fm['background']['order'], weighting)
            bgp = fm['background'].get('p')
            if bgp and len(bgp) == len(m.bg['p']):
                m.bg['p'] = np.array(bgp, float); m.bg['free'] = np.array(fm['background']['free'], bool)
            for c in fm['components']:
                lb, ub = m.default_bounds(c['shape'], c['sign'])
                m.comps.append(dict(shape=c['shape'], sign=c['sign'], p=np.array(c['p'], float),
                                     free=np.array(c['free'], bool), lb=lb, ub=ub))
            if not m.comps:
                add_and_fit(m, 'gaussian', +1, None)   # default: one auto-guessed peak, like v01/v02
            elif a.refit_auto:
                m.fit()
            else:
                m.fit(None, 0)   # populate uncertainties for carried-over values without re-optimising
        items.append((sp, m))

    write_csv(a.out, RESULT_HEAD, [row for sp, m in items for row in result_rows(sp, m)])
    extra = []
    if a.fits_csv:
        write_fits_csv(a.fits_csv, items); extra.append(a.fits_csv)
    if a.session_out:
        write_session(a.session_out, items); extra.append(a.session_out)
    if a.plots:
        try:
            extra.append(f'{len(make_plots(a.plots, items, a.log_y))} PNGs in {a.plots}')
        except ImportError:
            print('  --plots needs matplotlib (pip install matplotlib)', file=sys.stderr)

    if not a.quiet:
        w = max(5, max(len(sp.name) for sp, _ in items))
        print(f'{"Trace":<{w}}  {"Components":>10}  {"Reduced chi2":>12}  {"R2":>7}')
        for sp, m in items:
            if m is not None and m.comps:
                s = m.stats()
                print(f'{sp.name:<{w}}  {len(m.comps):>10}  {s["redchi2"]:12.4g}  {s["r2"]:7.4f}')
            else:
                print(f'{sp.name:<{w}}  no components fitted')
        print(f'\nResults: {a.out}' + (f'.  Also: {", ".join(extra)}' if extra else ''))
    return 0 if all(m is not None and m.comps for _, m in items) else 1


if __name__ == '__main__':
    sys.exit(main())
