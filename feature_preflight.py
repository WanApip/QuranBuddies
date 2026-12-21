"""QuranBuddies D5 read-only dataset preflight. No SQL writes."""
import argparse, hashlib, json, zipfile
from pathlib import Path
from collections import Counter

PACKAGES = {
3: ("QuranBuddies_Danish_Phase3_Tajwid_Handoff_v0.1.1.zip","2a614a7bccedf32a460b083939c4b85b61ed3d45564c8aacca60e0c2c3c189bd"),
4: ("QuranBuddies_Phase4_Stories_Handoff_v0.1.0.zip","4024625982b242209678bcb3ef63f5c9c9e7635c0d33322107de9a6f4d8200ab"),
5: ("QuranBuddies_Phase5_Emotion_Handoff_v0.1.0.zip","937175a55b0e5b6daab2a5f04875800b33064a652c7844e861c6f9f3571b630a")}
def require(ok, msg):
    if not ok: raise ValueError(msg)
def digest(b): return hashlib.sha256(b).hexdigest()
def index(rows,key):
    d={}
    for r in rows:
        k=r[key]
        require(isinstance(k,str) and k and k not in d, f"Duplicate/invalid {key}: {k}")
        d[k]=r
    return d
def load(folder):
    data={}
    for phase,(name,sha) in PACKAGES.items():
        p=folder/name
        require(digest(p.read_bytes())==sha,f"Unexpected fingerprint: {name}")
        with zipfile.ZipFile(p) as z:
            require(z.testzip() is None,f"Corrupt ZIP: {name}")
            for n in z.namelist():
                if n.endswith(".jsonl"):
                    key=(phase,n.replace("\\","/").split("/")[-1])
                    require(key not in data,f"Ambiguous member: {key}")
                    data[key]=[json.loads(s) for s in z.read(n).decode("utf-8-sig").splitlines() if s.strip()]
    return data
