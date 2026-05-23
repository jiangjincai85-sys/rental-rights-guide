"""
ROI + LTV 计算器（0.11元单价版）
计算逻辑：
  产出 = N × B1-A1 × B2-A2 × P ÷ 10000
  有负→负规则（任意因子为负则结果强制为负）
  LTV = 产出价值(元) / 日均活跃人数
"""

import pandas as pd
import numpy as np
import json
import os

UNIT_PRICE = 0.11  # 打开理由/消耗 收益单价（元/次）

Q_LIST = ['2024-Q2','2024-Q3','2024-Q4','2025-Q1','2025-Q2','2025-Q3','2025-Q4','2026-Q1']

QUARTERS = {
    '2024-Q2': ('2024-04-01','2024-06-30'),
    '2024-Q3': ('2024-07-01','2024-09-30'),
    '2024-Q4': ('2024-10-01','2024-12-31'),
    '2025-Q1': ('2025-01-01','2025-03-31'),
    '2025-Q2': ('2025-04-01','2025-06-30'),
    '2025-Q3': ('2025-07-01','2025-09-30'),
    '2025-Q4': ('2025-10-01','2025-12-31'),
    '2026-Q1': ('2026-01-01','2026-03-20'),
}

Q_MONTHS = {
    '2024-Q2': ['2024-04-01','2024-05-01','2024-06-01'],
    '2024-Q3': ['2024-07-01','2024-08-01','2024-09-01'],
    '2024-Q4': ['2024-10-01','2024-11-01','2024-12-01'],
    '2025-Q1': ['2025-01-01','2025-02-01','2025-03-01'],
    '2025-Q2': ['2025-04-01','2025-05-01','2025-06-01'],
    '2025-Q3': ['2025-07-01','2025-08-01','2025-09-01'],
    '2025-Q4': ['2025-10-01','2025-11-01','2025-12-01'],
    '2026-Q1': ['2026-01-01','2026-02-01','2026-03-01'],
}

PREV_Q = {
    '2024-Q2': None,
    '2024-Q3': '2024-Q2',
    '2024-Q4': '2024-Q3',
    '2025-Q1': '2024-Q4',
    '2025-Q2': '2025-Q1',
    '2025-Q3': '2025-Q2',
    '2025-Q4': '2025-Q3',
    '2026-Q1': '2025-Q4',
}


def to_num(series):
    return pd.to_numeric(
        series.astype(str).str.replace(',','').str.replace('元','').str.strip(),
        errors='coerce').fillna(0)


def get_sheet(xl, *names):
    for n in names:
        if n in xl.sheet_names:
            return xl.parse(n)
    return None


