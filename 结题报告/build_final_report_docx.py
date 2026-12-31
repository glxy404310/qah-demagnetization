"""从同目录 Markdown 构建课程结题报告（原生 OMML 公式 + 学术论文三线表）。
运行 python build_final_report_docx.py。
仅依赖 python-docx、lxml 与 Pillow，不启动模拟。所有路径相对于脚本自身。
编号数据表逐字段核验，正文数字经人工审校后以摘要锁定。更新数据后应重新审校相应段落与数据表。
"""
import csv
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import quote
from zipfile import ZipFile

import docx
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from lxml import etree
from PIL import Image

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
REPO = 'https://github.com/glxy404310/qah-demagnetization'
P = ROOT / 'simulations' / 'shape_comparison'
Q = ROOT / 'simulations' / 'shape_design'
MD = BASE / '基于微磁学模拟探讨量子反常霍尔效应的退磁场效应_结题报告.md'
OUT = MD.with_suffix('.docx')
if not __debug__:
    raise RuntimeError('请勿以 -O 关闭数据校验')

M_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS = {'m': M_NS, 'w': W_NS}


def read(path):
    return path.read_text(encoding='utf-8-sig')


def load(path):
    return json.loads(read(path))


def interval(pair):
    if pair is None:
        return '—'
    return '–'.join(f'{v:g}' for v in sorted(map(abs, pair)))


def hc(r):
    return interval([r['Hc_lo_mT'], r['Hc_hi_mT']])


def sci(x):
    m, e = f'{x:.2e}'.split('e')
    return f'${m}\\times 10^{{{int(e)}}}$'


def tex_num(s):
    return f'${s}$'


def tex_signed_thousands(x):
    s = f'{x:+,.2f}'.replace(',', '{,}')
    return f'${s}$'


def matrix(headers, rows, left=(0,)):
    header = headers.split(';')
    def line(values):
        assert len(values) == len(header)
        return '| ' + ' | '.join(map(str, values)) + ' |'
    return '\n'.join([line(header), line([':---' if i in left else '---:' for i in range(len(header))]),
                      *(line(row) for row in rows)])


