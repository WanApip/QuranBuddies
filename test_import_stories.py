import unittest, os
from pathlib import Path
from collections import Counter
from import_stories import plan, base
from test_feature_import import FakeDB

class StoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=plan(Path(os.environ["QB_HANDOFFS"]))[0]
    def test_counts(self):
        self.assertEqual(dict(Counter(t for t,r in self.rows)),{
            "sources":1,"dataset_record_provenance":85,"stories":8,
            "story_verse_refs":60,"knowledge_records":16,"knowledge_record_verses":120})
    def test_flags(self):
        for t,r in self.rows:
            self.assertNotIn(t,("verses","translations","tajweed_rules","emotion_mapping_groups"))
            for k in ("verified","approved_for_rag","approved_for_public_display"):
                if k in r: self.assertEqual(r[k],0)
    def test_dry_run(self):
        db=FakeDB(); base.execute(db,self.rows)
        self.assertEqual(db.writes,0)
    def test_repeat(self):
        db=FakeDB(); base.execute(db,self.rows,True); n=db.writes
        base.execute(db,self.rows,True); self.assertEqual(db.writes,n)
    def test_rollback(self):
        db=FakeDB(); db.fail_at=10
        with self.assertRaises(RuntimeError): base.execute(db,self.rows,True)
        self.assertEqual(db.data,{})
    def test_conflict(self):
        db=FakeDB(); base.execute(db,self.rows,True)
        k=next(k for k in db.data if k[0]=="stories")
        db.data[k]=dict(db.data[k],verified=1)
        with self.assertRaises(ValueError): base.execute(db,self.rows,True)
        self.assertEqual(db.data[k]["verified"],1)