def calc_b2a2(df_sq_s, df_dp_s, qname, id_sq, id_dp, col_sq, col_dp):
    """计算B2-A2：绝增>1w占比差（支持社群月份/季度，大盘月份/季度）"""
    prev_qname = PREV_Q[qname]
    
    # 检测社群时间列类型
    tc_sq_m = next((c for c in df_sq_s.columns if '年月' in c and '季' not in c), None)
    tc_sq_q = next((c for c in df_sq_s.columns if '年季' in c), None)
    # 检测大盘时间列类型
    tc_dp_m = next((c for c in df_dp_s.columns if '年月' in c and '季' not in c), None)
    tc_dp_q = next((c for c in df_dp_s.columns if '年季' in c), None)
    
    # 社群当季
    if tc_sq_m:
        df_sq_s['_sq_m'] = pd.to_datetime(df_sq_s[tc_sq_m], errors='coerce')
        q_m_dt = [pd.to_datetime(m) for m in Q_MONTHS[qname]]
        sub_sq_cur = df_sq_s[df_sq_s['_sq_m'].isin(q_m_dt)]
    elif tc_sq_q:
        sub_sq_cur = df_sq_s[df_sq_s[tc_sq_q] == qname]
    else:
        return 0.0
    
    # 大盘当季
    if tc_dp_q:
        sub_dp_cur = df_dp_s[df_dp_s[tc_dp_q] == qname]
    elif tc_dp_m:
        df_dp_s['_dp_m'] = pd.to_datetime(df_dp_s[tc_dp_m], errors='coerce')
        q_m_dt2 = [pd.to_datetime(m) for m in Q_MONTHS[qname]]
        sub_dp_cur = df_dp_s[df_dp_s['_dp_m'].isin(q_m_dt2)]
    else:
        return 0.0
    
    sq_cur = sub_sq_cur.groupby(id_sq)[col_sq].apply(lambda x: to_num(x).sum())
    dp_cur = sub_dp_cur.groupby(id_dp)[col_dp].apply(lambda x: to_num(x).sum())
    
    # 上季
    if prev_qname:
        if tc_sq_m:
            p_m_dt = [pd.to_datetime(m) for m in Q_MONTHS[prev_qname]]
            sub_sq_prev = df_sq_s[df_sq_s['_sq_m'].isin(p_m_dt)]
        elif tc_sq_q:
            sub_sq_prev = df_sq_s[df_sq_s[tc_sq_q] == prev_qname]
        else:
            sub_sq_prev = pd.DataFrame()
        
        if tc_dp_q:
            sub_dp_prev = df_dp_s[df_dp_s[tc_dp_q] == prev_qname]
        elif tc_dp_m and '_dp_m' in df_dp_s.columns:
            p_m_dt2 = [pd.to_datetime(m) for m in Q_MONTHS[prev_qname]]
            sub_dp_prev = df_dp_s[df_dp_s['_dp_m'].isin(p_m_dt2)]
        else:
            sub_dp_prev = pd.DataFrame()
        
        sq_prev = sub_sq_prev.groupby(id_sq)[col_sq].apply(lambda x: to_num(x).sum()) if len(sub_sq_prev)>0 else pd.Series(dtype=float)
        dp_prev = sub_dp_prev.groupby(id_dp)[col_dp].apply(lambda x: to_num(x).sum()) if len(sub_dp_prev)>0 else pd.Series(dtype=float)
        
        sq_p = pd.DataFrame({'cur': sq_cur, 'prev': sq_prev}).dropna() if len(sq_prev)>0 else pd.DataFrame({'cur': sq_cur, 'prev': 0.0})
        dp_p = pd.DataFrame({'cur': dp_cur, 'prev': dp_prev}).dropna() if len(dp_prev)>0 else pd.DataFrame({'cur': dp_cur, 'prev': 0.0})
    else:
        sq_p = pd.DataFrame({'cur': sq_cur, 'prev': 0.0})
        dp_p = pd.DataFrame({'cur': dp_cur, 'prev': 0.0})
    
    sq_n = len(sq_p)
    dp_n = len(dp_p)
    sq_b2 = ((sq_p['cur'] - sq_p['prev']) > 10000).sum() / sq_n if sq_n > 0 else 0
    dp_b2 = ((dp_p['cur'] - dp_p['prev']) > 10000).sum() / dp_n if dp_n > 0 else 0
    
    return float(sq_b2 - dp_b2)