def data_tables():
    """跨格式逐字段核验，按同一字段生成所有带编号的 LaTeX 数据表。"""
    report = read(P / 'RESULTS.md')
    checklist = read(P / 'validation/FINAL_CHECKLIST.md')
    design = read(Q / 'DESIGN_RESULTS.md')
    theory = ROOT / '理论学习资料'
    assert '交换质量' in read(theory / '理论学习总结.md')
    assert '体积平均' in read(theory / '6-后续阶段理论要点.md')
    baseline = read(ROOT / 'simulations/baseline/README.md')
    for v in ['2.8×10⁻¹⁵', '0.940862174324', '3×10⁵ A/m', '5×10⁻¹² J/m', '8×10⁴ J/m³', '0.5 / 2.21×10⁵ m/(A·s)']:
        assert v in baseline, v
    for v in ['726', '12/12', '180–185', '24 条', '82 项']:
        assert v in checklist, v
    for v in ['3.27 mT', '5.70 mT', '163.15', '163.04', '166.31', '±23 nm', '±21 nm', '±7 nm', '±3 nm']:
        assert v in report, v
    for v in ['28.3%', '55.38 mT', '51 mT', '−1.57×10⁻⁸', '−1.35×10⁻⁸', '−3.24×10⁻⁸',
              '20% 和 60%', '58.32 nm', '39.80 nm', '8.01 mT', '±121 nm', '10 ps', '20 个采样点']:
        assert v in design, v
    s = load(P / 'analysis/results.json')
    assert s['numerical_acceptance_complete'] and not (s['failed_checks'] or s['pending'])
    assert len(s['checks']) == 82 and all(s['checks'].values())
    assert len(s['verification']) == 12 and len(s['refined_coercivity']) == 6
    assert all(min(map(abs, r['remanence'])) > .999999 for r in s['metrics'])
    for r in s['verification']:
        assert r['bracket_T'] == r['tight_bracket_T'] and list(map(abs, r['bracket_T'])) == [.18, .185]
    for r in s['refined_coercivity']:
        assert (r['coercivity_low_T'], r['coercivity_high_T']) == (.18, .185)
    assert all(x['passed'] and x['final_spin_max_difference'] == 0 for x in s['reversal_trajectories'])
    assert all(abs(x['N_field'] - x['N_energy']) < 1e-12 for x in s['volume_demag_factors'])
    names = dict(square='方片', circle='圆片', rectangle='长方片')
    fields = [x for x in s['uniform_z_local_demag']['fields'] if x['cell_nm'] == 1]
    assert [r['shape'] for r in fields] == list(names)
    assert round(abs(fields[1]['core']['B_mT'] - fields[2]['core']['B_mT']), 2) == 3.27
    assert round(abs(fields[1]['all']['B_mT'] - fields[2]['all']['B_mT']), 2) == 5.70
    z = '$N_z$'
    tables = [matrix(f'形状;全片 {z};核心等效 {z};核心场;边缘场;边缘占比',
                     [[names[r['shape']], f"{r['all']['N']:.6f}", f"{r['core']['N']:.6f}",
                       tex_num(f"{r['core']['B_mT']:.2f}"), tex_num(f"{r['edge']['B_mT']:.2f}"),
                       f"{r['edge']['cells']/r['all']['cells']:.2%}"] for r in fields])]
    energy = []
    for r in s['domain_energy_comparison']:
        vals = [r['delta_' + k + '_J_m3'] for k in ('demag', 'exchange', 'anisotropy', 'total')]
        assert vals[0] < 0 < vals[-1] and abs(sum(vals[:3]) - vals[-1]) < 1e-6
        energy.append([names[r['shape']], *[tex_signed_thousands(x) for x in vals],
                       f"{r['domain_mean_abs_mz']:.5f}"])
    tables.append(matrix(r'形状;退磁;交换;各向异性;总差值;$\langle \lvert m_z \rvert \rangle$', energy))
    fa = load(P / 'validation/final_audit.json')
    ref_map = {(r['shape'], r['cell_nm'], r['branch'], r['stop']): r['min_norm'] for r in fa['refined_reversal']}
    ref_rows = []
    for key, cn_name in names.items():
        dn_str = f"{ref_map[key, 2, 0, .01]:.4f} / {ref_map[key, 1, 0, .01]:.4f}"
        up_str = f"{ref_map[key, 2, 1, .01]:.4f} / {ref_map[key, 1, 1, .01]:.4f}"
        ref_rows.append([cn_name, dn_str, up_str])
    tables.append(matrix(r'形状;下降支 $-185\ \mathrm{mT}$;返回支 $+185\ \mathrm{mT}$', ref_rows))
    groups = []
    n_fields = 0
    for g, n in zip('abcde', (7, 12, 3, 26, 4)):
        path = Q / 'analysis' / f'group_{g}_summary'
        rows = load(path.with_suffix('.json'))
        with path.with_suffix('.csv').open(encoding='utf-8-sig', newline='') as f:
            csvrows = list(csv.DictReader(f))
        assert len(rows) == len(csvrows) == n
        for item, raw in zip(rows, csvrows):
            assert raw.keys() == item.keys()
            for k, v in item.items():
                assert raw[k] == (str(v) if v is not None else ''), (g, item['shape'], k)
                n_fields += 1
            if g in 'abd':
                d, u = (item['bulk_down_mT'], item['bulk_up_mT']) if g == 'b' else (item['bc_down_mT'], item['bc_up_mT'])
                assert [(u[0] - d[1]) / 2, (u[1] - d[0]) / 2] == [item['Hc_lo_mT'], item['Hc_hi_mT']]
        groups.append(rows)
    a, b_rows, c, d_rows, e_rows = groups
    b = {x['shape']: x for x in b_rows}
    d = {(x['shape'], x['Ku_1e4']): x for x in d_rows}
    e = {x['shape']: x for x in e_rows}
    assert all(x['area_nm2'] == 40000 and x['llg_flipped'] for x in a)
    assert round(a[-1]['core_Hd_z_mT'] - a[0]['core_Hd_z_mT'], 2) == 55.38
    assert a[-1]['Hc_mid_mT'] - a[0]['Hc_mid_mT'] == 51
    assert round(5100 / a[0]['Hc_mid_mT'], 1) == 28.3
    tables.append(matrix(f'长 $\\times$ 宽;$w/\\ell_{{\\mathrm{{ex}}}}$;全片 {z};核心等效 {z};核心场;矫顽场;最小模长',
                         [[f"${x['lx_nm']:g} \\times {x['w_nm']:g}$", f"{x['w_over_lex']:.1f}", f"{x['Nz_full']:.5f}",
                           f"{x['Nz_core']:.5f}", tex_num(f"-{abs(x['core_Hd_z_mT']):.2f}"), hc(x),
                           f"{x['llg_min_mnorm']:.4f}"] for x in a]))
    arrays = []
    for n, size in [(4, '200x50'), (5, '400x20')]:
        for gap in (10, 20, 40):
            x = b[f'array_{n}x{size}_g{gap}']
            fr = interval(x['first_rev_down_mT'])
            assert x['multi_step'] and fr == interval(x['first_rev_up_mT'])
            assert (fr == hc(x)) == (n == 4)
            assert abs(sum(x['full_flip_down_mT']) - sum(x['first_rev_down_mT'])) / 2 == x['plateau_width_mT']
            arrays.append([n, gap, fr, hc(x), interval(x['full_flip_down_mT']), interval(x['full_flip_up_mT']),
                           int(x['plateau_width_mT'])])
    tables.append(matrix('条数;间隙;首次反向;双支过零;完全翻转（降）;完全翻转（返）;降支间距', arrays, ()))
    compact = []
    for key, name, area, field in [('ref_circle', '实心圆', '中心', 'core'), ('ring_w58', '宽环', '环中线带', 'midline_band'),
                                   ('ring_w40', '窄环', '环中线带', 'midline_band'), ('slotted_frame', '开槽膜', '内条核心', 'core')]:
        x = b[key]
        compact.append([name, f"{x['area_nm2']:,.0f}", f"{x['Nz_full']:.5f}", area,
                        tex_num(f"-{abs(x[field+'_Hd_z_mT']):.2f}"), hc(x)])
    tables.append(matrix(f'几何;面积;全片 {z};取样区;局部场;矫顽场', compact, (0, 3)))
    tables.append(matrix('探针;尺寸组合;交叉中心;沟道中段;超量;矫顽场',
                         [[name, ' / '.join(f'{x[k]:g}' for k in ('lc_nm', 'wp_nm', 'rf_nm')),
                           tex_num(f"-{abs(x['cross_Hd_z_mT']):.2f}"), tex_num(f"-{abs(x['chan_Hd_z_mT']):.2f}"),
                           f"{x['cross_minus_chan_mT']:.2f}", hc(x)] for name, x in zip(['直角', '圆角', '窄探针'], c)]))
    r = d['strip_w20', 5.2]
    assert r['bc_down_mT'] == [-46, -45] and r['bc_up_mT'] == [44, 45] and hc(r) == '44.5–45.5'
    assert all(d[k, 5.2]['Mr_rev_frac'] == 0 for k in ('ref_square', 'ref_rect4'))
    assert round(d['ring_w40', 4.8]['zero_lowest_mz'], 5) == .00010
    assert hc(d['strip_w20', 4.8]) == '17–18'
    keys = ['ref_square', 'ref_rect4', 'hallbar_narrow_probe', 'ring_w40', 'strip_w20']
    tables.append(matrix('$K_u$;方片;长方片;窄探针 Hall bar;窄环;窄条带',
                         [[f'{ku:.1f}', *[f"{d[k,ku]['Mr_pos']:.3f}" if (k, ku) in d else '—' for k in keys]]
                          for ku in (8., 6., 5.6, 5.2, 4.8, 4.4)], ()))
    env = load(Q / 'env-spec.json')
    cpu = env['cross_validation']
    assert env['solver'] == 'magnum.np' and env['magnumnp'] == '2.2.0' and env['dtype'] == 'torch.float64'
    assert cpu['solver'] == 'OOMMF 2.0b0' and cpu['mesh_nm'] == 2 and cpu['branch'] == 'descending'
    assert set(cpu['shapes']) == {x['shape'] for x in e_rows if x['Hc_oommf_2nm_down']}
    assert set(cpu['shapes']) == {'ref_square', 'strip_w20', 'ring_w40'}
    labels = dict(ref_square='方片', hallbar_narrow_probe='窄探针', ring_w40='窄环', strip_w20='窄条带')
    assert list(e) == list(labels)
    cols = ('Hc_2nm_std', 'Hc_1nm', 'Hc_tol005', 'Hc_eps1e4', 'Hc_eps1e2', 'Hc_oommf_2nm_down')
    for key in cols[:-1]:
        assert all(x[key][1] < y[key][0] for x, y in zip(e_rows, e_rows[1:]))
    assert all(x[cols[0]] == x[cols[2]] == x[cols[4]] for x in e_rows)
    assert f"{max(x['dNz_mesh'] for x in e_rows):.2e}" == '8.80e-04'
    assert f"{max(x['dMr_mesh'] for x in e_rows):.2e}" == '3.07e-08'
    tables.append(matrix(r'几何;$2\ \mathrm{nm}$;$1\ \mathrm{nm}$;严格;$\varepsilon = 10^{-4}$;$\varepsilon = 10^{-2}$;CPU 降支',
                         [[labels[k], *[interval(x[key]) for key in cols]] for k, x in e.items()]))
    audit = load(Q / 'analysis/integrity_audit.json')
    counts = audit['counts']
    assert audit['status'] == 'PASS' and not audit['failures']
    assert [counts[k] for k in ('passed', 'GPU_field_solves', 'GPU_zero_initializations', 'OOMMF_points', 'LLG_paths')] == [67, 9217, 130, 30, 31]
    assert counts['GPU_field_rows'] == 9473 and counts['GPU_field_rows'] - counts['reused_anchors'] == counts['GPU_field_solves']
    assert audit['p_cutoff']['all_passed'] and audit['p_cutoff']['checked'] == audit['p_cutoff']['required'] == 10
    lim = audit['iteration_limits']
    assert lim['bb_maxiter'] == {'20000': 35, '80000': 26, '100000': 3} and lim['oommf_iteration_limit'] == {'150000': 3}
    ext = lim['array_extension_bb_maxiter']
    assert (ext['cases'], ext['branches'], ext['appended_points'], ext['default_bb_maxiter']) == (4, 8, 45, 100000)
    gdp = audit['group_d_protocol']
    assert (gdp['cases'], gdp['resolved_branches'], gdp['seed_checked'], gdp['seed_drift']) == (26, 52, 3668, 0)
    retries = {x['shape'] for x in a + b_rows if x['llg_field_mT'] ==
               (x['first_rev_down_mT'] if 'first_rev_down_mT' in x else x['bc_down_mT'])[0] - 1}
    assert retries == set(audit['retry_minus_1mT']) and len(retries) == 5
    for s_name in retries:
        rp = Q / 'runs' / f'{s_name}_2nm_Ku80k_eps0.001_tol0.01' / 'nuc_retry_summary.json'
        assert rp.is_file(), rp
        rd = load(rp)
        assert rd.get('llg_any_reversed', rd.get('llg_flipped')) is True, s_name
    spatial = []
    for k, field, extra in zip(('ref_square', 'strip_w20', 'ring_w40', 'hallbar_narrow_probe'),
                               (-185, -250, -225, -212), (3, 18, 18, 15)):
        x = e[k]
        assert field == x['llg_field_1nm_mT'] == audit['replays_1nm'][k]['b_target_mT']
        assert extra == x['overdrive_1nm_mT']
        assert x['nuc_converged_sustained_1nm'] and x['nuc_energy_nonincreasing_1nm'] == (k == 'ref_square')
        assert x['nuc_first_step_1nm'] < x['nuc_bulk_step_1nm'] < x['nuc_final_step_1nm']
        spatial.append([labels[k], tex_num(f"-{abs(x['llg_field_2nm_mT']):g}"), tex_num(f'-{abs(field)}'), extra,
                        *[f"$\\pm {x[f'nuc_{axis}_range_1nm'][1]:.1f}$" for axis in ('x', 'y')], f"{x['nuc_first_cells_1nm']:,}"])
    tables.append(matrix(r'几何;$2\ \mathrm{nm}$ 场;$1\ \mathrm{nm}$ 场;$\Delta b$;$x$ 范围;$y$ 范围;反向单元数', spatial))
    fft = []
    for k, expected_spd in (('ring_w40', 1.50), ('hallbar_narrow_probe', 3.59)):
        f = audit['replays_1nm'][k]['fft']
        assert round(f['speedup'], 2) == expected_spd, (k, f['speedup'])
        errors = f['field_errors']
        assert set(errors) == {'preflip', 'seeded', 'first_reverse', 'bulk_flip', 'converged'}
        maximum, relative, local = [max(v[name] for v in errors.values()) for name in
                                    ('max_abs_mu0H_T', 'relative_inf', 'max_pointwise_relative')]
        m_loc, e_loc = f'{local:.2e}'.split('e')
        loc_uni = m_loc + '×10' + str(int(e_loc)).translate(str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹'))
        assert maximum < 1e-15 and relative < 1e-12 < local and loc_uni in design
        fft.append([labels[k], *[f"${'\\times '.join(map(str, f[key]))}$" for key in ('native_fft_xyz', 'padded_fft_xyz')],
                    sci(maximum), sci(relative)])
    tables.append(matrix('几何;原生尺寸;补零尺寸;绝对误差;全局相对误差', fft))
    print(f'PASS 一阶段 82 项、12 支；A–E 共 {sum(map(len, groups))} 行、{n_fields} 字段 CSV/JSON 一致；二阶段 67/67；重放与 FFT 通过')
    return tables


# ----------------- 原生 LaTeX -> Word OMML 转换引擎 -----------------

LATEX_SYMBOLS = {
    '\\mu': ('μ', 'i'),
    '\\alpha': ('α', 'i'),
    '\\gamma': ('γ', 'i'),
    '\\sigma': ('σ', 'i'),
    '\\varepsilon': ('ε', 'i'),
    '\\epsilon': ('ϵ', 'i'),
    '\\Omega': ('Ω', 'p'),
    '\\Delta': ('Δ', 'p'),
    '\\ell': ('ℓ', 'i'),
    '\\infty': ('∞', 'p'),
    '\\nabla': ('∇', 'p'),
    '\\times': ('×', 'p'),
    '\\cdot': ('·', 'p'),
    '\\approx': ('≈', 'p'),
    '\\le': ('≤', 'p'),
    '\\ge': ('≥', 'p'),
    '\\pm': ('±', 'p'),
    '\\mp': ('∓', 'p'),
    '\\in': ('∈', 'p'),
    '\\to': ('→', 'p'),
    '\\langle': ('⟨', 'p'),
    '\\rangle': ('⟩', 'p'),
    '\\lvert': ('|', 'p'),
    '\\rvert': ('|', 'p'),
    '\\|': ('‖', 'p'),
    '\\circ': ('°', 'p'),
    '\\ ': ('\u2009', 'p'),
    '\\,': ('\u2009', 'p'),
    '\\%': ('%', 'p'),
}


def m_el(name, **attrs):
    el = etree.Element(f'{{{M_NS}}}{name}')
    for k, v in attrs.items():
        el.set(f'{{{M_NS}}}{k}', str(v))
    return el


def w_el(name, **attrs):
    el = etree.Element(f'{{{W_NS}}}{name}')
    for k, v in attrs.items():
        el.set(f'{{{W_NS}}}{k}', str(v))
    return el


def m_run(text, size_pt, sty=None, color='000000'):
    r = m_el('r')
    if sty is not None:
        mrpr = m_el('rPr')
        if sty == 'p':
            mrpr.append(m_el('sty', val='p'))
        elif sty == 'b':
            mrpr.append(m_el('sty', val='b'))
        elif sty == 'bi':
            mrpr.append(m_el('sty', val='bi'))
        elif sty == 'i':
            mrpr.append(m_el('sty', val='i'))
        r.append(mrpr)
    wrpr = w_el('rPr')
    rf = w_el('rFonts')
    rf.set(f'{{{W_NS}}}ascii', 'Cambria Math')
    rf.set(f'{{{W_NS}}}hAnsi', 'Cambria Math')
    rf.set(f'{{{W_NS}}}cs', 'Cambria Math')
    wrpr.append(rf)
    sz = str(int(round(size_pt * 2)))
    wrpr.append(w_el('sz', val=sz))
    wrpr.append(w_el('szCs', val=sz))
    if color:
        wrpr.append(w_el('color', val=color))
    r.append(wrpr)
    t = m_el('t')
    t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    t.text = text
    r.append(t)
    return r


def tokenize_latex(expr):
    tokens = []
    i, n = 0, len(expr)
    while i < n:
        ch = expr[i]
        if ch in ' \t\r\n':
            i += 1
            continue
        if ch == '\\':
            if i + 1 < n and expr[i + 1] in ' ,|{}[]()%':
                tokens.append(('CMD', expr[i:i + 2]))
                i += 2
            else:
                j = i + 1
                while j < n and expr[j].isalpha():
                    j += 1
                tokens.append(('CMD', expr[i:j]))
                i = j
        elif ch in '{}^_':
            tokens.append((ch, ch))
            i += 1
        elif ch.isdigit() or (ch == '.' and i + 1 < n and expr[i + 1].isdigit()):
            j = i + 1
            while j < n and (expr[j].isdigit() or expr[j] == '.'):
                j += 1
            tokens.append(('NUM', expr[i:j]))
            i = j
        elif ch.isalpha():
            tokens.append(('ALPHA', ch))
            i += 1
        else:
            tokens.append(('SYM', ch))
            i += 1
    return tokens


class LatexParser:
    def __init__(self, tokens, size_pt, color='000000'):
        self.tokens = tokens
        self.pos = 0
        self.size_pt = size_pt
        self.color = color

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def pop(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse_seq(self, stop=None, style_override=None):
        nodes = []
        while self.pos < len(self.tokens):
            tok = self.peek()
            if stop and tok == stop:
                break
            if tok == ('CMD', '\\right'):
                break
            # 特殊处理 \ ^\circ 写成规范度符号 °
            if (tok == ('CMD', '\\ ') and self.pos + 2 < len(self.tokens)
                    and self.tokens[self.pos + 1] == ('^', '^')
                    and self.tokens[self.pos + 2] == ('CMD', '\\circ')):
                self.pos += 3
                nodes.append(m_run('\u2009°', self.size_pt, 'p', self.color))
                continue
            if (tok == ('^', '^') and self.pos + 1 < len(self.tokens)
                    and self.tokens[self.pos + 1] == ('CMD', '\\circ')):
                self.pos += 2
                nodes.append(m_run('°', self.size_pt, 'p', self.color))
                continue
            nodes.extend(self.parse_item(style_override))
        return nodes

    def parse_group_nodes(self, style_override=None):
        tok = self.peek()
        if tok == ('{', '{'):
            self.pop()
            nodes = self.parse_seq(stop=('}', '}'), style_override=style_override)
            assert self.peek() == ('}', '}'), f'Unclosed brace at {self.pos}: {self.tokens}'
            self.pop()
            return nodes
        return self.parse_atom(style_override)

    def parse_item(self, style_override=None):
        tok = self.peek()
        if tok == ('CMD', '\\int'):
            return [self.parse_integral(style_override)]
        base = self.parse_atom(style_override)
        sub_nodes = None
        sup_nodes = None
        while self.peek() in (('_', '_'), ('^', '^')):
            op = self.pop()[0]
            arg = self.parse_group_nodes(style_override)
            if op == '_':
                sub_nodes = arg
            else:
                sup_nodes = arg
        if sub_nodes is not None and sup_nodes is not None:
            el = m_el('sSubSup')
            e = m_el('e')
            for n in base:
                e.append(n)
            s = m_el('sub')
            for n in sub_nodes:
                s.append(n)
            p = m_el('sup')
            for n in sup_nodes:
                p.append(n)
            el.extend([e, s, p])
            return [el]
        if sub_nodes is not None:
            el = m_el('sSub')
            e = m_el('e')
            for n in base:
                e.append(n)
            s = m_el('sub')
            for n in sub_nodes:
                s.append(n)
            el.extend([e, s])
            return [el]
        if sup_nodes is not None:
            el = m_el('sSup')
            e = m_el('e')
            for n in base:
                e.append(n)
            p = m_el('sup')
            for n in sup_nodes:
                p.append(n)
            el.extend([e, p])
            return [el]
        return base

    def parse_integral(self, style_override=None):
        self.pop()  # \int
        sub_nodes = None
        sup_nodes = None
        while self.peek() in (('_', '_'), ('^', '^')):
            op = self.pop()[0]
            arg = self.parse_group_nodes(style_override)
            if op == '_':
                sub_nodes = arg
            else:
                sup_nodes = arg
        body = self.parse_seq(style_override=style_override)
        nary = m_el('nary')
        pr = m_el('naryPr')
        pr.append(m_el('chr', val='∫'))
        pr.append(m_el('limLoc', val='subSup'))
        if sub_nodes is None:
            pr.append(m_el('subHide', val='1'))
        if sup_nodes is None:
            pr.append(m_el('supHide', val='1'))
        nary.append(pr)
        sub = m_el('sub')
        if sub_nodes:
            for n in sub_nodes:
                sub.append(n)
        sup = m_el('sup')
        if sup_nodes:
            for n in sup_nodes:
                sup.append(n)
        e = m_el('e')
        for n in body:
            e.append(n)
        nary.extend([sub, sup, e])
        return nary

    def parse_atom(self, style_override=None):
        tok = self.pop()
        kind, val = tok
        if kind == '{':
            # 处理千位分隔符 {,}
            if self.peek() == ('SYM', ',') and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1] == ('}', '}'):
                self.pop()
                self.pop()
                return [m_run(',', self.size_pt, 'p', self.color)]
            nodes = self.parse_seq(stop=('}', '}'), style_override=style_override)
            assert self.peek() == ('}', '}'), f'Unclosed group: {self.tokens}'
            self.pop()
            return nodes
        if kind == 'CMD':
            if val == '\\frac':
                num = self.parse_group_nodes(style_override)
                den = self.parse_group_nodes(style_override)
                f = m_el('f')
                nf, df = m_el('num'), m_el('den')
                for n in num:
                    nf.append(n)
                for n in den:
                    df.append(n)
                f.extend([nf, df])
                return [f]
            if val == '\\sqrt':
                inner = self.parse_group_nodes(style_override)
                rad = m_el('rad')
                pr = m_el('radPr')
                pr.append(m_el('degHide', val='1'))
                rad.append(pr)
                rad.append(m_el('deg'))
                e = m_el('e')
                for n in inner:
                    e.append(n)
                rad.append(e)
                return [rad]
            if val == '\\mathrm':
                return self.parse_group_nodes(style_override='p')
            if val == '\\mathbf':
                return self.parse_group_nodes(style_override='b')
            if val == '\\left':
                beg_tok = self.pop()
                beg_chr = beg_tok[1] if beg_tok[0] != 'CMD' else LATEX_SYMBOLS.get(beg_tok[1], (beg_tok[1], 'p'))[0]
                inner = self.parse_seq(style_override=style_override)
                assert self.peek() == ('CMD', '\\right'), f'Expected \\right at {self.pos}: {self.tokens}'
                self.pop()
                end_tok = self.pop()
                end_chr = end_tok[1] if end_tok[0] != 'CMD' else LATEX_SYMBOLS.get(end_tok[1], (end_tok[1], 'p'))[0]
                d = m_el('d')
                dpr = m_el('dPr')
                dpr.append(m_el('begChr', val=beg_chr))
                dpr.append(m_el('endChr', val=end_chr))
                d.append(dpr)
                e = m_el('e')
                for n in inner:
                    e.append(n)
                d.append(e)
                return [d]
            if val in LATEX_SYMBOLS:
                ch, default_sty = LATEX_SYMBOLS[val]
                return [m_run(ch, self.size_pt, style_override or default_sty, self.color)]
            raise ValueError(f'Unsupported LaTeX command: {val}')
        if kind == 'NUM':
            return [m_run(val, self.size_pt, style_override or 'p', self.color)]
        if kind == 'ALPHA':
            return [m_run(val, self.size_pt, style_override or 'i', self.color)]
        if kind == 'SYM':
            ch = '−' if val == '-' else val
            return [m_run(ch, self.size_pt, style_override or 'p', self.color)]
        raise ValueError(f'Unexpected token: {tok}')


def latex_to_omml(expr, size_pt=10.5, display=False, color='000000'):
    tokens = tokenize_latex(expr)
    parser = LatexParser(tokens, size_pt, color)
    nodes = parser.parse_seq()
    assert parser.pos == len(tokens), f'Unparsed tokens in {expr}: {tokens[parser.pos:]}'
    omath = m_el('oMath')
    for n in nodes:
        omath.append(n)
    if display:
        para = m_el('oMathPara')
        para.append(omath)
        return para
    return omath


# ----------------- 学术论文风格排版与标准三线表 -----------------

BLACK, GRAY = '000000', '444444'
WIDTHS = [[5.0, 5.0, 5.0],
          [1.9, 2.6, 3.1, 2.5, 2.5, 2.4],
          [1.9, 2.6, 2.6, 2.8, 2.6, 2.5],
          [3.0, 6.0, 6.0],
          [2.4, 1.45, 2.1, 2.55, 2.05, 2.25, 2.2],
          [1.2, 1.2, 2.15, 2.15, 3.1, 3.1, 2.1],
          [2.2, 2.4, 2.5, 2.8, 2.6, 2.5],
          [2.0, 3.45, 2.6, 2.6, 1.95, 2.4],
          [1.7, 2.3, 2.5, 3.6, 2.3, 2.6],
          [1.95, 2.1, 2.1, 2.1, 2.15, 2.15, 2.45],
          [2.1, 2.2, 2.2, 1.2, 2.2, 2.2, 2.9],
          [2.2, 3.2, 3.2, 3.0, 3.4]]
FIGS = [P / 'figures/reversal_trajectory.png', Q / 'figures/group_a_width_scan.png',
        Q / 'figures/group_c_hallbar_comparison.png']


def tag(name, **attrs):
    el = OxmlElement('w:' + name)
    for k, v in attrs.items():
        el.set(qn('w:' + k), str(v))
    return el


def font(obj, size, color=BLACK, bold=False, sans=False, italic=False):
    obj.font.name = 'Times New Roman' if not sans else 'Arial'
    obj.font.size = Pt(size)
    obj.font.color.rgb = RGBColor.from_string(color)
    obj.font.bold = bold
    obj.font.italic = italic
    fonts = obj._element.get_or_add_rPr().rFonts
    for key in list(fonts.attrib):
        if 'theme' in key.lower():
            del fonts.attrib[key]
    fonts.set(qn('w:eastAsia'), 'SimHei' if sans else 'SimSun')
    return obj


def layout(p, before=0, after=5, line=18, align=Align.JUSTIFY, keep=False):
    p.alignment = align
    f = p.paragraph_format
    f.space_before = Pt(before)
    f.space_after = Pt(after)
    f.line_spacing = Pt(line) if line else 1.0
    f.keep_with_next = keep
    f.widow_control = True
    p._p.get_or_add_pPr().append(tag('snapToGrid', val=0))
    return p


def rich(p, s, size=10.5, color=BLACK, bold=False, sans=False, italic=False):
    pattern = r'(\*\*[^*\n]+?\*\*|\*[^*\n]+?\*|\$[^$\n]+?\$|\[.+?\]\(.+?\)|〔[^〕]+〕)'
    for piece in re.split(pattern, s):
        if not piece:
            continue
        if piece.startswith('**') and piece.endswith('**') and len(piece) > 4:
            rich(p, piece[2:-2], size, color, True, sans, italic)
        elif piece.startswith('*') and piece.endswith('*') and len(piece) > 2:
            rich(p, piece[1:-1], size, color, bold, sans, True)
        elif piece.startswith('$') and piece.endswith('$') and len(piece) > 2:
            p._p.append(latex_to_omml(piece[1:-1], size_pt=size, display=False, color=color))
        elif piece.startswith('〔'):
            font(p.add_run(piece), 9, GRAY, False, False, False)
        elif (match := re.fullmatch(r'\[(.+?)\]\((.+?)\)', piece)):
            label, link = match.groups()
            if link == REPO:
                target = REPO
            else:
                path = (BASE / link).resolve()
                assert path.is_file(), link
                target = REPO + '/blob/main/' + quote(path.relative_to(ROOT).as_posix())
            rel = p.part.relate_to(target, RT.HYPERLINK, is_external=True)
            node = tag('hyperlink')
            node.set(qn('r:id'), rel)
            run = font(p.add_run(label), size, BLACK, False, False, False)
            run.font.underline = True
            node.append(run._r)
            p._p.append(node)
        else:
            font(p.add_run(piece), size, color, bold, sans, italic)


def table(doc, text, index):
    """标准学术论文黑白三线表：顶底 1.5 pt 粗黑线，表头下 0.75 pt 细黑线，无底纹、无竖线。"""
    data = [[s.strip() for s in row.strip('|').split('|')] for row in text.splitlines()]
    align = data.pop(1)
    widths = WIDTHS[index]
    assert len(widths) == len(align)
    t = doc.add_table(rows=0, cols=len(widths))
    t.autofit = False
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for col, w in zip(t.columns, widths):
        col.width = Cm(w)
    prop = t._tbl.tblPr
    borders = tag('tblBorders')
    for edge in ('top', 'bottom', 'left', 'right', 'insideH', 'insideV'):
        if edge in ('top', 'bottom'):
            borders.append(tag(edge, val='single', sz=12, color=BLACK))
        else:
            borders.append(tag(edge, val='nil'))
    prop.append(borders)
    margins = tag('tblCellMar')
    for side, v in [('left', 60), ('right', 60), ('top', 45), ('bottom', 45)]:
        margins.append(tag(side, w=v, type='dxa'))
    prop.append(margins)
    for i, row in enumerate(data):
        tr = t.add_row()
        trpr = tr._tr.get_or_add_trPr()
        trpr.append(tag('cantSplit'))
        if i == 0:
            trpr.append(tag('tblHeader'))
        for j, (cell, value) in enumerate(zip(tr.cells, row)):
            cell.width = Cm(widths[j])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if i == 0:
                tc_bdr = tag('tcBorders')
                tc_bdr.append(tag('bottom', val='single', sz=6, color=BLACK))
                cell._tc.get_or_add_tcPr().append(tc_bdr)
            al = Align.CENTER if index == 0 else (Align.RIGHT if align[j].endswith(':') else Align.LEFT)
            p = layout(cell.paragraphs[0], 0, 0, 16 if index == 0 else 14.5, al, i == 0)
            size = 10.5 if index == 0 else 9.5
            rich(p, value, size, BLACK, bold=(i == 0), sans=False)


def setup(title):
    doc = Document()
    doc.core_properties.title = title
    doc.core_properties.author = '南京大学物理学院电磁学课程项目'
    doc.core_properties.subject = '退磁场、局域成核与面外磁化稳定性'
    doc.core_properties.comments = ''
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.45)
    sec.top_margin = sec.bottom_margin = Cm(1.95)
    for name, sz in [('Normal', 10.5), ('Title', 22), ('Heading 1', 15), ('Heading 2', 13), ('Heading 3', 11.5), ('Caption', 9.5)]:
        st = doc.styles[name]
        font(st, sz, BLACK, name not in ('Normal', 'Caption'), name != 'Normal')
        for border in st.element.xpath('./w:pPr/w:pBdr'):
            border.getparent().remove(border)
    for elem in sec._sectPr.xpath('./w:docGrid'):
        sec._sectPr.remove(elem)
    return doc