def validate(d):
    get=lambda p,n:d[p,n+".jsonl"]
    verses=index(get(3,"verses"),"verse_id")
    require(len(verses)==564,"Verse count")
    for v,r in verses.items():
        require(v==f"{r['surah_no']}:{r['ayah_no']}" and 78<=r["surah_no"]<=114,"Verse scope "+v)
        require(digest(r["arabic_text"].encode("utf-8"))==r["arabic_text_sha256"],"Arabic hash "+v)
    rules=index(get(3,"tajweed_rules_review"),"educational_rule_id")
    ann=index(get(3,"tajweed_annotations_review"),"annotation_id")
    stories=index(get(4,"story_catalog"),"story_id")
    emotions=index(get(5,"emotion_catalog"),"mapping_id")
    provenance=index(get(3,"tajweed_knowledge_provenance"),"record_id")
    source_sets=[get(3,"sources"),get(4,"story_sources"),get(5,"emotion_sources")]
    sources={r["source_id"] for group in source_sets for r in group}
    def refs(r):
        vs=r["verse_ids"]
        require(isinstance(vs,list) and vs and len(vs)==len(set(vs)) and set(vs)<=verses.keys(),"Invalid refs "+str(r))
    def pending(r):
        require(r.get("verified") is False,"Unexpected verification")
        for k in ("approved_for_rag","approved_for_public_display","approved_for_highlighting","production_ready"):
            if k in r: require(r[k] is False,"Unexpected approval "+k)
    for group in (rules,ann,stories,emotions,provenance):
        for r in group.values(): pending(r)
    for a in ann.values():
        v=verses[a["verse_id"]]; text=v["arabic_text"]
        require(a["educational_rule_id"] in rules,"Unknown rule")
        require(a["rule_id"] in rules[a["educational_rule_id"]]["source_rule_ids"],"Corpus rule mismatch")
        require(a["arabic_text_sha256"]==v["arabic_text_sha256"] and a["arabic_text_edition"]==v["arabic_text_edition"] and a["arabic_text_version"]==v["arabic_text_version"] and a["arabic_source_id"]==v["source_id"],"Annotation edition/hash mismatch")
        for prefix,phrase in (("","matched_text"),("display_","display_matched_text")):
            s,e=a[prefix+"start"],a[prefix+"end"]
            require(type(s) is int and type(e) is int and 0<=s<e<=len(text),"Invalid span")
            require(text[s:e]==a[phrase],"Phrase mismatch")
            require(len(text[:s].encode("utf-16-le"))//2==a[prefix+"utf16_start"] and len(text[:e].encode("utf-16-le"))//2==a[prefix+"utf16_end"],"UTF16 mismatch")
    knowledge=[]
    conflicts=[]
    for phase,name,category,expected in [(3,"tajweed_knowledge_review","tajweed",20),(4,"stories","story",16),(5,"emotions","emotion",48)]:
        rr=get(phase,name); require(len(rr)==expected,"Knowledge count")
        for r in rr:
            pending(r); refs(r)
            require(r["category"]==category and r["language"] in ("en","ms") and r["source_id"] in sources and r["snippet"].strip(),"Knowledge shape")
            if phase==3:
                p=provenance[r["record_id"]]
                require(p["source_id"]==r["source_id"] and p["educational_rule_id"] in rules,"Provenance mismatch")
            else:
                cat=stories if phase==4 else emotions
                parent=cat[r["story_id" if phase==4 else "mapping_id"]]
                require(r["verse_ids"]==parent["verse_ids"] and r["source_id"]==parent["source_id"],"Parent mismatch")
                field=("snippet_" if phase==4 else "explanation_")+r["language"]
                if r["snippet"]!=parent[field]:
                    conflicts.append({"record_id":r["record_id"],"field":field,"knowledge_text":r["snippet"],"catalog_text":parent[field]})
            knowledge.append(r)
    index(knowledge,"record_id")
    for group in (stories,emotions):
        for r in group.values(): refs(r)
    evidence=get(5,"emotion_verse_evidence")
    pairs=[(r["mapping_id"],r["verse_id"]) for r in evidence]
    expected={(m,v) for m,r in emotions.items() for v in r["verse_ids"]}
    require(len(pairs)==len(set(pairs)) and set(pairs)==expected,"Emotion evidence relationships")
    story_ev=index(get(4,"story_verse_evidence"),"verse_id")
    require(set(story_ev)=={v for r in stories.values() for v in r["verse_ids"]},"Story evidence coverage")
    for v,r in story_ev.items(): require(r["arabic_text_sha256"]==verses[v]["arabic_text_sha256"],"Story hash")
    require((len(rules),len(ann),len(stories),len(emotions),len(pairs),len(knowledge))==(10,40,8,24,87,84),"Counts changed")
    report={"verses":len(verses),"rules":len(rules),"annotations":len(ann),"stories":len(stories),"story_relationships":sum(len(r["verse_ids"]) for r in stories.values()),"emotion_groups":len(emotions),"emotion_labels":sorted({r["emotion_id"] for r in emotions.values()}),"emotion_relationships":len(pairs),"knowledge":dict(Counter(r["category"] for r in knowledge)),"knowledge_relationships":sum(len(r["verse_ids"]) for r in knowledge),"overlapping_display_candidates":sum(bool(r["display_overlap_detected"]) for r in ann.values()),"new_source_candidates":sorted(sources-{"SRC-AR-TANZIL-001","SRC-TRANS-EN-001","SRC-TRANS-MS-001"}),"production_eligible":0,"content_conflicts":conflicts,"import_ready":not conflicts}
    return report,verses,story_ev,evidence
def database_check(verses,story_ev,evidence):
    from backend.db import get_db_connection
    conn=get_db_connection(); cur=conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT DATABASE() AS db")
        require(cur.fetchone()["db"]=="quranbuddies_dev","Wrong database")
        cur.execute("SELECT verse_id,arabic_text,arabic_text_sha256,text_edition,text_version,arabic_source_id,verified FROM verses")
        actual=index(cur.fetchall(),"verse_id")
        require(actual.keys()==verses.keys(),"Database verse inventory mismatch")
        for v,r in verses.items():
            a=actual[v]
            require(a["arabic_text"]==r["arabic_text"] and a["arabic_text_sha256"]==r["arabic_text_sha256"] and a["text_edition"]==r["arabic_text_edition"] and a["text_version"]==r["arabic_text_version"] and a["arabic_source_id"]==r["source_id"],"Database verse mismatch "+v)
        cur.execute("SELECT verse_id,language_code,source_id,quranenc_record_id FROM translations")
        translations={(r["verse_id"],r["language_code"],r["source_id"]):str(r["quranenc_record_id"]) for r in cur.fetchall()}
        for r in list(story_ev.values())+evidence:
            for lang,word in (("en","english"),("ms","malay")):
                key=(r["verse_id"],lang,r[word+"_source_id"])
                require(translations.get(key)==str(r[word+"_quranenc_record_id"]),"Translation reference mismatch "+str(key))
        counts={}
        for t in ("sources","surahs","verses","translations","tajweed_rules","tajweed_annotations","stories","story_verse_refs","emotion_labels","emotion_verse_mappings","knowledge_records","knowledge_record_verses"):
            cur.execute(f"SELECT COUNT(*) AS n FROM `{t}`"); counts[t]=cur.fetchone()["n"]
        return counts
    finally:
        cur.close();conn.close()
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--handoffs",type=Path,required=True)
    p.add_argument("--check-db",action="store_true")
    args=p.parse_args()
    report,verses,story_ev,evidence=validate(load(args.handoffs))
    if args.check_db: report["database_counts"]=database_check(verses,story_ev,evidence)
    print(json.dumps(report,indent=2,ensure_ascii=True))
    print("PREFLIGHT COMPLETED - NO DATABASE WRITES")
    if report["content_conflicts"]:
        print("IMPORT BLOCKED: unresolved catalog/knowledge differences")
        raise SystemExit(2)
if __name__=="__main__": main()