def calc_project(filepath, project_name, sheet_overrides=None):
    """
    计算项目ROI和LTV
    sheet_overrides: dict，可覆盖默认sheet名查找列表，例如：
        {'sq_roi': ['项目社群整体ROI'], 'sq_n': ['社群分层用户名单']}
    """
    if sheet_overrides is None:
        sheet_overrides = {}
    
    try:
        xl = pd.ExcelFile(filepath)
        
        # 社群名单
        df_n_sq = get_sheet(xl, 
            *sheet_overrides.get('sq_n', ['P列-社群分层', '社群分层名单', '社群分层用户名单']))
        # 大盘名单
        df_n_dp = get_sheet(xl,
            *sheet_overrides.get('dp_n', ['O列-大盘分层', '大盘分层名单', '大盘分层用户名单']))
        
        if df_n_sq is None:
            print(f'  {project_name}: 缺少社群名单sheet (尝试: {sheet_overrides.get("sq_n","默认")})')
            print(f'  可用sheets: {xl.sheet_names}')
            return None
        if df_n_dp is None:
            print(f'  {project_name}: 缺少大盘名单sheet')
            return None
        
        N_sq = len(df_n_sq)
        N_dp = len(df_n_dp)
        
        # 整体ROI sheet
        df_sq_roi = get_sheet(xl,
            *sheet_overrides.get('sq_roi', ['项目社群整体roi ', '项目社群整体roi', '项目社群整体ROI', '项目社群整体经营收益-拉群', '项目社群整体roi-拉群']))
        df_dp_roi = get_sheet(xl,
            *sheet_overrides.get('dp_roi', ['项目大盘整体roi', '项目大盘整体roi ', '项目大盘整体ROI', '项目大盘整体roi-拉群']))
        
        # 单用户ROI sheet
        df_sq_single = get_sheet(xl,
            *sheet_overrides.get('sq_single', ['项目社群单用户roi ', '项目社群单用户roi', '项目社群单用户roi-拉群']))
        df_dp_single = get_sheet(xl,
            *sheet_overrides.get('dp_single', ['项目大盘单用户roi', '项目大盘单用户roi ', '项目大盘单用户roi-拉群 ', '项目大盘单用户roi-拉群']))
        
        if df_sq_roi is None or df_dp_roi is None:
            print(f'  {project_name}: 缺少整体ROI sheet')
            return None
        
        # 判断类型
        is_kaili = any('打开理由' in c for c in df_sq_roi.columns)
        
        # 整体数据时间列
        tc_sq = next((c for c in df_sq_roi.columns if '年月日' in c), None) or \
                next((c for c in df_sq_roi.columns if c.strip() == ''), None) or \
                df_sq_roi.columns[0]
        tc_dp = next((c for c in df_dp_roi.columns if '年月日' in c), None) or \
                df_dp_roi.columns[0]
        
        df_sq_roi['_date'] = pd.to_datetime(df_sq_roi[tc_sq], errors='coerce')
        df_dp_roi['_date'] = pd.to_datetime(df_dp_roi[tc_dp], errors='coerce')
        df_sq_roi = df_sq_roi.dropna(subset=['_date'])
        df_dp_roi = df_dp_roi.dropna(subset=['_date'])
        
        # 主指标列
        if is_kaili:
            main_sq = next((c for c in df_sq_roi.columns if '总打开理由量' in c or '打开理由量' in c), None)
            main_dp = next((c for c in df_dp_roi.columns if '总打开理由量' in c or '打开理由量' in c), None)
            ac_sq = next((c for c in df_sq_roi.columns if '活跃创作者' in c), None)
            ac_dp = next((c for c in df_dp_roi.columns if '活跃创作者' in c), None)
            algo = '打开理由类'
        else:
            main_sq = next((c for c in df_sq_roi.columns if '外部消耗' in c and '元' in c), None) or \
                      next((c for c in df_sq_roi.columns if '外部消耗' in c), None)
            main_dp = next((c for c in df_dp_roi.columns if '外部消耗' in c and '元' in c), None) or \
                      next((c for c in df_dp_roi.columns if '外部消耗' in c), None)
            ac_sq = next((c for c in df_sq_roi.columns if '活跃客户' in c or '活跃创作者' in c), None)
            ac_dp = next((c for c in df_dp_roi.columns if '活跃客户' in c or '活跃创作者' in c), None)
            algo = '消耗类'
        
        if not all([main_sq, main_dp, ac_sq, ac_dp]):
            print(f'  {project_name}: 找不到关键列，is_kaili={is_kaili}')
            print(f'    sq cols: {list(df_sq_roi.columns)}')
            return None
        
        # 单用户ID和主指标列
        id_sq_s = id_dp_s = main_sq_s = main_dp_s = None
        if df_sq_single is not None and df_dp_single is not None:
            id_sq_s = next((c for c in df_sq_single.columns if '作者ID' in c or 
                           ('ID' in c and '快手' in c) or c == '支付者ID'), None)
            id_dp_s = next((c for c in df_dp_single.columns if '作者ID' in c or 
                           ('ID' in c and '快手' in c) or c == '支付者ID'), None)
            if is_kaili:
                # 精确匹配"总打开理由量"，避免匹配到"session打开理由作者分层"
                main_sq_s = next((c for c in df_sq_single.columns if '总打开理由量' in c or '打开理由量' in c), None)
                main_dp_s = next((c for c in df_dp_single.columns if '总打开理由量' in c or '打开理由量' in c), None)
            else:
                main_sq_s = next((c for c in df_sq_single.columns if '外部消耗' in c), None)
                main_dp_s = next((c for c in df_dp_single.columns if '外部消耗' in c), None)
        
        results = []
        
        for qname, (qs, qe) in QUARTERS.items():
            mask_sq = (df_sq_roi['_date'] >= qs) & (df_sq_roi['_date'] <= qe)
            mask_dp = (df_dp_roi['_date'] >= qs) & (df_dp_roi['_date'] <= qe)
            
            sub_sq = df_sq_roi[mask_sq]
            sub_dp = df_dp_roi[mask_dp]
            days_sq = sub_sq['_date'].nunique()
            days_dp = sub_dp['_date'].nunique()
            if days_sq == 0: continue
            
            # B1-A1
            total_ac_sq = to_num(sub_sq[ac_sq]).sum()
            total_ac_dp = to_num(sub_dp[ac_dp]).sum()
            ac_rate_sq = total_ac_sq / N_sq / days_sq
            ac_rate_dp = total_ac_dp / N_dp / days_dp if days_dp > 0 else 0
            B1A1 = float(ac_rate_sq - ac_rate_dp)
            
            # P
            total_main_sq = to_num(sub_sq[main_sq]).sum()
            total_main_dp = to_num(sub_dp[main_dp]).sum()
            per_cap_sq = total_main_sq / N_sq
            per_cap_dp = total_main_dp / N_dp
            P = float((per_cap_sq - per_cap_dp) * UNIT_PRICE)
            
            # B2-A2
            if (df_sq_single is not None and df_dp_single is not None and
                    id_sq_s and id_dp_s and main_sq_s and main_dp_s):
                B2A2 = calc_b2a2(
                    df_sq_single.copy(), df_dp_single.copy(),
                    qname, id_sq_s, id_dp_s, main_sq_s, main_dp_s
                )
            else:
                B2A2 = 0.0
            
            # 有负→负规则
            factors = [B1A1, B2A2, P]
            is_neg = any(f < 0 for f in factors)
            raw = N_sq * abs(B1A1) * abs(B2A2) * abs(P) / 10000
            output = -raw if is_neg else raw
            
            # LTV = 产出(元) / 日均活跃人数
            ac_freq_daily = total_ac_sq / days_sq
            ltv_yuan = output * 10000 / ac_freq_daily if ac_freq_daily > 0 else 0
            
            results.append({
                '项目': project_name,
                '算法类型': algo,
                '季度': qname,
                'N(社群)': N_sq,
                'N(大盘)': N_dp,
                'B1-A1(活跃频次/率差%)': round(B1A1 * 100, 4),
                'B2-A2(绝增占比差%)': round(B2A2 * 100, 4),
                'P(人均差×0.11)': round(P, 4),
                '产出(万元)': round(output, 4),
                '是否负产出': is_neg,
                '季度总ac': round(total_ac_sq, 0),
                '天数': days_sq,
                '日均活跃人数': round(ac_freq_daily, 2),
                'LTV(元/日均活跃人次)': round(ltv_yuan, 2),
                '社群人均主指标': round(per_cap_sq, 2),
                '大盘人均主指标': round(per_cap_dp, 2),
            })
        
        return results
    
    except Exception as e:
        import traceback
        print(f'{project_name} 错误: {e}')
        traceback.print_exc()
        return None


