"""Single-owner workspace authentication; X tokens belong to the integration."""
from contextlib import contextmanager
import hashlib
import hmac
import os
import secrets
import sqlite3
import time

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from settings import STATE_DIR, PUBLIC_ORIGIN

COOKIE="flow_session"
TTL=7*24*3600
router=APIRouter(prefix="/auth")

@contextmanager
def store():
    db=sqlite3.connect(STATE_DIR/"auth.sqlite", timeout=10)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS owner(id INTEGER PRIMARY KEY CHECK(id=1),name TEXT,salt BLOB,digest BLOB)")
        db.execute("CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,expires INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS failures(at INTEGER)")
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:db.close()

def configured():
    with store() as db:return bool(db.execute("SELECT 1 FROM owner").fetchone())

def initialize():
    with store() as db:
        key=STATE_DIR/"setup-code"
        if not db.execute("SELECT 1 FROM owner").fetchone() and not key.exists():
            key.write_text(secrets.token_urlsafe(24))
            key.chmod(0o600)

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def user(request):
    token=request.cookies.get(COOKIE)
    if not token:return None
    with store() as db:
        row=db.execute("SELECT name FROM owner,sessions WHERE token=? AND expires>?",(digest(token),time.time())).fetchone()
        return row[0] if row else None

def derive(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**15,r=8,p=1,maxmem=64*1024*1024)

class Credentials(BaseModel):
    name:str=Field(min_length=1,max_length=64)
    password:str=Field(min_length=1,max_length=256)
    code:str=Field(default="",max_length=128)

def issue(db,response):
    token=secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=?",(time.time(),))
    db.execute("INSERT INTO sessions VALUES(?,?)",(digest(token),int(time.time())+TTL))
    response.set_cookie(COOKIE,token,max_age=TTL,httponly=True,samesite="strict",secure=PUBLIC_ORIGIN.startswith("https://"),path="/")

@router.get("/session")
def session(request:Request):
    name=user(request)
    return {"authenticated":bool(name),"name":name,"setup":not configured()}

@router.post("/setup")
def setup(c:Credentials,response:Response):
    if not c.name.strip() or len(c.password)<12:raise HTTPException(422,"invalid_setup")
    key=STATE_DIR/"setup-code"
    with store() as db:
        if db.execute("SELECT 1 FROM owner").fetchone():raise HTTPException(409,"already_configured")
        if not key.is_file() or not hmac.compare_digest(digest(key.read_text().strip()),digest(c.code.strip())):
            raise HTTPException(403,"invalid_code")
        salt=os.urandom(16)
        db.execute("INSERT INTO owner VALUES(1,?,?,?)",(c.name.strip(),salt,derive(c.password,salt)))
        issue(db,response)
    key.unlink(missing_ok=True)
    return {"authenticated":True}

@router.post("/login")
def login(c:Credentials,response:Response):
    with store() as db:
        db.execute("DELETE FROM failures WHERE at<?",(int(time.time())-300,))
        if db.execute("SELECT COUNT(*) FROM failures").fetchone()[0]>=12:raise HTTPException(429,"try_later")
        row=db.execute("SELECT name,salt,digest FROM owner").fetchone()
        valid=bool(row and hmac.compare_digest(derive(c.password,row[1]),row[2]) and c.name.strip()==row[0])
        if valid:
            db.execute("DELETE FROM failures")
            issue(db,response)
        else:db.execute("INSERT INTO failures VALUES(?)",(int(time.time()),))
    if not valid:raise HTTPException(401,"invalid_credentials")
    return {"authenticated":True}

@router.post("/logout")
def logout(request:Request,response:Response):
    with store() as db:db.execute("DELETE FROM sessions WHERE token=?",(digest(request.cookies.get(COOKIE,"")),))
    response.delete_cookie(COOKIE,path="/")
    return {"authenticated":False}

if __name__ == "__main__":
    import getpass
    import sys
    if sys.argv[1:] != ["reset-password"] or not configured():
        raise SystemExit("Usage for an existing local owner: python sessions.py reset-password")
    password=getpass.getpass("New workspace password (12+ characters): ")
    if len(password)<12 or len(password)>256 or password!=getpass.getpass("Repeat password: "):
        raise SystemExit("Invalid password or confirmation")
    salt=os.urandom(16)
    with store() as db:
        db.execute("UPDATE owner SET salt=?,digest=? WHERE id=1",(salt,derive(password,salt)))
        db.execute("DELETE FROM sessions")
    print("Password updated; all sessions signed out.")