def digest(s):
    tokens = re.findall(r'[−±+]?[\d⁰¹²³⁴⁵⁶⁷⁸⁹⁻₀₁₂.,]+%?', s)
    return hashlib.sha256(' '.join(tokens).encode()).hexdigest()


def build():
    all_tables = data_tables()
    # 按源数据表的原始顺序编号，正文依次选取区域场、连通结构、阵列、剩磁与数值复核。
    selected = (1, 6, 5, 8, 9)
    md = read(MD).strip()
    blocks = re.split(r'\n\s*\n', md)
    title = blocks[0].removeprefix('# ')
    assert title == MD.stem.removesuffix('_结题报告')
    repo_entry = f'〔仓库〕项目源码、报告与数据见 [{REPO}]({REPO})。'
    assert md.count(repo_entry) == 1 and '### 项目资料与数据索引\n\n' + repo_entry in md
    assert digest(md) == 'a1f2c3f58c857532fc0f7714fa603bc4026dd3a4da93da602e094f45b3ba8c55', '数字有变动，请对照源数据复核正文'
    doc = setup(title)
    rich(layout(doc.add_paragraph(), 0, 6, 16, Align.CENTER), blocks[2] + '　' + blocks[3], 10)
    rich(layout(doc.add_paragraph(style='Title'), 0, 4, 25, Align.CENTER), title, 16, BLACK, True, True)
    rich(layout(doc.add_paragraph(), 0, 5, 18, Align.CENTER), blocks[1], 11)
    figures = []
    nt = 0
    for block in blocks[4:]:
        if block.startswith('|'):
            source = selected[nt]
            assert block == all_tables[source - 1], f'表 {nt + 1} 与源数据不符'
            table(doc, block, source)
            nt += 1
        elif block.startswith('#'):
            hashes, s = block.split(' ', 1)
            level = len(hashes) - 1
            no = s.split('　')[0]
            new = no in ('3', '4', '5', '6')
            size = {1: 15, 2: 13, 3: 11.5}[level]
            p = layout(doc.add_paragraph(style=f'Heading {level}'), 0 if new else (16 if s == '摘要' else 8),
                       6, size + 8, Align.LEFT, True)
            p.paragraph_format.page_break_before = new
            rich(p, s, size, BLACK, True, True)
        elif block.startswith('!['):
            caption, link = re.fullmatch(r'!\[(.+)\]\((.+)\)', block).groups()
            path = (BASE / link).resolve()
            i = len(figures)
            assert path == FIGS[i]
            assert caption.startswith(f'图 {i+1}　')
            with Image.open(path) as image:
                if i >= 1:
                    assert all(round(x) == 300 for x in image.info['dpi'])
                image.verify()
            figures.append(path)
            p = layout(doc.add_paragraph(), 4, 0, None, Align.CENTER, True)
            im = p.add_run().add_picture(str(path), width=Cm([13.4, 15.4, 12.5][i]))
            im._inline.docPr.set('descr', caption)
            p = layout(doc.add_paragraph(style='Caption'), 2, 6, 15, Align.CENTER)
            rich(p, caption, 9.5, BLACK, False, False)
        elif block.startswith('**表 '):
            p = layout(doc.add_paragraph(style='Caption'), 6, 3, 15, Align.LEFT, True)
            p.paragraph_format.page_break_before = nt == 2
            rich(p, block, 9.5, BLACK, True, False)
        elif block.startswith('$$') and block.endswith('$$'):
            p = layout(doc.add_paragraph(), 4, 6, 20, Align.CENTER)
            p._p.append(latex_to_omml(block[2:-2].strip(), size_pt=11.5, display=True, color=BLACK))
        elif block.startswith('〔') or re.match(r'^\[\d+\]\s', block):
            rich(layout(doc.add_paragraph(), 0, 3, 15, Align.LEFT), block, 9.5, BLACK, False, False)
        else:
            p = layout(doc.add_paragraph(), 4 if doc._body._body[-2].tag == qn('w:tbl') else 0,
                       5, 17, Align.JUSTIFY)
            rich(p, block, 10 if block.startswith('**关键词') else 10.5)
    assert nt == len(selected) == 5 and figures == FIGS
    doc.save(OUT)
    check(OUT, figures, md)


