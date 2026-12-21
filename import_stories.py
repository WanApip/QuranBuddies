"""D7: pinned corrected Stories candidate import using D5C transaction engine."""
import argparse
import json
from pathlib import Path
from collections import Counter
import feature_preflight as pre
import feature_import as base

PACKAGE = "QuranBuddies_Phase4_Stories_Handoff_v0.1.1.zip"
SHA = "584c210a087afa78f4da3a1c8e34c7e46c4402d42370e220751962cff8665251"

def plan(folder):
    # Only this process selects the corrected package; original files unchanged.
    previous = pre.PACKAGES[4]
    try:
        pre.PACKAGES[4] = (PACKAGE, SHA)
        data = pre.load(folder)
    finally:
        pre.PACKAGES[4] = previous
    report, verses, evidence, emotion_evidence = pre.validate(data)
    pre.require(report["import_ready"], "Unresolved dataset conflicts")
    base.KEYS.update({"stories": ("story_id",),
                      "story_verse_refs": ("story_id", "verse_id")})
    rows = []
    def add(table, **fields):
        rows.append((table, fields))
    def provenance(kind, ident, filename, record):
        add("dataset_record_provenance", entity_type=kind, entity_id=ident,
            dataset_phase="4", dataset_version="0.1.1",
            package_name=PACKAGE, package_sha256=SHA, source_file=filename,
            original_record_json=base.j(record),
            original_review_status=record.get("content_review_status"),
            reviewer=record.get("reviewer"), review_date=record.get("review_date"),
            approved_for_rag=0, approved_for_public_display=0)
    get=lambda name: data[4,name+".jsonl"]
    source=next(r for r in get("story_sources") if r["source_id"]=="SRC-STORY-JUZ30-001")
    pre.require(source["verified"] is False, "Unexpected source verification")
    add("sources", source_id=source["source_id"], title=source["source_name"],
        source_type=source["source_type"], publisher=source.get("publisher"),
        version=source.get("version"), source_url=source.get("source_url"),
        license_info=source.get("license_name"), manifest_json=base.j(source),
        notes=base.j(source.get("notes")), verified=0)
    provenance("source",source["source_id"],"metadata/sources/story_sources.jsonl",source)
    catalog=pre.index(get("story_catalog"),"story_id")
    for ident,r in catalog.items():
        add("stories",story_id=ident,title_ms=r["title_ms"],title_en=r["title_en"],
            content_ms=r["snippet_ms"],content_en=r["snippet_en"],
            lesson_ms=r["lesson_ms"],lesson_en=r["lesson_en"],
            source_id=r["source_id"],content_review_status="pending",verified=0)
        provenance("story",ident,"data/stories/story_catalog.jsonl",r)
        for v in r["verse_ids"]:
            add("story_verse_refs",story_id=ident,verse_id=v)
    for r in get("stories"):
        ident=r["record_id"]
        parent=catalog[r["story_id"]]
        for field in ("title","snippet","lesson"):
            pre.require(r[field]==parent[field+"_"+r["language"]],"Catalog mismatch")
        pre.require(r["reference_range"]==parent["reference_range"],"Range mismatch")
        add("knowledge_records",record_id=ident,category="story",snippet=r["snippet"],
            language_code=r["language"],source_id=r["source_id"],
            content_review_status="pending",verified=0)
        provenance("knowledge_record",ident,"data/stories/stories.jsonl",r)
        for v in r["verse_ids"]:
            add("knowledge_record_verses",record_id=ident,verse_id=v)
    for v,r in evidence.items():
        provenance("story_verse",v,"data/stories/story_verse_evidence.jsonl",r)
    keys=[(t,tuple(r[k] for k in base.KEYS[t])) for t,r in rows]
    pre.require(len(keys)==len(set(keys)),"Duplicate planned key")
    for t,r in rows:
        for k in ("verified","approved_for_rag","approved_for_public_display"):
            pre.require(k not in r or r[k]==0,"Unexpected approval")
    return rows,(verses,evidence,emotion_evidence)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--handoffs",type=Path,required=True)
    p.add_argument("--apply",action="store_true")
    p.add_argument("--offline",action="store_true")
    args=p.parse_args()
    pre.require(not(args.apply and args.offline),"Cannot apply offline")
    rows,checks=plan(args.handoffs)
    print(json.dumps(dict(Counter(t for t,r in rows)),indent=2))
    if args.offline:
        print("OFFLINE PLAN ONLY")
        return
    pre.database_check(*checks)
    from backend.db import get_db_connection
    conn=get_db_connection()
    try:
        result=base.execute(conn,rows,args.apply)
    finally:
        conn.close()
    print(json.dumps(result,indent=2))
    print("IMPORT COMMITTED" if args.apply else "DRY RUN COMPLETED - NO DATABASE WRITES")
    print("All story candidates remain unverified.")

if __name__=="__main__":
    main()
