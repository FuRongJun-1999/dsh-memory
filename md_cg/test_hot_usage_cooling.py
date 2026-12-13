# -*- coding: utf-8 -*-
import os,sys,tempfile,time
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));sys.path.insert(0,ROOT)
from md_cg import hottier
from md_cg.knowledge_usage import record_adoption
from md_cg.mdcos import MdCGOS

def main():
    now=time.time(); cg=MdCGOS(tempfile.mkdtemp(prefix='hot_usage_'),actor='test')
    cg.add('old_opt','opt-in cold knowledge',layer='knowledge',importance=0.95,tags=['usage_type:reference'],created_at=now-9*86400)
    cg.add('recent_opt','opt-in recent knowledge',layer='knowledge',importance=0.95,tags=['usage_type:reference'],created_at=now-30*86400)
    cg.add('untagged','untagged knowledge remains hot',layer='knowledge',importance=0.95,created_at=now-30*86400)
    cg.add('anchor','anchor never cooled',layer='anchor',importance=0.1,created_at=now-30*86400); cg.flush()
    record_adoption(cg.root,operation_id='use-1',node_id='recent_opt',usage_type='reference',actor='tester',session='s1',source='explicit-completed-reference',timestamp=now-3600)
    meta=hottier.build(cg); ids=set(hottier.load(cg.root)['nodes'])
    assert 'old_opt' not in ids,ids; assert 'recent_opt' in ids,ids; assert 'untagged' in ids,ids; assert 'anchor' in ids,ids; assert meta.get('cooled')==1,meta
    assert cg.get('old_opt')['frontmatter']['layer']=='knowledge'
    print('hot usage cooling: 6 checks passed / 0 failed')
if __name__=='__main__':main()