def check(path, figures, md):
    doc = Document(path)
    paras = doc.paragraphs
    all_text = '\n'.join([p.text for p in paras] + [c.text for t in doc.tables for row in t.rows for c in row.cells])
    residual = {s: all_text.count(s) for s in ('**', '*', '###', '$', '<sub>', '</sub>', '<sup>', '</sup>', '![', '](', '\\mu', '\\ell', '\\frac', '\\mathrm', '\\mathbf', '@@')}
    assert not any(residual.values()), residual
    assert len(doc.tables) == 5 and len(doc.inline_shapes) == len(figures) == 3
    omaths = doc.element.findall(f'.//{{{M_NS}}}oMath')
    omath_paras = doc.element.findall(f'.//{{{M_NS}}}oMathPara')
    assert len(omaths) == len(re.findall(r'\$\$[^$]+\$\$|\$[^$\n]+\$', md)) and len(omath_paras) == 1, (len(omaths), len(omath_paras))
    assert len(doc.element.xpath('.//w:tbl//w:shd')) == 0, '检测到表格存在底纹填充，不符合朴素三线表要求'
    assert len(doc.element.xpath('.//w:i[not(@w:val="0") and not(@w:val="false")]')) == 6
    targets = [doc.part.rels[h.get(qn('r:id'))].target_ref for h in doc.element.xpath('.//w:hyperlink')]
    assert len(targets) == 16 and targets[0] == REPO
    assert all(t.startswith(REPO + '/blob/main/') for t in targets[1:])
    assert [int(m[1]) for p in paras if (m := re.match(r'图 (\d+)　', p.text))] == list(range(1, 4))
    assert [int(m[1]) for p in paras if (m := re.match(r'表 (\d+)　', p.text))] == list(range(1, 6))
    assert all(Cm(12.5) <= x.width <= Cm(15.5) for x in doc.inline_shapes)
    with ZipFile(path) as z:
        assert z.testzip() is None
        assert {z.read(n) for n in z.namelist() if n.startswith('word/media/')} == {p.read_bytes() for p in figures}
        assert not any(n.startswith(('word/header', 'word/footer')) for n in z.namelist())
    chapters = [p.text for p in paras if p.style.name == 'Heading 1' and p.text[0].isdigit()]
    assert len(chapters) == 6
    print('PASS DOCX', docx.__version__, '章节', len(chapters), '段落', len(paras), '表格', len(doc.tables), '图片', len(doc.inline_shapes),
          '原生OMML公式', len(omaths), '独立公式块', len(omath_paras), '表格底纹数', 0)
    print('汉字', len(re.findall('[一-鿿]', all_text)), 'Markdown 字符', len(md), '残留', residual)
    print(path)


if __name__ == '__main__':
    build()
