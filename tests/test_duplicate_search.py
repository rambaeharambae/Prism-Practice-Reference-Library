# -*- coding: utf-8 -*-
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import duplicate_search as ds

SCHEMA = """
CREATE TABLE books(id INTEGER PRIMARY KEY,title TEXT);
CREATE TABLE images(id INTEGER PRIMARY KEY,book_id INTEGER,page INTEGER,unit TEXT,file TEXT,w INTEGER,h INTEGER,bbox TEXT,
 chapter TEXT,section_path TEXT,caption TEXT,context TEXT,fig_label TEXT,subject TEXT,domain TEXT,also_shows TEXT,
 topic TEXT,topics TEXT,kind TEXT,medium TEXT,difficulty INTEGER,usable INTEGER,description TEXT,instruction TEXT,
 keywords TEXT,confidence REAL,tags_source TEXT,analyzed INTEGER,error TEXT,reviewed INTEGER,embedding TEXT,palette TEXT,
 is_color INTEGER,hue TEXT,temperature TEXT,lightness TEXT,phash TEXT,tax_ver INTEGER,expressions TEXT,analysis_level INTEGER,book_note TEXT);
CREATE TABLE user_meta(image_id INTEGER PRIMARY KEY,fav INTEGER,rating INTEGER,tags TEXT,note TEXT);
CREATE TABLE image_tags(image_id INTEGER,facet TEXT,value TEXT,PRIMARY KEY(image_id,facet,value));
CREATE TABLE collection_items(collection_id INTEGER,image_id INTEGER,PRIMARY KEY(collection_id,image_id));
CREATE TABLE translations(kind TEXT,ref_id INTEGER,lang TEXT,body TEXT,model TEXT,created TEXT,PRIMARY KEY(kind,ref_id,lang));
"""
class DuplicateQATests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.lib=Path(self.tmp.name);(self.lib/'images').mkdir()
  self.db=sqlite3.connect(self.lib/'test.db');self.db.row_factory=sqlite3.Row;self.db.executescript(SCHEMA)
  self.db.execute("INSERT INTO books VALUES(1,'Book A')");self.db.execute("INSERT INTO books VALUES(2,'Book B')")
  self._image(1,1,1,'00'*8,100,100,'images/a.jpg',usable=1,analysis=3,conf=.9)
  self._image(2,1,2,'00'*7+'01',200,200,'images/b.jpg',usable=1,analysis=2,conf=.7)
  self._image(3,1,3,'ff'*8,80,80,'images/c.jpg',usable=1,analysis=1,conf=.5)
  self._image(4,2,1,'00'*8,300,300,'images/d.jpg',usable=1,analysis=3,conf=.99)
  self._image(5,1,4,'invalid',50,50,'images/e.jpg')
  for name in ['a.jpg','b.jpg','c.jpg','d.jpg','e.jpg']:(self.lib/'images'/name).write_bytes(b'fake-image-'+name.encode())
  self.db.commit()
 def tearDown(self):
  self.db.close();self.tmp.cleanup()
 def _image(self,i,b,p,h,w,ht,file,usable=1,analysis=0,conf=0):
  self.db.execute("""INSERT INTO images(id,book_id,page,file,w,h,phash,usable,analysis_level,confidence,subject,topics,keywords)
   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(i,b,p,file,w,ht,h,usable,analysis,conf,'portrait','["face"]','["study"]'))
 def test_search_exact_near_and_group(self):
  r=ds.find_groups(self.db,self.lib,1)
  ids={x['id'] for g in r['groups'] for x in g}
  self.assertEqual(ids,{1,2,4})
  self.assertEqual(r['checked'],5)
 def test_threshold_zero_and_clamp(self):
  exact=ds.find_groups(self.db,self.lib,0)['groups']
  self.assertEqual({r['id'] for g in exact for r in g},{1,4})
  self.assertEqual(ds.find_groups(self.db,self.lib,999)['threshold'],32)
  self.assertEqual(ds.find_groups(self.db,self.lib,-3)['threshold'],0)
 def test_multi_index_matches_bruteforce_for_thresholds_zero_to_eight(self):
  import random
  rng=random.Random(741)
  values=[rng.getrandbits(64) for _ in range(180)]
  values += [0,1,3,7,15,255,65535,(1<<64)-1]
  for threshold in range(9):
   index=ds._MultiIndex(len(values),threshold)
   prior=[]
   for value in values:
    actual=set(index.query(value))
    expected={i for i,old in enumerate(prior) if (value^old).bit_count()<=threshold}
    self.assertEqual(actual,expected,f"threshold={threshold}, value={value:016x}")
    index.add(value,len(prior))
    prior.append(value)

 def test_hamming_distance_uses_numpy_fast_path_and_compatibility_fallback(self):
  values=np.array([0,1,3,255,2**64-1],dtype=np.uint64)
  table=np.fromiter((i.bit_count() for i in range(256)),dtype=np.uint8,count=256)
  expected=[0,1,2,8,64]
  self.assertEqual(ds._hamming_distances(values,table).tolist(),expected)
  with patch.object(ds.np,"bitwise_count",None,create=True):
   self.assertEqual(ds._hamming_distances(values,table).tolist(),expected)

 def test_bk_tree_fallback_matches_bruteforce_for_wide_radii(self):
  import random
  rng=random.Random(9201)
  values=[rng.getrandbits(64) for _ in range(90)]
  for radius in (9,16,32):
   tree=ds._BKTree();prior=[]
   for value in values:
    self.assertEqual(set(tree.query(value,radius)),
                     {i for i,old in enumerate(prior) if (value^old).bit_count()<=radius})
    tree.add(value,len(prior));prior.append(value)
 def test_find_groups_honors_cancellation_during_grouping(self):
  import threading
  for i in range(100,500):
   self._image(i,1,i,f'{i:016x}',40,40,'images/a.jpg')
  self.db.commit()
  cancel=threading.Event()
  def stop_during_grouping(stage,done,total):
   if stage=='Сопоставление хэшей':cancel.set()
  with self.assertRaises(ds.DuplicateScanCancelled):
   ds.find_groups(self.db,self.lib,1,cancel_event=cancel,progress_callback=stop_during_grouping)
 def test_book_filter(self):
  self.assertEqual(ds.find_groups(self.db,self.lib,0,1)['groups'],[])
  self.assertEqual(ds.find_groups(self.db,self.lib,32,2)['groups'],[])
  self.assertEqual(ds.find_groups(self.db,self.lib,0,9999)['groups'],[])
 def test_invalid_hash_skipped(self):
  self.assertTrue(all(5 not in [r['id'] for r in g] for g in ds.find_groups(self.db,self.lib,32)['groups']))
 def test_quality_ranking_resolution(self):
  row=dict(self.db.execute("SELECT * FROM images WHERE id=2").fetchone())
  row2=dict(self.db.execute("SELECT * FROM images WHERE id=1").fetchone())
  self.assertGreater(ds.candidate_quality(row2,self.lib),ds.candidate_quality(row,self.lib))
  row['analysis_level']=row2['analysis_level']; row['confidence']=row2['confidence']
  self.assertGreater(ds.candidate_quality(row,self.lib),ds.candidate_quality(row2,self.lib))
 def test_complete_link_avoids_transitive_false_group(self):
  self._image(6,1,6,'c000000000000000',40,40,'images/a.jpg')
  self._image(7,1,7,'c000000000000001',40,40,'images/a.jpg')
  self._image(8,1,8,'c000000000000003',40,40,'images/a.jpg')
  self.db.commit()
  groups=ds.find_groups(self.db,self.lib,1)['groups']
  found=[{r['id'] for r in g} for g in groups]
  self.assertIn({6,7},found)
  self.assertNotIn({6,7,8},found)
 def test_large_library_multi_index_and_parallel_metadata(self):
  # 2,500 distinct hashes plus a 130-image exact-match cluster.
  for i in range(1000,3500):
   self._image(i,1,i,f'{i:016x}',100+i%7,100,'images/a.jpg')
  for i in range(3500,3630):
   self._image(i,1,i,'deadbeefdeadbeef',300,300,'images/a.jpg')
  self.db.commit()
  result=ds.find_groups(self.db,self.lib,0,workers=4,batch_size=256)
  self.assertEqual(result['checked'],2635)
  groups=[g for g in result['groups'] if len(g)>=100]
  self.assertEqual(len(groups),1)
  self.assertEqual(len(groups[0]),130)
  self.assertEqual(sum(bool(x.get('recommended_keeper')) for x in groups[0]),1)
 def test_candidate_index_matches_bruteforce_for_small_dataset(self):
  for i,h in enumerate(['c000000000000000','c000000000000001',
                        'c000000000000003','c000000000000007',
                        'f000000000000000'],start=20):
   self._image(i,1,i,h,100,100,'images/a.jpg')
  self.db.commit()
  got={frozenset(r['id'] for r in g) for g in ds.find_groups(self.db,self.lib,1)['groups']}
  # Complete-link expected clusters; 0-1 and 2-3 form separate pairs.
  self.assertIn(frozenset({20,21}),got)
  self.assertIn(frozenset({22,23}),got)
 def test_preview_rejects_cross_book(self):
  with self.assertRaises(ValueError):ds.preview_merge(self.db,self.lib,1,[4])
 def test_merge_preserves_user_tags_collections_translations_and_metadata(self):
  (self.lib/'thumbs').mkdir(exist_ok=True)
  (self.lib/'thumbs'/'2_480.jpg').write_bytes(b'thumb')
  self.db.execute("INSERT INTO user_meta VALUES(1,0,2,'[\"a\"]','keeper note')")
  self.db.execute("INSERT INTO user_meta VALUES(2,1,5,'[\"b\"]','duplicate note')")
  self.db.execute("INSERT INTO image_tags VALUES(2,'keyword','extra')")
  self.db.execute("INSERT INTO collection_items VALUES(7,2)")
  self.db.execute("INSERT INTO translations VALUES('image',2,'ru','{\"caption\":\"x\"}','m','now')")
  self.db.commit()
  out=ds.merge_images(self.db,self.lib,1,[2])
  self.assertEqual(out['merged'],[2])
  self.assertIsNotNone(self.db.execute("SELECT 1 FROM images WHERE id=1").fetchone())
  self.assertIsNone(self.db.execute("SELECT 1 FROM images WHERE id=2").fetchone())
  u=self.db.execute("SELECT * FROM user_meta WHERE image_id=1").fetchone()
  self.assertEqual(u['fav'],1);self.assertEqual(u['rating'],5)
  self.assertIn('keeper note',u['note']);self.assertIn('duplicate note',u['note'])
  self.assertEqual(self.db.execute("SELECT COUNT(*) FROM collection_items WHERE image_id=1 AND collection_id=7").fetchone()[0],1)
  self.assertEqual(self.db.execute("SELECT COUNT(*) FROM image_tags WHERE image_id=1 AND value='extra'").fetchone()[0],1)
  self.assertEqual(self.db.execute("SELECT COUNT(*) FROM translations WHERE ref_id=1 AND lang='ru'").fetchone()[0],1)
  self.assertTrue(list((self.lib/'duplicate_archive').iterdir()))
  self.assertEqual(self.db.execute("SELECT COUNT(*) FROM duplicate_merge_archive").fetchone()[0],1)
  self.assertFalse((self.lib/'thumbs'/'2_480.jpg').exists())
  self.assertIn('face',self.db.execute("SELECT topics FROM images WHERE id=1").fetchone()[0])
 def test_invalid_ids_do_not_mutate(self):
  before=self.db.execute("SELECT COUNT(*) FROM images").fetchone()[0]
  with self.assertRaises(ValueError):ds.merge_images(self.db,self.lib,1,[999])
  self.assertEqual(self.db.execute("SELECT COUNT(*) FROM images").fetchone()[0],before)
 def test_keeper_cannot_be_duplicate(self):
  with self.assertRaises(ValueError):ds.preview_merge(self.db,self.lib,1,[1])
 def test_preview_lists_user_content(self):
  self.db.execute("INSERT INTO user_meta VALUES(2,0,0,'[]','hello')");self.db.commit()
  p=ds.preview_merge(self.db,self.lib,1,[2])
  self.assertEqual(p['will_merge']['user_notes'],1)
if __name__=='__main__':unittest.main()
