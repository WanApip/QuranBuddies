import unittest
from pathlib import Path
from collections import Counter
from feature_import import plan, execute, KEYS

class FakeDB:
    def __init__(self):
        self.data={}; self.before={}; self.commits=0; self.writes=0; self.fail_at=None
    def cursor(self,dictionary=True): return self
    def start_transaction(self): self.before=dict(self.data)
    def commit(self): self.commits+=1
    def rollback(self): self.data=dict(self.before)
    def close(self): pass
    def fetchone(self): return self.result
    def execute(self,sql,params=()):
        if sql.startswith("SELECT DATABASE"):
            self.result={"db":"quranbuddies_dev"}
        elif "FROM schema_migrations" in sql:
            self.result={"migration_name":params[0]}
        elif sql.startswith("SELECT "):
            table=sql.split(" FROM `")[1].split("`")[0]
            self.result=self.data.get((table,tuple(params)))
        elif sql.startswith("INSERT "):
            table=sql.split("`")[1]
            cols=[x.strip(" `") for x in sql.split(" (")[1].split(")")[0].split(",")]
            row=dict(zip(cols,params))
            self.writes+=1
            if self.writes==self.fail_at: raise RuntimeError("simulated insert failure")
            self.data[table,tuple(row[k] for k in KEYS[table])]=row
        else: raise AssertionError(sql)

class TestImporter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        folder=Path(os.environ["QB_HANDOFFS"])
        cls.tajweed=plan(folder,"tajweed")[0]
        cls.emotion=plan(folder,"emotion")[0]
    def test_counts(self):
        for rows,expected in [(self.tajweed,{"tajweed_rules":10,"tajweed_annotations":40,"knowledge_records":20,"knowledge_record_verses":80,"sources":2}),(self.emotion,{"emotion_labels":4,"emotion_mapping_groups":24,"emotion_mapping_group_verses":87,"knowledge_records":48,"knowledge_record_verses":174,"sources":1})]:
            counts=Counter(t for t,r in rows)
            for t,n in expected.items(): self.assertEqual(counts[t],n)
    def test_flags_and_scope(self):
        for t,r in self.tajweed+self.emotion:
            self.assertNotIn(t,{"verses","translations","stories","story_verse_refs"})
            for k in ("verified","approved_for_rag","approved_for_public_display"):
                if k in r: self.assertEqual(r[k],0)
    def test_dry_run(self):
        db=FakeDB()
        execute(db,self.tajweed)
        self.assertEqual(db.writes,0); self.assertEqual(db.data,{})
    def test_repeat(self):
        db=FakeDB()
        execute(db,self.tajweed,True); execute(db,self.emotion,True)
        before=dict(db.data); writes=db.writes
        execute(db,self.tajweed,True); execute(db,self.emotion,True)
        self.assertEqual(db.data,before); self.assertEqual(db.writes,writes)
    def test_rollback(self):
        db=FakeDB(); db.fail_at=5
        with self.assertRaises(RuntimeError): execute(db,self.tajweed,True)
        self.assertEqual(db.data,{}); self.assertEqual(db.commits,0)
    def test_conflicting_existing(self):
        db=FakeDB(); execute(db,self.tajweed,True)
        key=next(k for k in db.data if k[0]=="tajweed_rules")
        db.data[key]=dict(db.data[key],verified=1)
        with self.assertRaises(ValueError): execute(db,self.tajweed,True)
        self.assertEqual(db.data[key]["verified"],1)
if __name__=="__main__": unittest.main()