# =============================================
# 所有项目配置
# =============================================
ALL_PROJECTS = [
    ('roi计算数据/磁力金牛美妆业务合作运营项目.xlsx', '磁力金牛美妆', {}),
    ('roi计算数据/磁力金牛中小业务合作运营项目.xlsx', '磁力金牛中小', {}),
    ('roi计算数据/磁力金牛大服饰业务合作运营项目.xlsx', '磁力金牛大服饰', {}),
    ('roi计算数据/美妆电商中小商家业务合作运营项目.xlsx', '美妆电商中小', {}),
    ('roi计算数据/金条-头客业务合作运营项目.xlsx', '金条头客', {}),
    ('roi计算数据/AI创想家业务合作运营项目.xlsx', 'AI创想家', {}),
    ('roi计算数据/健康.xlsx', '健康', {}),
    ('roi计算数据/影视综业务合作运营项目.xlsx', '影视综', {}),
    ('roi计算数据/影视-版权业务合作运营项目.xlsx', '影视版权', {}),
    # 村医：sheet名特殊
    ('roi计算数据/村医ROI数据.xlsx', '村医', {
        'sq_n': ['社群分层用户名单'],
        'dp_n': ['大盘分层用户名单'],
        'sq_roi': ['项目社群整体ROI'],
        'dp_roi': ['项目大盘整体roi'],
        'sq_single': ['项目社群单用户roi'],
        'dp_single': ['项目大盘单用户roi'],
    }),
    # 泛知识：sheet名带-拉群
    ('roi计算数据/泛知识产出计算ROI-拉群维度.xlsx', '泛知识', {
        'sq_n': ['社群分层名单'],
        'dp_n': ['大盘分层名单'],
        'sq_roi': ['项目社群整体roi-拉群'],
        'dp_roi': ['项目大盘整体roi-拉群'],
        'sq_single': ['项目社群单用户roi-拉群'],
        'dp_single': ['项目大盘单用户roi-拉群 ', '项目大盘单用户roi-拉群'],
    }),
]


if __name__ == '__main__':
    base_dir = '/Users/jiangjincai/Desktop'
    os.chdir(base_dir)
    
    all_results = []
    for fp, pname, overrides in ALL_PROJECTS:
        print(f'处理: {pname}...')
        r = calc_project(fp, pname, overrides)
        if r:
            all_results.extend(r)
            df_r = pd.DataFrame(r)
            print(df_r[['季度','B1-A1(活跃频次/率差%)','B2-A2(绝增占比差%)','P(人均差×0.11)','产出(万元)','LTV(元/日均活跃人次)']].to_string(index=False))
        else:
            print(f'  ❌ 计算失败')
        print()
    
    df_all = pd.DataFrame(all_results)
    out_csv = f'{base_dir}/roi_ltv_results.csv'
    out_json = f'{base_dir}/roi_ltv_results.json'
    
    df_all.to_csv(out_csv, index=False, encoding='utf-8-sig')
    
    with open(out_json, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2, default=str)
    
    print(f'✅ 共{len(all_results)}条记录')
    print(f'   CSV: {out_csv}')
    print(f'   JSON: {out_json}')
