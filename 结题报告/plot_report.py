"""Replot the report from the local 2 nm simulations and published CSVs.
Requires numpy, matplotlib, a Chinese font and the untracked field snapshots.
Reading or building the report only needs the published PNGs.
"""
from pathlib import Path
import csv
import json
import numpy as np
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
from matplotlib.colors import ListedColormap
from matplotlib.ticker import ScalarFormatter, NullLocator

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / 'simulations/shape_design'
OUT = HERE / 'figures'
OUT.mkdir(exist_ok=True)
family = next(name for name in ('Microsoft YaHei', 'Noto Sans CJK SC', 'Noto Sans SC', 'PingFang SC')
              if name in {f.name for f in fontManager.ttflist})
mpl.rcParams.update({'font.family': family, 'font.size': 10, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.edgecolor': '#50575b', 'text.color': '#182c36',
                     'axes.labelcolor': '#182c36', 'axes.axisbelow': True, 'mathtext.fontset': 'stix',
                     'xtick.color': '#344650', 'ytick.color': '#344650'})
ink, blue, orange = '#234861', '#16777d', '#b94c25'
colors = [ink, '#99701b', '#80629a', blue, orange]
field = mpl.colormaps['viridis']
norm = mpl.colors.Normalize(-372, -280)
basic = ['ref_square', 'ref_circle', 'ref_rect4']
compact = ['ring_w58', 'ring_w40', 'slotted_frame']
array = ['array_4x200x50_g10', 'array_5x400x20_g10']
hall = ['hallbar_sharp', 'hallbar_fillet', 'hallbar_narrow_probe']


def table(group):
    with (DATA / f'analysis/group_{group}_summary.csv').open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def load(name):
    root = DATA / 'runs' / (name + '_2nm_Ku80k_eps0.001_tol0.01')
    hd = np.load(root / 'static_hd_z_mT_2d.npy').T
    geom = json.loads((root / 'config.json').read_text(encoding='utf-8'))['geometry']
    x, y, _ = geom['origin_nm']
    w, h, _ = geom['box_nm']
    files = list(root.glob('nuc*first_reverse.npy'))
    assert len(files) == 1
    rev = (np.load(files[0])[..., 2].mean(axis=2).T < 0) & np.isfinite(hd)
    assert hd.shape == (h / 2, w / 2) and rev.any()
    return hd, rev, (x, x+w, y, y+h)


def save(fig, name):
    fig.savefig(OUT / (name + '.png'), dpi=360, bbox_inches='tight', pad_inches=.045)
    plt.close(fig)


def panel(ax, name, outline=True, solid=False):
    hd, rev, ext = load(name)
    if solid:
        ax.imshow(hd, cmap=ListedColormap([ink]), origin='lower', extent=ext, interpolation='nearest')
    else:
        ax.imshow(hd, cmap=field, norm=norm, origin='lower', extent=ext, interpolation='nearest')
        if outline:
            xs = np.arange(ext[0]+1, ext[1], 2)
            ys = np.arange(ext[2]+1, ext[3], 2)
            for c, lw in (('white', 2.3), ('#d42f20', 1.35)):
                ax.contour(xs, ys, rev.astype(float), levels=[.5], colors=[c], linewidths=lw)
    ax.set_axis_off()


def bar(fig, pos):
    cb = fig.colorbar(mpl.cm.ScalarMappable(norm, field), cax=fig.add_axes(pos),
                      orientation='horizontal', ticks=[-370, -350, -330, -310, -290], extend='max')
    cb.outline.set_visible(False)
    cb.ax.tick_params(length=3, pad=2, labelsize=9)
    cb.set_label(r'$\mu_0 H_{d,z}$  (mT)', fontsize=11, labelpad=1)


def overview():
    fig = plt.figure(figsize=(7.3, 3.85))
    names = basic + ['strip_w80'] + compact + array + hall
    labels = ['方片', '圆片', '长方片', '直条带', '宽环', '窄环', '开槽膜',
              '四条阵列', '五条阵列', '直角霍尔条', '圆角霍尔条', '窄探针霍尔条']
    for i, (name, label) in enumerate(zip(names, labels)):
        x, y = (i % 4 + .5) / 4, .70 - i//4*.34
        ax = fig.add_axes([x-.109, y+.055, .218, .21])
        panel(ax, name, solid=True)
        fig.text(x, y+.01, label, ha='center', va='center', fontsize=10.8)
    save(fig, 'overview')


