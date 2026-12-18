# -*- coding: utf-8 -*-
import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
from unittest.mock import patch
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from server import App, make_server
import library_db as db

class DuplicateApiTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  self.lib=Path(self.tmp.name)/"library";self.lib.mkdir()
  self.app=App(self.lib,ROOT/"ui",runner=lambda argv: None)
  c=db.connect(self.app.db_path)
  c.execute("INSERT INTO books(id,title) VALUES(1,'API Book')")
  for iid,page in ((1,1),(2,2)):
   rel=f"images/{iid}.jpg";p=self.lib/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"test"+bytes([iid]))
   c.execute("INSERT INTO images(id,book_id,page,file,w,h,bbox,phash,usable,analysis_level,confidence) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
    (iid,1,page,rel,100,100,"box"+str(iid),"0000000000000000",1,2,.8))
  c.commit();c.close()
  self.httpd=make_server(self.app,0)
  self.thread=threading.Thread(target=self.httpd.serve_forever,daemon=True);self.thread.start()
  self.base=f"http://127.0.0.1:{self.app.port}"
  with urllib.request.urlopen(self.base+"/") as response:
   self.cookie=response.headers.get("Set-Cookie").split(";",1)[0]
 def tearDown(self):
  self.httpd.shutdown();self.httpd.server_close();self.thread.join(timeout=2)
  self.app.close();self.tmp.cleanup()
 def request(self,path,method="GET",payload=None):
  data=json.dumps(payload).encode() if payload is not None else None
  req=urllib.request.Request(self.base+path,data=data,method=method,headers={"Cookie":self.cookie,"Content-Type":"application/json"})
  with urllib.request.urlopen(req) as r:return r.status,json.loads(r.read().decode())
 def test_get_preview_merge_api_roundtrip(self):
  status,result=self.request("/api/duplicates?threshold=0")
  self.assertEqual(status,200);self.assertEqual(result["checked"],2)
  status,preview=self.request("/api/duplicates/preview","POST",{"keeper_id":1,"duplicate_ids":[2]})
  self.assertEqual(status,200);self.assertEqual(preview["keeper"]["id"],1)
  status,merged=self.request("/api/duplicates/merge","POST",{"keeper_id":1,"duplicate_ids":[2]})
  self.assertEqual(status,200);self.assertEqual(merged["merged"],[2])
  c=db.connect(self.app.db_path)
  try:self.assertEqual(c.execute("SELECT COUNT(*) FROM images").fetchone()[0],1)
  finally:c.close()

 def test_app_initialization_closes_all_sqlite_connections(self):
  temp= tempfile.TemporaryDirectory()
  connections=[]
  real_connect=sqlite3.connect
  def tracked_connect(*args,**kwargs):
   conn=real_connect(*args,**kwargs);connections.append(conn);return conn
  app=None
  try:
   with patch("sqlite3.connect",side_effect=tracked_connect):
    app=App(Path(temp.name)/"other-library",ROOT/"ui",runner=lambda argv:0)
    app.close()
   open_connections=[]
   for conn in connections:
    try:
     conn.execute("SELECT 1")
     open_connections.append(conn)
    except sqlite3.ProgrammingError:
     pass
   self.assertEqual(open_connections,[],"App initialization leaked SQLite connections")
  finally:
   if app is not None:app.close()
   temp.cleanup()

 def test_background_task_api_and_paginated_results(self):
  status,created=self.request("/api/duplicates/tasks","POST",{"threshold":0})
  self.assertEqual(status,202)
  task_id=created["task"]["id"]
  deadline=__import__("time").monotonic()+5
  while __import__("time").monotonic()<deadline:
   status,state=self.request(f"/api/duplicates/tasks/{task_id}")
   if state["task"]["status"] in ("done","error","cancelled"):
    break
   __import__("time").sleep(.01)
  self.assertEqual(state["task"]["status"],"done",state["task"].get("error"))
  status,page=self.request(f"/api/duplicates/tasks/{task_id}/results?offset=0&limit=1")
  self.assertEqual(status,200)
  self.assertEqual(page["total_groups"],1)
  self.assertEqual(len(page["groups"]),1)
  self.assertEqual({x["id"] for x in page["groups"][0]},{1,2})

 def test_background_task_list_does_not_expose_internal_owner_fields(self):
  status,created=self.request("/api/duplicates/tasks","POST",{"threshold":0})
  self.assertEqual(status,202)
  status,result=self.request("/api/duplicates/tasks")
  self.assertEqual(status,200)
  task=next(row for row in result["tasks"] if row["id"]==created["task"]["id"])
  self.assertNotIn("owner_token",task)
  self.assertNotIn("owner_pid",task)
  self.assertIn("can_cancel",task)

 def test_background_task_api_unknown_task_returns_404(self):
  try:
   self.request("/api/duplicates/tasks/99999")
  except urllib.error.HTTPError as e:
   try:self.assertEqual(e.code,404)
   finally:e.close()
  else:self.fail("unknown task unexpectedly returned successfully")

 def test_background_task_api_rejects_invalid_book_filter(self):
  try:
   self.request("/api/duplicates/tasks","POST",{"threshold":8,"book_id":"1 OR 1=1"})
  except urllib.error.HTTPError as e:
   status=e.code;result=json.loads(e.read().decode())
  else:
   self.fail("invalid book filter unexpectedly accepted")
  self.assertEqual(status,400)
  self.assertIn("номер книги",result["error"])

 def test_cross_book_merge_returns_conflict(self):
  c=db.connect(self.app.db_path)
  c.execute("INSERT INTO books(id,title) VALUES(2,'Other')")
  rel="images/3.jpg";(self.lib/rel).write_bytes(b"third")
  c.execute("INSERT INTO images(id,book_id,page,file,w,h,bbox,phash) VALUES(3,2,1,?,100,100,'box3','0000000000000000')",(rel,))
  c.commit();c.close()
  try:self.request("/api/duplicates/merge","POST",{"keeper_id":1,"duplicate_ids":[3]})
  except urllib.error.HTTPError as e:
   try:self.assertEqual(e.code,409)
   finally:e.close()
  else:self.fail("cross-book merge unexpectedly succeeded")
if __name__=="__main__":unittest.main()
