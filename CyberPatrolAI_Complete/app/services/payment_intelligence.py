"""Local-only payment indicator correlation. No banking/payment network calls."""
from app.database import get_connection

PAYMENT_TYPES = {'upi_id','payment_link','bank_account','ifsc','transaction_reference','phone'}

def analyze_payments():
    findings=[]
    with get_connection() as conn:
        rows=conn.execute('''SELECT i.id,i.indicator_type,i.normalized_value,COUNT(DISTINCT ci.complaint_id) n,
          GROUP_CONCAT(DISTINCT c.complaint_id) complaint_ids FROM indicators i
          LEFT JOIN complaint_indicators ci ON ci.indicator_id=i.id LEFT JOIN complaints c ON c.id=ci.complaint_id
          WHERE i.indicator_type IN ('upi_id','payment_link','bank_account','ifsc','transaction_reference','phone')
          GROUP BY i.id''').fetchall()
        conn.execute('DELETE FROM payment_correlations')
        for r in rows:
            if r['n']>1:
                explanation=f"Exact normalized payment-related identifier appears in {r['n']} complaints: {r['complaint_ids']}"
                conn.execute('INSERT INTO payment_correlations(indicator_id,relation_type,complaint_count,explanation) VALUES(?,?,?,?)',
                             (r['id'],'REUSED_PAYMENT_IDENTIFIER',r['n'],explanation))
                findings.append({'indicator_id':r['id'],'type':r['indicator_type'],'value':r['normalized_value'],
                                 'complaint_count':r['n'],'complaints':r['complaint_ids'].split(','),'explanation':explanation,
                                 'assessment':'REVIEW_REQUIRED'})
        return {'payment_indicators_analyzed':len(rows),'correlations_found':len(findings),'findings':findings,
                'scope':'LOCAL_SYNTHETIC_OR_AUTHORIZED_RECORDS_ONLY'}

def list_payment_indicators():
    with get_connection() as conn:
        rows=conn.execute('''SELECT i.id,i.indicator_type,i.normalized_value,COUNT(DISTINCT ci.complaint_id) complaint_count
          FROM indicators i LEFT JOIN complaint_indicators ci ON ci.indicator_id=i.id
          WHERE i.indicator_type IN ('upi_id','payment_link','bank_account','ifsc','transaction_reference','phone')
          GROUP BY i.id ORDER BY i.id''').fetchall()
        return [dict(r) for r in rows]
