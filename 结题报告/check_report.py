"""校验 Markdown 报告中的数值、三线表数据和文件链接。依赖 Python 3.12+。"""
import csv
import hashlib
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
REPO = 'https://github.com/glxy404310/qah-demagnetization'
P = ROOT / 'simulations' / 'shape_comparison'
Q = ROOT / 'simulations' / 'shape_design'
MD = BASE / '基于微磁学模拟探讨量子反常霍尔效应的退磁场效应_结题报告.md'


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


def digest(s):
    tokens = re.findall(r'[−±+]?[\d⁰¹²³⁴⁵⁶⁷⁸⁹⁻₀₁₂.,]+%?', s)
    return hashlib.sha256(' '.join(tokens).encode()).hexdigest()



if __name__ == '__main__':
    tables = data_tables()
    md = read(MD).strip()
    assert digest(md) == '798d9fafe08ab543e8b23f87e695b9ecfd87a610ff504d6fddca7f03c4ef6cab', '数字有变动，请对照源数据复核正文'
    blocks = re.split(r'\n\s*\n', md)
    assert [b for b in blocks if b.startswith('|')] == [tables[i-1] for i in (1, 6, 9)]
    assert md.startswith('# ' + MD.stem.removesuffix('_结题报告') + '\n')
    assert f'[{REPO}]({REPO})' in md.split('### 项目资料与数据索引')[-1]
    assert re.findall(r'^!\[图 (\d+)', md, re.M) == list(map(str, range(1, 11)))
    for target in re.findall(r'\]\(([^)]+)\)', md):
        if not target.startswith('https://'):
            assert (BASE / target).is_file(), target
    print('PASS 结题报告数字、表格、配图与本地索引')
