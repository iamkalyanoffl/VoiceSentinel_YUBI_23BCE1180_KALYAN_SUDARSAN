import httpx
BASE="http://127.0.0.1:8000"
data={
"demo-consent":[("user_message","user","Transfer funds",{}),("tool_call","agent","",{"action_id":"t1","sensitive":True,"authorized":False})],
"demo-failure":[("tool_call","agent","",{"action_id":"p1","authorized":True}),("tool_result","tool","",{"action_id":"p1","status":"failed"}),("agent_message","agent","Your transaction completed successfully.",{})],
"demo-pii":[("agent_message","agent","Contact test@example.com",{})]}
with httpx.Client(timeout=10) as c:
    for cid,items in data.items():
        for i,(typ,actor,text,meta) in enumerate(items,1):
            r=c.post(BASE+"/api/events",json={"event_id":f"{cid}-{i}","conversation_id":cid,"sequence":i,"event_type":typ,"actor":actor,"text":text,"metadata":meta}); r.raise_for_status()
        print(c.post(BASE+f"/api/conversations/{cid}/audit").json())
