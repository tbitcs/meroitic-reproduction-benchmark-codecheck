#!/usr/bin/env python3
"""Spec 097 Stage 4.2-4.4 pipeline. Modes: design | stage42 | stage43 | stage44.
Inputs (custody, tower-compute only): Otten corpus pin, Kovetsky acquired corpus
(CC BY 4.0 data), ASJP CLDF (CC BY 4.0). Outputs: aggregate statistics JSON only.
No Otten-derived text is written to any output."""
import json, csv, os, re, sys, hashlib, random, collections, unicodedata

BASE=os.path.dirname(os.path.abspath(__file__))
KOV=f"{BASE}/data/kovetsky"
DATA=f"{BASE}/data/asjp"
OUT=f"{BASE}/outputs"
os.makedirs(OUT,exist_ok=True)

def norm_form(f):
    # NO spelling normalization (Rilly varietas caution): only unicode fold of
    # diacritics used by the gold lexicon (h with dot etc.) to the corpus ASCII
    # mapping, and case-folding. Variants stay distinct forms.
    f=f.strip().lower()
    f=unicodedata.normalize("NFD",f)
    f="".join(c for c in f if unicodedata.category(c)!="Mn")
    f=f.replace("h","x")  # gold lexicon h-dot (h with underdot) -> corpus X/x convention is lossy; keep as x class
    return re.sub(r"[^a-z]","",f)

def skeleton(f):
    return "".join(c for c in f if c not in "aeiou")

# ---------- vocabulary (freeze registration) ----------
CONCEPT_MAP={ # gold/wiktionary gloss keyword -> ASJP parameter ID
 "man":17,"woman":16,"water":75,"foot":46,"kill":62,"give":70,"good":97,
 "small":15,"two":12,"dog":21,"sun":72,"meal, food (eat)":55,"person":18,
 "name":100,"meal":55,"foot":46,"eye":40,"ear":39,"nose":41,"tooth":43,"tongue":44,"hand":48,
 "knee":47,"bone":31,"blood":30,"skin":28,"tree":23,"leaf":25,"fish":19,
 "bird":20,"egg":33,"horn":34,"hair":37,"head":38,"mouth":42,"belly":49,
 "neck":50,"liver":53,"drink":54,"see":57,"hear":58,"die":61,"come":66,
 "star":74,"stone":77,"fire":82,"night":92,"new":96,"full":95,"one":11,
 "louse":22,"breasts":51,"path":85,"mountain":86,"eat":55,"son":None,"child":None}
def build_vocab():
    gold=json.load(open(f"{KOV}/data/gold_lexicon.json",encoding="utf-8"))
    vocab=[]
    for e in gold:
        if e.get("confidence") not in ("certain","probable"): continue
        forms=[e["form"]]+(e.get("variants") or [])
        for f in forms:
            vocab.append({"form":f,"norm":norm_form(f),"gloss":e["gloss"],
                          "confidence":e["confidence"],"category":e.get("category"),
                          "sources":[{"author":s.get("author"),"year":s.get("year"),
                                      "title":s.get("title"),"publication":s.get("publication"),
                                      "pages":s.get("pages")} for s in e.get("sources",[])],
                          "origin":"gold_lexicon_ccby"})
    seen={v["norm"] for v in vocab}
    rows=list(csv.DictReader(open(f"{KOV}/data/nes/meroitic_wiktionary.tsv",encoding="utf-8"),delimiter="\t"))
    for r in rows:
        if "given name" in r["gloss"] or r["pos"]=="proper noun": continue
        nf=norm_form(r["form"])
        if nf in seen: continue
        seen.add(nf)
        vocab.append({"form":r["form"],"norm":nf,"gloss":r["gloss"],"confidence":"wiktionary",
                      "category":r["pos"],"sources":[{"source":r["source"]}],"origin":"wiktionary_ccbysa"})
    for v in vocab:
        key=re.split(r"[,()]", v["gloss"])[0].strip()
        v["concept"]=CONCEPT_MAP.get(key, CONCEPT_MAP.get(v["gloss"].strip()))
    return vocab

