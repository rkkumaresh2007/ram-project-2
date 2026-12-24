"""Explainable heuristic prioritization; score is not a probability or guilt finding."""
from app.database import get_connection
import json

def assess_all():
    results=[]
    with get_connection() as conn:
        complaints=conn.execute('SELECT id,complaint_id FROM complaints').fetchall()
        for c in complaints:
            rows=conn.execute('''SELECT i.indicator_type,i.normalized_value,COUNT(DISTINCT ci2.complaint_id) n
              FROM complaint_indicators ci JOIN indicators i ON i.id=ci.indicator_id
              LEFT JOIN complaint_indicators ci2 ON ci2.indicator_id=i.id
              WHERE ci.complaint_id=? GROUP BY i.id''',(c['id'],)).fetchall()
            factors=[]; score=0
            payment={'upi_id','payment_link','bank_account','ifsc','transaction_reference'}
            for r in rows:
                if r['indicator_type'] in payment:
                    score+=15; factors.append({'factor':'payment_indicator_present','indicator_type':r['indicator_type'],'weight':15})
                if r['n']>1:
                    score+=20; factors.append({'factor':'indicator_repeated_across_complaints','indicator_type':r['indicator_type'],'weight':20,'count':r['n']})
            score=min(score,100); band='HIGH' if score>=60 else 'MEDIUM' if score>=30 else 'LOW'
            conn.execute('INSERT INTO risk_assessments(subject_type,subject_id,score,band,factors_json,methodology) VALUES(?,?,?,?,?,?)',
                         ('complaint',c['complaint_id'],score,band,json.dumps(factors),'Deterministic additive heuristic v1; not calibrated; not a probability.'))
            results.append({'complaint_id':c['complaint_id'],'score':score,'band':band,'factors':factors})
    return {'assessments_created':len(results),'assessments':results,'warning':'Prioritization leads only; not proof, attribution, or an enforcement decision.'}
