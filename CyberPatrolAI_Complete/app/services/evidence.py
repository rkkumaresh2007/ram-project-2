import hashlib,json
from app.database import get_connection

def add_evidence(evidence_type,subject_ref,description,content,metadata,collector):
    raw=content.encode('utf-8') if isinstance(content,str) else content
    digest=hashlib.sha256(raw).hexdigest()
    with get_connection() as conn:
        cur=conn.execute('INSERT INTO evidence_records(evidence_type,subject_ref,description,content_sha256,metadata_json,collected_by) VALUES(?,?,?,?,?,?)',
          (evidence_type,subject_ref,description,digest,json.dumps(metadata,sort_keys=True),collector))
        eid=cur.lastrowid
        conn.execute('INSERT INTO audit_events(actor,action,subject_ref,details_json) VALUES(?,?,?,?)',
          (collector,'EVIDENCE_REGISTERED',subject_ref,json.dumps({'evidence_id':eid,'sha256':digest})))
    return {'evidence_id':eid,'sha256':digest,'integrity_note':'Hash supports integrity checking; it does not establish authenticity or chain of custody by itself.'}
