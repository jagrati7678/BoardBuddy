import os
os.environ.update(DATABASE_URL="sqlite:///test.db",STUDENT_PASSWORD="s-pass",GUARDIAN_PASSWORD="g-pass",TELEGRAM_BOT_TOKEN="x")
if os.path.exists("test.db"): os.remove("test.db")
from fastapi.testclient import TestClient
import main
c=TestClient(main.app); assert c.get("/api/state").status_code==401
assert c.post("/api/login",json={"role":"student","password":"s-pass"}).status_code==200
assert c.put("/api/settings",json={"goal":1,"notify":[]}).status_code==403
k="Mathematics — Quadratic Equations"
r=c.post("/api/event",json={"kind":"chapter","key":k}).json()
assert k in r["done"] and len(r["activity"])==1
assert c.post("/api/event",json={"kind":"paper","key":"SQP","score":90}).status_code==422
for _ in range(2): r=c.post("/api/event",json={"kind":"session","minutes":30}).json()
assert r["todayCount"]==3 and sum(a["kind"]=="goal" for a in r["activity"])==1
sent=[]; main.send=lambda m:sent.append(m.text); main.deliver(); assert len(sent)==4
c.post("/api/login",json={"role":"guardian","password":"g-pass"})
assert c.post("/api/event",json={"kind":"session","minutes":5}).status_code==403
print("ALL TESTS PASSED"); os.remove("test.db")
