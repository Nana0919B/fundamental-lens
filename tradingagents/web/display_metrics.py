"""Presentation-only fallbacks; never mutate the archived vendor snapshot."""
from tradingagents.dataflows.research_analytics import finite, metric_history, series


def financial_display(company):
    profile = company.get('profile', {})
    analytics = metric_history(company)
    annual = series(company, 'annual')
    pe = profile.get('trailingPE')
    pe_note = '供应商披露口径'
    if not finite(pe):
        price, eps = profile.get('currentPrice'), profile.get('trailingEps')
        same_currency = bool(profile.get('currency')) and profile.get('currency') == profile.get('financialCurrency')
        pe = price / eps if finite(price) and finite(eps) and eps != 0 and same_currency else None
        pe_note = ('归档股价 ÷ EPS · TTM；保留亏损负值' if pe is not None else
                   '缺少有效股价/EPS、EPS为零或币种不一致，无法计算')
    roe = profile.get('returnOnEquity')
    roe_note = 'ROE · 供应商当前归档口径'
    if not finite(roe):
        latest = next((h for h in analytics['history'] if 'net_income' in annual.get(h['period'], {})), None)
        roe = latest['values']['roe'] if latest else None
        roe_note = (f"{latest['period']} 年度净利润 ÷ 期初期末平均净资产" if roe is not None else
                    '缺少同年度净利润或相邻年度净资产，或平均净资产为零，无法计算')
    if any(v.get('equity', (0,))[0] < 0 for v in annual.values()):
        roe_note += '；存在负净资产，正ROE也不代表盈利'
    return {'pe': {'value': pe, 'note': pe_note}, 'roe': {'value': roe, 'note': roe_note},
            'analytics': analytics}
