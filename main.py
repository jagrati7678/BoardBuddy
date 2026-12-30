import os,json,hashlib,secrets,threading,time,smtplib
from datetime import datetime,timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo
import httpx
from fastapi import FastAPI,HTTPException,Request,Response,Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field
from sqlalchemy import create_engine,String,Integer,JSON,select
from sqlalchemy.orm import DeclarativeBase,Mapped,mapped_column as col,Session

E=os.getenv
engine=create_engine(E("DATABASE_URL","sqlite:///boardbuddy.db"))
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__="users"; id:Mapped[int]=col(primary_key=True)
    role:Mapped[str]=col(String(10),unique=True); pw:Mapped[str]=col(String(200))
class Login(Base):
    __tablename__="logins"; token:Mapped[str]=col(String(64),primary_key=True)
    role:Mapped[str]=col(String(10)); expires:Mapped[int]=col(Integer)
class Activity(Base):
    __tablename__="activities"; id:Mapped[int]=col(primary_key=True)
    at:Mapped[str]=col(String(30)); kind:Mapped[str]=col(String(20)); data:Mapped[dict]=col(JSON)
class Outbox(Base):
    __tablename__="outbox"; id:Mapped[int]=col(primary_key=True)
    text:Mapped[str]=col(String(600)); channel:Mapped[str]=col(String(10))
    status:Mapped[str]=col(String(10),default="pending"); tries:Mapped[int]=col(default=0)
class Setting(Base):
    __tablename__="settings"; key:Mapped[str]=col(String(20),primary_key=True); value:Mapped[dict]=col(JSON)
Base.metadata.create_all(engine)

