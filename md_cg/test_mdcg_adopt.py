# -*- coding: utf-8 -*-
import os,sys,tempfile
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path.insert(0,ROOT)
from md_cg import mcp_server
from md_cg.mdcos import MdCGOS, MdCGSecure
from md_cg.security import Principal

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
 print('mdcg_adopt: 5 checks passed / 0 failed')
if __name__=='__main__':main()
