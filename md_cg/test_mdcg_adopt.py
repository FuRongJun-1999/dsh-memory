# -*- coding: utf-8 -*-
import os,sys,tempfile
from concurrent.futures import ProcessPoolExecutor
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path.insert(0,ROOT)
from md_cg import mcp_server
from md_cg.knowledge_usage import record_adoption, _read_events, usage_log_path
from md_cg.mdcos import MdCGOS, MdCGSecure
from md_cg.security import Principal

def _record_worker(args):
 root, operation_id = args
 return record_adoption(root, operation_id=operation_id, node_id='parallel',
                        usage_type='reference', actor='worker', session='parallel-session',
                        source='completed-use')

def main():
 root=tempfile.mkdtemp(prefix='adopt_api_')
 seed=MdCGOS(root,actor='seed')
 seed.add('n','adoptable',layer='knowledge',importance=.8,tags=['usage_type:reference'])
 seed.add('plain','plain',layer='knowledge',importance=.8)
 seed.flush()
 p=Principal(actor='real-actor',session='dsh-session',role='designer',clearance='secret',auth_mode='direct')
 cg=MdCGSecure(root,principal=p)
 r=mcp_server._dispatch(cg,'mdcg_adopt',{'operation_id':'op-1','node_id':'n','usage_type':'reference','source':'completed-reference','actor':'forged','session':'forged'})
 assert r['ok'] and not r['deduped']; ev=r['event']; assert ev['actor']=='real-actor' and ev['session']=='dsh-session'
 assert mcp_server._dispatch(cg,'mdcg_adopt',{'operation_id':'op-1','node_id':'n','usage_type':'reference','source':'completed-reference'})['deduped']
 failed=False
 try:mcp_server._dispatch(cg,'mdcg_adopt',{'operation_id':'op-2','node_id':'n','usage_type':'wrong','source':'x'})
 except ValueError:failed=True
 assert failed
 failed=False
 try:mcp_server._dispatch(cg,'mdcg_adopt',{'operation_id':'op-3','node_id':'plain','usage_type':'reference','source':'x'})
 except ValueError:failed=True
 assert failed
 calls=[(root,'same-op') for _ in range(12)]+[(root,f'parallel-{i}') for i in range(24)]
 with ProcessPoolExecutor(max_workers=8) as pool:
  results=list(pool.map(_record_worker,calls))
 events=_read_events(usage_log_path(root))
 assert len([e for e in events if e['node_id']=='parallel'])==25
 assert sum(1 for r in results[:12] if r['deduped'])==11
 print('mdcg_adopt: 8 checks passed / 0 failed (36 concurrent operations)')
if __name__=='__main__':main()
