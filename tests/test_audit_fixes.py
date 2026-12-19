"""Regression tests for the analytical-correctness audit (salary units, medians, NLP rules)."""
import json
import sqlite3
import numpy as np
import pandas as pd
import pytest
from jobmarket.analytics import forecast_backtest, generate_analysis, run_queries
from jobmarket.ingest import SALARY_BOUNDS, annual_salary, build_database, salary_flag
from jobmarket.skills import classify_role, extract_skills

@pytest.mark.parametrize('row,flag', [
    # Real source pattern: an annual range labelled HOURLY -> $535.6M/yr.
    ({'min_salary':240000,'max_salary':275000,'pay_period':'HOURLY','currency':'USD'},'implausible_high'),
    # Real source pattern: an hourly rate labelled YEARLY -> $22/yr.
    ({'min_salary':20,'max_salary':24,'pay_period':'YEARLY','currency':'USD'},'implausible_low'),
    ({'med_salary':7.25,'pay_period':'HOURLY','currency':'USD'},'ok'),        # exactly the lower bound
    ({'med_salary':750000,'pay_period':'YEARLY','currency':'USD'},'ok'),
    ({'med_salary':80000,'pay_period':'YEARLY','currency':'EUR'},None),
])
def test_salary_plausibility_flags(row,flag):
    assert salary_flag(annual_salary(row))==flag

def test_implausible_salary_kept_raw_but_excluded(tmp_path):
    p=tmp_path/'s.csv'
    pd.DataFrame([
        dict(job_id=1,title='A',location='X',description='',min_salary=240000,max_salary=275000,pay_period='HOURLY',currency='USD'),
        dict(job_id=2,title='B',location='X',description='',med_salary=90000,pay_period='YEARLY',currency='USD'),
    ]).to_csv(p,index=False)
    audit=build_database(p,tmp_path/'d')
    assert audit['salary_annualized']==2 and audit['salary_implausible_high']==1
    with sqlite3.connect(tmp_path/'d/jobs.db') as conn:
        rows=dict(conn.execute('SELECT job_id,salary_usd FROM jobs').fetchall())
        raw=conn.execute('SELECT salary_annualized,salary_flag FROM jobs WHERE job_id=1').fetchone()
    assert rows=={1:None,2:90000.0}
    assert raw==(pytest.approx(535.6e6),'implausible_high')
    pq=pd.read_parquet(tmp_path/'d/jobs.parquet').set_index('job_id')
    assert pd.isna(pq.loc[1,'salary_usd']) and pq.loc[1,'salary_flag']=='implausible_high'

def test_sql_medians_match_pandas(tmp_path):
    rng=np.random.default_rng(0)
    titles=['Data Analyst','Nurse','Software Developer','Sales Manager']
    rows=[dict(job_id=i+1,title=titles[i%4],location='X',
               description=['Python SQL','Excel','Python','Sales'][i%4],
               med_salary=float(rng.integers(20000,300000)),pay_period='YEARLY',currency='USD')
          for i in range(203)]                      # uneven group sizes: odd and even n
    p=tmp_path/'m.csv'; pd.DataFrame(rows).to_csv(p,index=False)
    build_database(p,tmp_path/'d')
    tables=run_queries(tmp_path/'d/jobs.db',tmp_path/'r')
    df=pd.read_parquet(tmp_path/'d/jobs.parquet')
    expected=df.groupby('role').salary_usd.median()
    got=tables['02_salary_by_role'].set_index('role').median_salary_usd
    pd.testing.assert_series_equal(got.sort_index(),expected.sort_index(),check_names=False)
    s=df.assign(skill=df.skills.str.split('|')).explode('skill')
    exp_skill=s.groupby('skill').salary_usd.median()
    got_skill=tables['06_skill_salary'].set_index('skill').median_salary_usd
    pd.testing.assert_series_equal(got_skill.sort_index(),exp_skill.loc[got_skill.index].sort_index(),check_names=False)
    above=tables['10_above_role_average'].set_index('role')
    for role,g in df.groupby('role'):
        pct=100*(g.salary_usd>g.salary_usd.mean()).sum()/g.salary_usd.notna().sum()
        assert above.loc[role,'above_average_pct']==pytest.approx(pct)

def test_skill_verbs_are_not_tools():
    assert extract_skills('Ability to excel in a fast-paced environment') == []
    assert extract_skills('You will excel at sales') == ['Sales']
    assert extract_skills('Microsoft Excel in daily reporting; Excel, Word') == ['Excel']
    assert extract_skills('Able to react quickly and react to change') == []
    assert extract_skills('Front end: React, ReactJS and react.js') == ['React']

@pytest.mark.parametrize('title,role', [
    ('Financial Analyst','Finance'), ('Senior Credit Analyst','Finance'),
    ('Data Center Technician','Software & IT'), ('Data Entry Clerk','Other'),
    ('Data Analyst','Data & analytics'), ('Business Analyst','Data & analytics'),
    ('Data Engineer','Data & analytics'), ('Registered Nurse','Healthcare'),
])
def test_role_rules(title,role):
    assert classify_role(title)==role

def test_log_iqr_and_spearman_in_summary(tmp_path):
    p=tmp_path/'s.csv'
    sal=[30000,40000,50000,60000,70000,80000,90000,100000,500_000]
    pd.DataFrame([dict(job_id=i+1,title='Analyst',location='X',description='SQL',views=v,applies=v,
                       med_salary=s,pay_period='YEARLY',currency='USD')
                  for i,(s,v) in enumerate(zip(sal,[1,2,3,4,5,6,7,8,1000]))]).to_csv(p,index=False)
    build_database(p,tmp_path/'d'); generate_analysis(tmp_path/'d',tmp_path/'r')
    summary=json.loads((tmp_path/'r/summary.json').read_text())
    assert summary['iqr_scale']=='log10' and summary['iqr_low']>0
    corr=pd.read_csv(tmp_path/'r/correlations.csv',index_col=0)
    assert corr.loc['views','applies']==pytest.approx(1.0)   # monotone relation -> rho = 1

def test_forecast_reports_relative_mae():
    series=pd.Series(np.full(30,10.0),index=pd.date_range('2024-01-01',periods=30))
    _,metrics=forecast_backtest(series,7)
    assert np.allclose(metrics.relative_mae,0,atol=1e-12)
