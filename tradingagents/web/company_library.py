"""Company navigation over immutable research versions; no records are deleted."""
from tradingagents.dataflows.symbols import normalize_symbol


def company_key(ticker):
    return normalize_symbol(ticker)


def research_order(job):
    return (job.get('date', ''), job.get('completed_at') or job.get('created_at', ''), job['id'])


def summarize(job):
    profile = ((job.get('research_snapshot') or {}).get('company') or job.get('data') or {}).get('profile', {})
    return {**{k: job.get(k) for k in ('id', 'ticker', 'date', 'status', 'created_at', 'completed_at', 'library_state', 'record_type')},
            'company_name': profile.get('longName') or job.get('company_name') or job['ticker']}


def history(jobs, ticker, *, include_valuations=False):
    key = company_key(ticker)
    return [summarize(j) for j in sorted(jobs, key=research_order, reverse=True)
            if company_key(j['ticker']) == key and j.get('library_state', 'active') != 'trash'
            and (include_valuations or j.get('record_type') != 'valuation_only')]


def companies(jobs):
    groups = {}
    for job in jobs:
        if job.get('library_state', 'active') != 'trash' and job.get('record_type') != 'valuation_only':
            groups.setdefault(company_key(job['ticker']), []).append(job)
    result = []
    for key, versions in groups.items():
        completed = [j for j in versions if j.get('status') == 'completed']
        latest = max(completed or versions, key=research_order)
        pending = sorted((j for j in versions if j.get('status') != 'completed'), key=research_order, reverse=True)
        result.append({**summarize(latest), 'company_key': key, 'research_count': len(versions),
                       'tasks': [summarize(j) for j in pending]})
    return sorted(result, key=research_order, reverse=True)
