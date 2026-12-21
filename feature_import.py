"""Import pinned Phase 3/5 candidates only. Never approve content."""
import argparse
import json
from pathlib import Path
from collections import Counter
from datetime import date
from feature_preflight import PACKAGES, load, validate, database_check, require

KEYS = {
    "sources": ("source_id",),
    "tajweed_rules": ("rule_id",),
    "tajweed_annotations": ("annotation_id",),
    "emotion_labels": ("emotion_id",),
    "emotion_mapping_groups": ("mapping_id",),
    "emotion_mapping_group_verses": ("mapping_id","verse_id"),
    "knowledge_records": ("record_id",),
    "knowledge_record_verses": ("record_id","verse_id"),
    "dataset_record_provenance": ("entity_type","entity_id","dataset_phase","dataset_version"),
}
JSON_FIELDS = {"manifest_json","original_record_json"}
def j(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
def plan(folder, feature):
    data=load(folder)
    report, verses, story_ev, evidence=validate(data)
    require(all(c["record_id"] in {"KB-ST-004-EN","KB-ST-004-MS"} for c in report["content_conflicts"]),
            "Unexpected content conflicts")
    require(feature in {"tajweed","emotion"}, "Unsupported feature")
    phase=3 if feature=="tajweed" else 5
    version="0.1.1" if phase==3 else "0.1.0"
    package, sha=PACKAGES[phase]
    rows=[]
    def add(table, **fields):
        require(table in KEYS,"Unknown table")
        rows.append((table,fields))
    def provenance(kind, ident, filename, record):
        add("dataset_record_provenance",entity_type=kind,entity_id=ident,
            dataset_phase=str(phase),dataset_version=version,package_name=package,
            package_sha256=sha,source_file=filename,original_record_json=j(record),
            original_review_status=record.get("content_review_status",record.get("review_status")),
            reviewer=record.get("reviewer"),review_date=record.get("review_date"),
            approved_for_rag=0,approved_for_public_display=0)
    def get(name):
        return data[phase,name+".jsonl"]
    def source(r,filename):
        sid=r["source_id"]
        add("sources",source_id=sid,title=r.get("source_name") or r["title"],
            source_type=r["source_type"],publisher=r.get("publisher"),edition=r.get("edition"),
            version=r.get("version"),publication_date=r.get("release_date"),
            license_info=r.get("license_name"),license_url=r.get("license_url"),
            attribution=r.get("attribution_text"),source_url=r.get("source_url"),
            manifest_json=j(r),verified=0,notes=r.get("notes") or r.get("description"))
        provenance("source",sid,filename,r)
    if phase==3:
        for r in get("sources"):
            if r["source_id"] in {"SRC-TAJWEED-QF-001","SRC-TAJWEED-QWS-001"}:
                source(r,"sources.jsonl")
        for r in get("tajweed_rules_review"):
            ident=r["educational_rule_id"]
            add("tajweed_rules",rule_id=ident,rule_name_ms=r["name_ms"],
                rule_name_en=r["name_en"],description_ms=r["explanation_ms"],
                description_en=r["explanation_en"],source_id="SRC-TAJWEED-QWS-001",verified=0)
            provenance("tajweed_rule",ident,"tajweed_rules_review.jsonl",r)
        for r in get("tajweed_annotations_review"):
            ident=r["annotation_id"]
            add("tajweed_annotations",annotation_id=ident,verse_id=r["verse_id"],
                rule_id=r["educational_rule_id"],start_offset=r["display_utf16_start"],
                end_offset=r["display_utf16_end"],offset_unit="utf16",
                text_edition=r["arabic_text_edition"],reviewed_phrase=r["display_matched_text"],
                verse_text_sha256=r["arabic_text_sha256"],note_ms=None,note_en=None,
                source_id="SRC-TAJWEED-QWS-001",reviewed_by=r.get("reviewer"),
                content_review_status="pending",verified=0)
            provenance("tajweed_annotation",ident,"tajweed_annotations_review.jsonl",r)
        knowledge_file="tajweed_knowledge_review"
        for r in get("tajweed_knowledge_provenance"):
            provenance("knowledge_review",r["record_id"],"tajweed_knowledge_provenance.jsonl",r)
    else:
        for r in get("emotion_sources"): source(r,"emotion_sources.jsonl")
        # Local bilingual UI labels, not religious evidence; preserve original IDs.
        labels={"fear":("Takut","Fear"),"happiness":("Gembira","Happiness"),
                "sadness":("Sedih","Sadness"),"worry":("Risau","Worry")}
        for ident in sorted({r["emotion_id"] for r in get("emotion_catalog")}):
            ms,en=labels[ident]
            add("emotion_labels",emotion_id=ident,label_ms=ms,label_en=en,
                source_id="SRC-EMOTION-JUZ30-001",verified=0)
        for r in get("emotion_catalog"):
            ident=r["mapping_id"]
            add("emotion_mapping_groups",mapping_id=ident,emotion_id=r["emotion_id"],
                title_ms=r["title_ms"],title_en=r["title_en"],explanation_ms=r["explanation_ms"],
                explanation_en=r["explanation_en"],reference_range=r["reference_range"],
                source_id=r["source_id"],content_review_status="pending",verified=0)
            provenance("emotion_group",ident,"emotion_catalog.jsonl",r)
            for v in r["verse_ids"]:
                add("emotion_mapping_group_verses",mapping_id=ident,verse_id=v)
        for r in get("emotion_verse_evidence"):
            provenance("emotion_verse",r["mapping_id"]+":"+r["verse_id"],"emotion_verse_evidence.jsonl",r)
        knowledge_file="emotions"
    for r in get(knowledge_file):
        ident=r["record_id"]
        add("knowledge_records",record_id=ident,category=r["category"],snippet=r["snippet"],
            language_code=r["language"],source_id=r["source_id"],content_review_status="pending",verified=0)
        provenance("knowledge_record",ident,knowledge_file+".jsonl",r)
        for v in r["verse_ids"]:
            add("knowledge_record_verses",record_id=ident,verse_id=v)
    seen=set()
    for table,r in rows:
        key=(table,tuple(r[k] for k in KEYS[table]))
        require(key not in seen,"Duplicate planned key: "+str(key))
        seen.add(key)
        for k in ("verified","approved_for_rag","approved_for_public_display"):
            require(k not in r or r[k]==0,"Unexpected approval")
    return rows,(verses,story_ev,evidence)

def equivalent(k,a,b):
    if k in JSON_FIELDS:
        return json.loads(a) == json.loads(b) if isinstance(a,str) else a==json.loads(b)
    if isinstance(a,date): a=a.isoformat()
    return a==b

def execute(conn,rows,apply=False):
    cur=conn.cursor(dictionary=True)
    counts=Counter()
    try:
        conn.start_transaction()
        cur.execute("SELECT DATABASE() AS db")
        require(cur.fetchone()["db"]=="quranbuddies_dev","Wrong database")
        cur.execute("SELECT migration_name FROM schema_migrations WHERE migration_name=%s",
                    ("003_feature_dataset_integration.sql",))
        require(cur.fetchone() is not None,"Migration 003 missing")
        for table,r in rows:
            keys=KEYS[table]
            cols=list(r)
            where=" AND ".join(f"`{k}`=%s" for k in keys)
            names=", ".join(f"`{k}`" for k in cols)
            cur.execute(f"SELECT {names} FROM `{table}` WHERE {where} FOR UPDATE",
                        tuple(r[k] for k in keys))
            existing=cur.fetchone()
            if existing is not None:
                require(all(equivalent(k,existing[k],r[k]) for k in cols),
                        f"Existing record differs: {table} {tuple(r[k] for k in keys)}")
                counts[(table,"unchanged")]+=1
                continue
            if apply:
                placeholders=", ".join(["%s"]*len(cols))
                cur.execute(f"INSERT INTO `{table}` ({names}) VALUES ({placeholders})",
                            tuple(r[k] for k in cols))
            counts[(table,"insert" if apply else "would_insert")]+=1
        if apply: conn.commit()
        else: conn.rollback()
        return dict(sorted((f"{t}.{a}",n) for (t,a),n in counts.items()))
    except BaseException:
        conn.rollback()
        raise
    finally: cur.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--handoffs",type=Path,required=True)
    p.add_argument("--feature",choices=["tajweed","emotion"],required=True)
    p.add_argument("--apply",action="store_true")
    p.add_argument("--offline",action="store_true")
    args=p.parse_args()
    require(not(args.apply and args.offline),"Cannot apply offline")
    rows,checks=plan(args.handoffs,args.feature)
    print(json.dumps(dict(Counter(t for t,r in rows)),indent=2))
    if args.offline:
        print("OFFLINE PLAN ONLY - NO DATABASE CONNECTION")
        return
    database_check(*checks)
    from backend.db import get_db_connection
    conn=get_db_connection()
    try:
        result=execute(conn,rows,args.apply)
    finally: conn.close()
    print(json.dumps(result,indent=2))
    print("IMPORT COMMITTED" if args.apply else "DRY RUN COMPLETED - NO DATABASE WRITES")
    print("All imported candidates remain unverified. Stories excluded.")
if __name__=="__main__":
    main()