CONTENT=json.load(open(os.path.join(os.path.dirname(__file__),"content.json")))
KINDS=["chapter","session","revision","paper","goal"]
now=lambda:datetime.now(ZoneInfo("Asia/Kolkata"))
def hashpw(p,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+"$"+hashlib.pbkdf2_hmac("sha256",p.encode(),salt.encode(),600_000).hex()
with Session(engine) as s:
    for role in ("student","guardian"):
        p=E(role.upper()+"_PASSWORD")
        if p and not s.scalar(select(User).where(User.role==role)): s.add(User(role=role,pw=hashpw(p)))
    s.commit()

def db():
    with Session(engine) as s: yield s
def auth(req:Request,s:Session=Depends(db)):
    l=s.get(Login,req.cookies.get("bb",""))
    if not l or l.expires<time.time(): raise HTTPException(401)
    return l.role
def only(want):
    def check(role=Depends(auth)):
        if role!=want: raise HTTPException(403)
    return Depends(check)

def settings(s):
    row=s.get(Setting,"main")
    return row.value if row else {"goal":3,"notify":KINDS}
def channels():
    return [c for c,k in (("telegram","TELEGRAM_BOT_TOKEN"),("email","SMTP_HOST")) if E(k)]
def emit(s,kind,data,text):
    s.add(Activity(at=now().isoformat(timespec="seconds"),kind=kind,data={**data,"text":text}))
    if kind in settings(s)["notify"]:
        for c in channels(): s.add(Outbox(text="BoardBuddy update\n"+text,channel=c))

def send(m):
    if m.channel=="telegram":
        r=httpx.post(f"https://api.telegram.org/bot{E('TELEGRAM_BOT_TOKEN')}/sendMessage",json={"chat_id":E("TELEGRAM_CHAT_ID"),"text":m.text},timeout=10)
        r.raise_for_status()
    else:
        e=EmailMessage(); e["Subject"]="BoardBuddy update"; e["From"]=E("SMTP_USER"); e["To"]=E("GUARDIAN_EMAIL"); e.set_content(m.text)
        with smtplib.SMTP(E("SMTP_HOST"),int(E("SMTP_PORT","587")),timeout=10) as x:
            x.starttls(); x.login(E("SMTP_USER"),E("SMTP_PASSWORD")); x.send_message(e)
def deliver():
    with Session(engine) as s:
        for m in s.scalars(select(Outbox).where(Outbox.status=="pending")).all():
            try: send(m); m.status="sent"
            except Exception:
                m.tries+=1
                if m.tries>=5: m.status="failed"
            s.commit()
def worker():
    while True: deliver(); time.sleep(30)

app=FastAPI()
@app.on_event("startup")
def start(): threading.Thread(target=worker,daemon=True).start()
@app.get("/")
def home(): return FileResponse(os.path.join(os.path.dirname(__file__),"static/index.html"))

class Creds(BaseModel): role:str; password:str=Field(max_length=200)
fails={}
@app.post("/api/login")
def login(c:Creds,res:Response,s:Session=Depends(db)):
    recent=[t for t in fails.get(c.role,[]) if t>time.time()-300]
    if len(recent)>=5: raise HTTPException(429,"Wait 5 minutes")
    u=s.scalar(select(User).where(User.role==c.role))
    if not u or not secrets.compare_digest(u.pw,hashpw(c.password,u.pw.split("$")[0])):
        fails[c.role]=recent+[time.time()]; raise HTTPException(401,"Wrong password")
    t=secrets.token_hex(32); s.add(Login(token=t,role=c.role,expires=int(time.time())+604800)); s.commit()
    res.set_cookie("bb",t,httponly=True,samesite="strict",secure=bool(E("SECURE_COOKIE")),max_age=604800)
    return {"role":c.role}
@app.post("/api/logout")
def logout(req:Request,res:Response,s:Session=Depends(db)):
    l=s.get(Login,req.cookies.get("bb",""))
    if l: s.delete(l); s.commit()
    res.delete_cookie("bb"); return {}

def state(s):
    acts=s.scalars(select(Activity).order_by(Activity.id)).all()
    done={a.data["key"]:a.at[:10] for a in acts if a.kind=="chapter"}
    revised={a.data["id"] for a in acts if a.kind=="revision"}
    today=now().date()
    due=[]
    for k,d in done.items():
        for n in (1,3,7,14):
            when=datetime.fromisoformat(d).date()+timedelta(n); rid=f"{k}@{n}"
            if rid not in revised:
                if when<=today: due.append({"id":rid,"key":k,"due":str(when)})
                break   # one step at a time per chapter
    tasks=[a for a in acts if a.at[:10]==str(today) and a.kind!="goal"]
    return {**CONTENT,"today":str(today),"done":done,"due":due,"todayCount":len(tasks),"settings":settings(s),
      "activity":[{"at":a.at,"kind":a.kind,**a.data} for a in acts][::-1]}
@app.get("/api/state")
def get_state(role=Depends(auth),s:Session=Depends(db)): return {"role":role,**state(s)}

class Event(BaseModel):
    kind:str; key:str=Field("",max_length=120); minutes:int=Field(0,ge=0,le=240)
    score:float=Field(0,ge=0); max:float=Field(80,gt=0,le=100)
@app.post("/api/event",dependencies=[only("student")])
def event(e:Event,s:Session=Depends(db)):
    st=state(s); names={f"{sub} — {c}" for sub,cs in CONTENT["chapters"].items() for c in cs}
    if e.kind=="chapter" and e.key in names:
        if e.key in st["done"]: return st
        emit(s,"chapter",{"key":e.key},"Chapter marked complete: "+e.key)
    elif e.kind=="revision" and e.key in {d["id"] for d in st["due"]}:
        emit(s,"revision",{"id":e.key},"Revision completed: "+e.key.split("@")[0])
    elif e.kind=="session" and e.minutes:
        emit(s,"session",{"minutes":e.minutes},f"Study session logged: {e.minutes} minutes")
    elif e.kind=="paper" and e.key and e.score<=e.max:
        emit(s,"paper",{"key":e.key,"score":e.score,"max":e.max,"minutes":e.minutes},f"Paper completed (self-marked): {e.key}, {e.score:g}/{e.max:g}, {e.minutes} min")
    else: raise HTTPException(422,"Invalid event")
    s.flush(); st=state(s); goal=st["settings"]["goal"]
    if st["todayCount"]>=goal and not any(a["kind"]=="goal" and a["at"][:10]==st["today"] for a in st["activity"]):
        emit(s,"goal",{},f"Daily goal achieved: {st['todayCount']} of {goal} tasks")
    s.commit(); return state(s)

class Prefs(BaseModel): goal:int=Field(ge=1,le=10); notify:list[str]
@app.put("/api/settings",dependencies=[only("guardian")])
def prefs(p:Prefs,s:Session=Depends(db)):
    s.merge(Setting(key="main",value={"goal":p.goal,"notify":[k for k in p.notify if k in KINDS]})); s.commit()
    return state(s)