def basics():
    fig = plt.figure(figsize=(7.25, 4.55))
    for i, (name, label) in enumerate(zip(basic, ['方片', '圆片', '长方片'])):
        x = [.15, .445, .79][i]
        panel(fig.add_axes([x-.10 if i<2 else x-.199, .65, .20 if i<2 else .398, .29]), name, False)
        fig.text(x, .965, label, ha='center')
    ax = fig.add_axes([.105, .12, .855, .45])
    for name, label, c, style in zip(basic, ['方片', '圆片', '长方片'], [ink, blue, orange], ['-', '--', '-.']):
        hd, _, ext = load(name)
        y = np.arange(ext[2]+1, ext[3], 2)
        ax.plot(y, hd[:, hd.shape[1]//2], style, color=c, lw=1.8, label=label)
    ax.set(xlabel='沿短边方向的坐标  (nm)', ylabel=r'$\mu_0 H_{d,z}$  (mT)', ylim=(-378,-210),
           xlim=(-120,120), xticks=[-100,-50,0,50,100])
    ax.grid(axis='y', color='#dce2e4')
    ax.legend(loc='upper center', ncol=3, frameon=False, columnspacing=.75, handlelength=1.4, handletextpad=.4)
    save(fig, 'central_profiles')


def reversal():
    """Use the same OOMMF cells and frame selection as shape_comparison/report.py."""
    import sys
    import tempfile
    import subprocess
    sys.path.insert(0, str(DATA.parent / 'baseline'))
    from analyze import ovf

    fig = plt.figure(figsize=(7.25, 4.8))
    archive = '3726ab538122061674894521109d31840488442f'
    for i, (shape, label) in enumerate(zip(['square', 'circle', 'rectangle'], ['方片', '圆片', '长方片'])):
        root = DATA.parent / 'shape_comparison/trajectories' / shape
        samples = json.loads((root/'summary.json').read_text(encoding='utf-8'))['samples']
        y = [.787,.436,.221][i]
        fig.text(.052, y, label, va='center', ha='center', fontsize=11)
        for j, target in enumerate([.8,.2,-.2,-.8]):
            sample = min(samples, key=lambda s: abs(s['mean_m'][2]-target))
            src = root/sample['file']
            with tempfile.TemporaryDirectory() as d:
                if not src.exists():
                    rel = src.relative_to(HERE.parent).as_posix()
                    src = Path(d)/'frame.omf'
                    src.write_bytes(subprocess.check_output(['git','show',archive+':'+rel], cwd=HERE.parent))
                m = ovf(src)[0]
            mask = np.ones(m.shape[1:3], dtype=bool)
            if shape == 'circle':
                yy, xx = np.indices(mask.shape)*2 + 1 - 114
                mask = xx*xx + yy*yy < 40000/np.pi
            assert abs(m[...,2][:,mask].mean()-sample['mean_m'][2]) < 1e-6, (shape, sample['mean_m'][2], m[...,2][:,mask].mean())
            h = .309 if i<2 else .078
            ax = fig.add_axes([.115+j*.223, y-h/2, .205, h])
            im = ax.imshow(np.where(mask,m[0,:,:,2],np.nan), origin='lower', cmap='RdBu_r',
                           vmin=-1, vmax=1, interpolation='nearest')
            ax.set_axis_off()
    cb = fig.colorbar(im, cax=fig.add_axes([.28,.084,.54,.032]), orientation='horizontal', ticks=[-1,-.5,0,.5,1])
    cb.outline.set_visible(False)
    fig.text(.24, .099, r'$m_z$', ha='right', va='center', fontsize=13)
    save(fig, 'reversal')


def widths():
    rows = table('a')
    fig = plt.figure(figsize=(7.25, 3.1))
    for i, r in enumerate(rows):
        y = .95 - i*.147
        ax = fig.add_axes([.01, y-.055, .76, .11])
        panel(ax, r['shape'], solid=True)
        ax.set(xlim=(-1000,1000), ylim=(-103,103))
        # A common physical scale for both axes and all seven rectangles.
        ax.set_aspect('equal', adjustable='box')
        fig.text(.795, y, f"{float(r['lx_nm']):g} × {float(r['ly_nm']):g} nm", va='center', fontsize=10)
    save(fig, 'rectangles')
    fig, axs = plt.subplots(1, 2, figsize=(7.3, 2.95), layout='constrained')
    widths = [float(r['w_nm']) for r in rows]
    for ax, key, ylabel, c in zip(axs, ['core_Hd_z_mT','Hc_mid_mT'],
                                 [r'$|\mu_0 H_{d,z}|$  (mT)', r'$\mu_0 H_c$  (mT)'], [blue, orange]):
        vals = np.abs([float(r[key]) for r in rows])
        ax.plot(widths, vals, 'o-', color=c, lw=1.8, ms=5)
        ax.set(xscale='log', xlim=(230,18), ylabel=ylabel, xlabel='短边宽度  (nm)')
        ax.set_xticks(widths)
        ax.xaxis.set_major_formatter(ScalarFormatter())
        ax.xaxis.set_minor_locator(NullLocator())
        ax.grid(axis='y', color='#dce2e4')
        ax.margins(y=.13)
    save(fig, 'width_scan')


def devices():
    fig = plt.figure(figsize=(7.25, 4.25))
    for i, (name, label) in enumerate(zip(compact, ['宽环 · 环宽 58.32 nm','窄环 · 环宽 39.80 nm','开槽膜 · 边长 220 nm'])):
        x = [.15,.505,.855][i]
        panel(fig.add_axes([x-.144,.39,.288,.495]), name)
        fig.text(x,.94,label, ha='center')
    bar(fig, [.23,.245,.54,.037])
    save(fig, 'compact')
    fig = plt.figure(figsize=(7.25, 3.45))
    for i, (name, label) in enumerate(zip(array, ['四条 · 单条 200 × 50 nm', '五条 · 单条 400 × 20 nm'])):
        x = [.19,.70][i]
        panel(fig.add_axes([x-.15 if i==0 else x-.296, .41,.30 if i==0 else .592,.51]), name)
        fig.text(x,.96,label, ha='center')
    bar(fig, [.23,.248,.54,.04])
    save(fig, 'arrays')
    fig = plt.figure(figsize=(7.25, 7.9))
    labels = ['直角交叉口　探针宽 50 nm', '圆角交叉口　探针宽 50 nm', '圆角交叉口　探针宽 20 nm']
    for i, name in enumerate(hall):
        y = .738-i*.288
        ax = fig.add_axes([.02,y,.96,.22])
        panel(ax, name)
        ax.set_xlim(-350,350)
        fig.text(.50,y+.235,labels[i], ha='center', fontsize=11)
    bar(fig, [.23,.096,.54,.022])
    save(fig, 'hallbars')


def stages():
    rows = {r['shape']: r for r in table('b')}
    fig, axs = plt.subplots(1, 2, figsize=(7.25, 2.85), layout='constrained')
    for i, (ax, name) in enumerate(zip(axs, array)):
        r = rows[name]
        a, b = (np.mean(np.abs(json.loads(r[k+'_down_mT']))) for k in ('first_rev','full_flip'))
        z = np.mean(np.abs(json.loads(r['bulk_down_mT'])))
        xs, ys = ([a,b], [50,100]) if i==0 else ([a,z,b],[20,60,100])
        ax.step([a-8,*xs,b+8], [0,*ys,100], where='post', color=[blue,orange][i], lw=2)
        ax.set(yticks=[0,*ys], ylim=(-6,110), xlim=(a-8,b+8), xlabel=r'$|\mu_0 H_{\mathrm{ext}}|$  (mT)',
               title=['四条阵列','五条阵列'][i])
        ax.set_xticks(xs, [f'{x:.1f}' for x in xs], fontsize=9)
        ax.grid(color='#dce2e4')
    axs[0].set_ylabel('反向单元占比  (%)')
    save(fig, 'steps')


def remanence():
    rows = table('d')
    fig, axs = plt.subplots(1, 2, figsize=(7.3, 3.2))
    fig.subplots_adjust(left=.09, right=.99, bottom=.20, top=.82, wspace=.34)
    labels = ['方片','长方片','窄探针','窄环','窄条带']
    for i, name in enumerate(['ref_square','ref_rect4',hall[-1],'ring_w40','strip_w20']):
        rs = [r for r in rows if r['shape']==name]
        for ax, key in zip(axs, ['Mr_pos','Hc_mid_mT']):
            ax.plot([float(r['Ku_1e4']) for r in rs], [float(r[key]) for r in rs],
                    marker='os^Dv'[i], lw=1.55, ms=5, color=colors[i], label=labels[i])
            ax.set(xlim=(8.15,4.25), xlabel=r'$K_u$  ($10^4$ J/m$^3$)', xticks=[8,7,6,5.2,4.4])
            ax.grid(axis='y', color='#dce2e4')
    axs[0].set_ylabel(r'$M_r/M_s$')
    axs[1].set_ylabel(r'$\mu_0 H_c$  (mT)')
    fig.legend(*axs[0].get_legend_handles_labels(), ncol=5, loc='upper center', frameon=False, columnspacing=1.4)
    save(fig, 'remanence')


if __name__ == '__main__':
    overview()
    basics()
    reversal()
    widths()
    devices()
    stages()
    remanence()
