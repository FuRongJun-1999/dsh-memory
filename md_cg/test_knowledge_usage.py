# -*- coding: utf-8 -*-
import os, tempfile
from .knowledge_usage import opt_in_usage_types, record_adoption, latest_adoption, cooling_candidates

def main():
    checks=0
    def ck(value):
        nonlocal checks
        checks += 1
        assert value
    ck(opt_in_usage_types(["公开", "usage_type:引用", "usage_type:引用", "usage_type:"]) == ("引用",))
    with tempfile.TemporaryDirectory() as root:
        now=2_000_000_000.0
        args=dict(operation_id="op1", node_id="adopted", usage_type="引用", actor="a", session="s", source="completed-use", timestamp=now)
        ck(not record_adoption(root,**args)["deduped"])
        replay=record_adoption(root,**args)
        ck(replay["deduped"] and replay["event"]["timestamp"] == now)
        for changed in ({**args,"node_id":"n2"},{**args,"timestamp":now+20}):
            bad=False
            try: record_adoption(root,**changed)
            except ValueError: bad=True
            ck(bad)
        ck(latest_adoption(root,"adopted",["引用"],now=now+6*86400)["hot"])
        ck(not latest_adoption(root,"adopted",["引用"],now=now+7*86400)["hot"])
        nodes={"adopted":{"layer":"knowledge","tags":["usage_type:引用"],"created_at":now-30*86400},
               "never-old":{"layer":"knowledge","tags":["usage_type:决策"],"created_at":now-8*86400},
               "never-new":{"layer":"knowledge","tags":["usage_type:决策"],"created_at":now+5*86400},
               "missing-birth":{"layer":"knowledge","tags":["usage_type:决策"]},
               "not-opted":{"layer":"knowledge","tags":["公开"],"created_at":now-99*86400}}
        cooling=cooling_candidates(root,nodes,now=now+7*86400)
        ck({x["node_id"] for x in cooling} == {"adopted","never-old"})
        ck(next(x for x in cooling if x["node_id"] == "adopted")["baseline"] == "adoption")
        ck(next(x for x in cooling if x["node_id"] == "never-old")["baseline"] == "created_at")
        ck(cooling_candidates(root,{"wrong-layer":{"layer":"contextual","tags":["usage_type:x"],"created_at":now-30*86400}},now=now+40*86400)==[])
        ck(os.path.isfile(os.path.join(root,"knowledge_usage.jsonl")))
        for i,invalid in enumerate((float("nan"),float("inf"),-1,True)):
            bad=False
            try: record_adoption(root,**{**args,"operation_id":f"bad-{i}","timestamp":invalid})
            except ValueError: bad=True
            ck(bad)
        bad=False
        try: latest_adoption(root,"adopted",["引用"],now=float("nan"))
        except ValueError: bad=True
        ck(bad)
        with open(os.path.join(root,"knowledge_usage.jsonl"),"a",encoding="utf8") as f: f.write("{broken}\n")
        bad=False
        try: latest_adoption(root,"adopted",["引用"],now=now+8*86400)
        except ValueError: bad=True
        ck(bad)
    print(f"knowledge_usage: {checks} checks passed / 0 failed")
if __name__ == "__main__": main()