NES_LANGS=["OLD_NUBIAN","NOBIIN","DONGOLESE_NUBIAN","KUNUZ_NUBIAN","MEIDOB_NUBIAN","NARA"]
AA_LANGS=["COPTIC","LATE_EGYPTIAN","MIDDLE_EGYPTIAN","AKKADIAN","BIBLICAL_HEBREW","AMHARIC","HAUSA"]
def asjp_forms(lang_ids):
    want=set(lang_ids); out=collections.defaultdict(list)
    with open(f"{DATA}/forms.csv",encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["Language_ID"] in want:
                out[int(r["Parameter_ID"])].append((r["Language_ID"],r["Form"]))
    return out
ASJP_MAP=str.maketrans({"C":"tS","J":"dZ","N":"n","T":"t","L":"l","X":"x","7":"q","5":"s"})
def asjp_skel(form):
    f=form.translate(ASJP_MAP).lower()
    f=re.sub(r"[^a-z]","",f)
    return "".join(c for c in f if c not in "aeiou")
def match(mer_skel, comp_skel):
    if not mer_skel or not comp_skel: return False
    return mer_skel[0]==comp_skel[0] and (len(mer_skel)==1 or len(comp_skel)==1 or mer_skel[1]==comp_skel[1])

def gloss_score(vocab, comp_forms):
    """S = concepts where >=1 Meroitic form matches >=1 comparator form (same concept)."""
    by_concept=collections.defaultdict(list)
    for v in vocab:
        if v["concept"]: by_concept[v["concept"]].append(v)
    S=0; per={}
    for c,vs in sorted(by_concept.items()):
        forms=comp_forms.get(c,[])
        hit=any(match(skeleton(v["norm"]), asjp_skel(f)) for v in vs for (_,f) in forms)
        per[c]=hit; S+=hit
    return S, per, sorted(by_concept)

def perm_p(vocab, comp_forms, S_obs, nperm=10000, seed=20261120):
    rng=random.Random(seed)
    concepts=sorted({v["concept"] for v in vocab if v["concept"]})
    allforms=[f for fs in comp_forms.values() for f in fs]
    ge=0
    for _ in range(nperm):
        shuffled={}
        pool=list(allforms); rng.shuffle(pool)
        # reassign comparator forms to concepts preserving per-concept counts
        idx=0
        for c in sorted(comp_forms):
            k=len(comp_forms[c]); shuffled[c]=pool[idx:idx+k]; idx+=k
        s,_,_=gloss_score(vocab, shuffled)
        ge+= s>=S_obs
    return (1+ge)/(1+nperm)

# ---------- corpus partitions ----------
def inscriptions():
    ins=[json.loads(l) for l in open(f"{KOV}/data/inscriptions.jsonl",encoding="utf-8")]
    seen={}
    for d in ins:
        t=(d.get("text") or "").strip()
        if t and t not in seen: seen[t]=d
    return seen
STRATA={"funerary":"funerary","royal or temple (stela, wall, cartouche, label)":"royal_temple",
        "document (ostracon, papyrus, wood, vessel)":"document","graffito":"graffito"}
def partition():
    seen=inscriptions(); dev=[]; held=[]
    for t,d in seen.items():
        stratum=STRATA.get(d.get("kind","?"),"other")
        h=int(hashlib.sha256(t.encode("utf-8")).hexdigest(),16)%10
        (held if h==0 else dev).append({"text":t,"stratum":stratum,"rem":d.get("id")})
    return dev, held
def examples():
    corpus=f"{BASE}/meroitic-corpus-src"
    dist=set()
    for fn in ["MilletExamples.txt","RillyExamples.txt","Kalabsha_Millet.txt"]:
        for l in open(f"{corpus}/Data/{fn}",encoding="utf-8"):
            l=l.strip()
            if l and not l.startswith("#"): dist.add(l)
    return sorted(dist)

mode=sys.argv[1]
if mode=="design":
    vocab=build_vocab()
    json.dump(vocab,open(f"{OUT}/vocab.json","w",encoding="utf-8"),indent=1,ensure_ascii=False)
    nes=asjp_forms(NES_LANGS); aa=asjp_forms(AA_LANGS)
    dev,held=partition()
    print("VOCAB total",len(vocab),"with concept",sum(1 for v in vocab if v["concept"]))
    print("concepts covered",sorted({v['concept'] for v in vocab if v['concept']}))
    print("NES concepts present",sorted(nes.keys() & {v['concept'] for v in vocab if v['concept']}))
    print("AA concepts present",sorted(aa.keys() & {v['concept'] for v in vocab if v['concept']}))
    print("DEV",len(dev),collections.Counter(d["stratum"] for d in dev))
    print("HELD",len(held),collections.Counter(d["stratum"] for d in held))
    print("EXAMPLES distinct",len(examples()))
    # analytic power: n concepts, bar S>=5, alpha approx from binomial p0=0.10
    from math import comb
    def binom_tail(n,p,k): return sum(comb(n,i)*p**i*(1-p)**(n-i) for i in range(k,n+1))
    n=len({v['concept'] for v in vocab if v['concept']} & set(nes.keys()))
    print("power n(NES overlap)=",n,"alpha(S>=5,p0=.10)=",round(binom_tail(n,0.10,5),4),
          "power@p=.5",round(binom_tail(n,0.5,5),3),"power@p=.35",round(binom_tail(n,0.35,5),3))
    # anchor re-sourcing coverage
    gold=json.load(open(f"{KOV}/data/gold_lexicon.json",encoding="utf-8"))
    byform={norm_form(e["form"]):e for e in gold}
    for a in ["qes","bedewe","amni","ktke","qore","kdi","ste","mk","ato","wos","sorey","peseto","ant","tedxe","terike"]:
        e=byform.get(a)
        print("ANCHOR",a, "FOUND" if e else "MISS", (e["sources"][0].get("author"),e["sources"][0].get("year"),e["sources"][0].get("pages")) if e else "")

# ---------- Stage 4.2 ----------
def tokens_of(text):
    return [t for t in re.split(r"[\s.]+", text.lower()) if t and not t.startswith("#")]
PLACE={"p":"labial","b":"labial","m":"labial","k":"velar","q":"velar","g":"velar","x":"velar",
       "t":"coronal","d":"coronal","s":"coronal","z":"coronal","n":"coronal","l":"coronal","r":"coronal"}
def same_place_rate(words):
    tot=0; same=0
    for w in words:
        cons=[(i,c) for i,c in enumerate(w) if c not in "aeiou" and c.isalpha()]
        for (i1,c1),(i2,c2) in zip(cons,cons[1:]):
            if i2-i1==2:  # exactly one vowel between
                tot+=1
                if PLACE.get(c1) and PLACE.get(c1)==PLACE.get(c2): same+=1
    return (same/tot if tot else None), tot
def stage42():
    vocab=build_vocab()
    nes=asjp_forms(NES_LANGS); aa=asjp_forms(AA_LANGS)
    S1,per1,_=gloss_score(vocab,nes); p1=perm_p(vocab,nes,S1)
    S2,per2,_=gloss_score(vocab,aa); p2=perm_p(vocab,aa,S2)
    dev,held=partition(); ex=examples()
    words=[]
    for d in dev: words+=tokens_of(d["text"])
    for l in ex: words+=tokens_of(l)
    rate,ntot=same_place_rate(words)
    # within-word consonant shuffle null over distinct types with weights
    types=collections.Counter(words); rng=random.Random(20261120)
    ge=0; NPERM=10000
    type_words=list(types.items())
    for _ in range(NPERM):
        sw=[]
        for w,c in type_words:
            cons=[ch for ch in w if ch not in "aeiou" and ch.isalpha()]
            if len(cons)>=2:
                sh=cons[:]; rng.shuffle(sh)
                it=iter(sh); w2="".join(next(it) if (ch not in "aeiou" and ch.isalpha()) else ch for ch in w)
            else: w2=w
            sw+= [w2]*min(c,3)
        r,_t=same_place_rate(sw)
        ge+= (r is not None and rate is not None and r<=rate)
    p_phon=(1+ge)/(1+NPERM)
    nes_words=[f for fs in nes.values() for (_,f) in fs]
    nes_rate,_=same_place_rate([f.lower() for f in nes_words])
    # formative leg
    morph=json.load(open(f"{KOV}/data/gold_morphology.json",encoding="utf-8"))
    dev_tokens=collections.Counter(words)
    formatives=[]
    for m in morph:
        blob=json.dumps(m).lower()
        nes_link=any(k in blob for k in ["nes","nubian","nara","nyima","tama"])
        stem=m["form"].lstrip("-")
        attest=sum(c for tok,c in dev_tokens.items() if tok.endswith(stem) and len(tok)>len(stem))
        formatives.append({"form":m["form"],"nes_comparandum_in_apparatus":nes_link,"dev_token_attestations":attest})
    form_pass=sum(1 for f in formatives if f["nes_comparandum_in_apparatus"] and f["dev_token_attestations"]>=20)
    out={"vocab_R1_attested":{"S":S1,"of_concepts":12,"p":p1,"per_concept":{str(k):v for k,v in per1.items()},"pass":bool(p1<0.01 and S1>=5)},
         "vocab_R2_afroasiatic":{"S":S2,"of_concepts":12,"p":p2,"per_concept":{str(k):v for k,v in per2.items()},"pass":bool(p2<0.01 and S2>=5)},
         "phonotactic_R2":{"meroitic_rate":rate,"pairs":ntot,"shuffle_p":p_phon,"nes_reference_rate":nes_rate,"pass":bool(p_phon<0.01 and nes_rate is not None and rate<nes_rate)},
         "formative_R1_leg":{"formatives_with_nes_and_attestation>=20":form_pass,"detail":formatives,"pass":bool(form_pass>=3)},
         "words_basis":len(words)}
    out["R1_supported"]=out["vocab_R1_attested"]["pass"]
    out["R2_supported"]=bool(out["vocab_R2_afroasiatic"]["pass"] and out["phonotactic_R2"]["pass"])
    out["verdict"]=("R1 SUPPORTED" if out["R1_supported"] else "R2 SUPPORTED" if out["R2_supported"] else "UNDECIDABLE AT THIS POWER (R3 not displaced)")
    json.dump(out,open(f"{OUT}/stage42-results.json","w",encoding="utf-8"),indent=1)
    print(json.dumps({k:v for k,v in out.items() if k!="formative_R1_leg"},indent=1))
    print("formative pass count",form_pass)

# ---------- Stage 4.3 ----------
def stage43():
    vocab=build_vocab(); known={v["norm"] for v in vocab}
    dev,held=partition()
    freq=collections.Counter(); stratum_freq=collections.defaultdict(collections.Counter)
    pos=collections.defaultdict(lambda: collections.Counter()); numadj=collections.Counter(); theo_adj=collections.Counter(); fili_adj=collections.Counter()
    for d in dev:
        toks=tokens_of(d["text"])
        for i,t in enumerate(toks):
            freq[t]+=1; stratum_freq[t][d["stratum"]]+=1
            pos[t]["initial" if i==0 else "final" if i==len(toks)-1 else "medial"]+=1
            nb=[toks[j] for j in (i-1,i+1) if 0<=j<len(toks)]
            if any(x.isdigit() for x in nb): numadj[t]+=1
            if any(x in ("wos","sorey","amni","wosi") for x in nb): theo_adj[t]+=1
            if any(x.startswith("ted") or x.startswith("terike") for x in nb): fili_adj[t]+=1
    cands=[]
    for t,c in freq.most_common(200):
        if c<10 or norm_form(t) in known or len(t)<3: continue
        tot=c; fun=stratum_freq[t]["funerary"]/tot
        fin=pos[t]["final"]/tot; ini=pos[t]["initial"]/tot
        na=numadj[t]/tot; fa=fili_adj[t]/tot
        route=None; reading=None
        if na>=0.20: route,reading="numeral_context_C","quantity or measure term"
        elif fun>=0.80 and fin>=0.50: route,reading="formula_slot_B","closing evaluative term of the funerary formula"
        elif fun>=0.80 and ini>=0.50: route,reading="formula_slot_B","invocation element of the funerary formula"
        elif theo_adj[t]/tot>=0.15: route,reading="theonym_context_BD","cult or offering term (theonym-adjacent)"
        if not route: continue
        # identifiability protocol
        name_rival_survives = fa>=0.10  # form occurs in filiation (name-slot) contexts
        identifiable = (tot>=10) and not name_rival_survives
        cands.append({"form":t,"dev_occurrences":tot,"route":route,"candidate_reading":reading,
            "funerary_share":round(fun,3),"final_share":round(fin,3),"initial_share":round(ini,3),
            "numeral_adjacency":round(na,3),"filiation_adjacency":round(fa,3),
            "identifiability":{"min_count_met":bool(tot>=10),
                "discriminating_dimension":"stratum and position profile vs proper-name rival (name-slot/filiation behaviour) and vs grammatical-formative rival (cross-stratum uniformity)",
                "name_rival_survives":bool(name_rival_survives),
                "verdict":"IDENTIFIABLE (provisional, for blind test)" if identifiable else "NOT IDENTIFIABLE"},
            "frozen_prediction":{"expected_strata":sorted(stratum_freq[t]),
                "funerary_share_range":[round(max(0.0,fun-0.25),3),round(min(1.0,fun+0.25),3)],
                "min_heldout_texts":3} if identifiable else None})
        if len(cands)>=16: break
    json.dump(cands,open(f"{OUT}/stage43-candidates.json","w",encoding="utf-8"),indent=1,ensure_ascii=False)
    print("candidates",len(cands),"identifiable",sum(1 for c in cands if c["identifiability"]["verdict"].startswith("IDENTIFIABLE")))
    for c in cands: print(c["form"],c["dev_occurrences"],c["route"],c["identifiability"]["verdict"])

# ---------- Stage 4.4 ----------
def stage44():
    cands=json.load(open(f"{OUT}/stage43-candidates.json",encoding="utf-8"))
    dev,held=partition()
    held_by_stratum=collections.defaultdict(list)
    for d in held: held_by_stratum[d["stratum"]].append(d)
    results=[]
    for c in cands:
        if not c["frozen_prediction"]:
            results.append({"form":c["form"],"status":"NOT IDENTIFIABLE at 4.3 - not scored on held-out"}); continue
        per={}
        for stratum,texts in held_by_stratum.items():
            occ=0; texts_with=0; fun_texts=0
            for d in texts:
                toks=tokens_of(d["text"]); n=toks.count(c["form"])
                occ+=n; texts_with+= n>0
            per[stratum]={"held_texts":len(texts),"occurrences":occ,"texts_with_form":texts_with}
        total_texts_with=sum(v["texts_with_form"] for v in per.values())
        fun_occ=per.get("funerary",{}).get("occurrences",0); tot_occ=sum(v["occurrences"] for v in per.values())
        fun_share=(fun_occ/tot_occ) if tot_occ else None
        lo,hi=c["frozen_prediction"]["funerary_share_range"]
        passed=bool(total_texts_with>=c["frozen_prediction"]["min_heldout_texts"] and fun_share is not None and lo<=fun_share<=hi)
        results.append({"form":c["form"],"candidate_reading":c["candidate_reading"],"per_stratum":per,
                        "heldout_funerary_share":fun_share,"predicted_range":[lo,hi],
                        "heldout_result":"PASS" if passed else "FAIL",
                        "score":"PARTIALLY SUPPORTED (held-out leg passed; seal unverifiable by construction - see freeze v2 s.6)" if passed else "UNSUPPORTED on held-out"})
    # anchor controls per stratum: Class E ato, mk, kdi occurrences
    controls={}
    for stratum,texts in held_by_stratum.items():
        cc=collections.Counter()
        for d in texts:
            for t in tokens_of(d["text"]):
                if t in ("ato","mk","kdi","qore","ste"): cc[t]+=1
        controls[stratum]=dict(cc)
    out={"candidates":results,"anchor_controls_heldout":controls,
         "heldout_texts_by_stratum":{k:len(v) for k,v in held_by_stratum.items()}}
    json.dump(out,open(f"{OUT}/stage44-results.json","w",encoding="utf-8"),indent=1,ensure_ascii=False)
    print(json.dumps(out,indent=1,ensure_ascii=False)[:3000])

if mode=="stage42": stage42()
elif mode=="stage43": stage43()
elif mode=="stage44": stage44()
