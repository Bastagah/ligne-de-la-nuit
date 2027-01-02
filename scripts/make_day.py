#!/usr/bin/env python3
"""Fabrique le fichier public d'une journée à partir d'un fichier "brut" (réponses en clair).

Usage : python3 scripts/make_day.py brut.json
- Le fichier brut n'est JAMAIS commité (il contient les réponses en clair).
- Écrit data/days/<id>.json et met à jour data/days.json (index, plus récent en premier).

Format du fichier brut :
{
  "id": "2026-11-12", "label": "Nuit du 11 au 12 novembre 2026", "games": 10,
  "matchups": [{"away": "SAS", "home": "CHI"}, ...],
  "riddles": [   # 5, dans l'ordre MVP, Frenchie, Révélation, Rookie, Looser
    {"cat": "MVP de la nuit", "desc": "...",
     "line": [["MIN","34"], ["PTS","32"], ["TIR","13/18"], ...], "result": "Victoire",
     "answer": "Victor Wembanyama", "team": "San Antonio Spurs",
     "accepts": ["wembanyama", "wemby"],          # le nom complet et le nom de famille sont ajoutés d'office
     "hints": ["Pivot · Conférence Ouest", "Victoire 124-119 à Chicago", "1er choix de la draft 2023"],  # exactement 3
     "why": "Pourquoi ce choix, en une ou deux phrases.",
     "profile": "https://www.nba.com/player/1641705/victor-wembanyama"}   # fiche NBA.com, vide si introuvable
  Frenchie uniquement, si Wembanyama a la meilleure ligne des Français : ajouter
     "alien": {"line": [...], "result": "Victoire", "answer": "Victor Wembanyama", "team": "San Antonio Spurs", "accepts": ["wemby"]}
  à la devinette du Frenchie (dont la réponse reste le Français suivant).
  ],
  "notes": ["Source des stats...", "Moyennes : ..."],
  "winners": {"SAS-CHI": "SAS", ...},   # vainqueur de chaque match de la nuit (clé AWAY-HOME), caché dans "results"
  "tonight": {"night": "2026-11-13",   # pronos : matchs de la nuit à venir ; heures de l'Est (ET), le script calcule l'UTC et le verrouillage
              "games": [{"away": "MEM", "home": "WAS", "date_et": "2026-11-12", "et": "19:00"}, ...]}  # heure de l'Est telle qu'affichée
}
"""
import base64, hashlib, json, re, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}
def name_variants(answer):
    """Nom complet, nom sans suffixe (Jr, II...) et nom de famille : jamais le suffixe seul."""
    words = norm(answer).split(" ")
    core = [w for w in words if w not in SUFFIXES] or words
    return {" ".join(words), " ".join(core), core[-1]}

def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"[^a-z ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def h(s: str) -> str:
    return hashlib.sha256(norm(s).encode()).hexdigest()

def hide(obj) -> str:
    raw = base64.b64encode(json.dumps(obj, ensure_ascii=False).encode()).decode()
    return raw[::-1]


CATS = ["mvp", "frenchie", "revelation", "rookie", "looser", "perdant magnifique", "defenseur", "defensif", "clutch", "6e homme", "sixieme homme"]
def check_spoilers(riddles):
    """Le texte d'une devinette (indices, explication ; la description fixe de la catégorie est exclue) ne doit jamais nommer la réponse d'une autre
    devinette du jour, ni parler d'une autre catégorie : sinon il spoile l'autre devinette."""
    errors = []
    for i, r in enumerate(riddles):
        text = " " + norm(" ".join([r.get("why", ""), r.get("result", "")] + list(r["hints"]))) + " "
        own = norm(r["cat"])
        for j, o in enumerate(riddles):
            if j == i:
                continue
            names = name_variants(o["answer"]) | {norm(x) for x in o.get("accepts", [])}
            for w in {x for x in names if len(x) >= 4}:
                if f" {w} " in text:
                    errors.append(f"devinette {i+1} ({r['cat']}) nomme « {o['answer']} », réponse de la devinette {j+1}")
        why = " " + norm(r.get("why", "")) + " "
        for c in CATS:
            if f" {c} " in why and c not in own:
                errors.append(f"devinette {i+1} ({r['cat']}) parle d'une autre catégorie (« {c} »)")
    if errors:
        raise SystemExit("SPOIL – réécris ces textes sans nommer les autres réponses ni les autres catégories :\n- " + "\n- ".join(sorted(set(errors))))


def build_tonight(t):
    """Pronos du soir. Chaque match donne son heure de l'Est telle que l'affiche le calendrier (`date_et` + `et`, ex. "2027-01-01" et "17:00")
    et le script calcule l'heure UTC (heure d'hiver ou d'été gérée automatiquement). Plus de conversion à la main."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    games = []
    for g in t["games"]:
        if "et" in g:
            dt = datetime.fromisoformat(g["date_et"] + "T" + g["et"]).replace(tzinfo=ZoneInfo("America/New_York"))
            start = dt.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            start = g["start"]
        games.append({"away": g["away"], "home": g["home"], "start": start})
    games.sort(key=lambda g: g["start"])
    lock = games[0]["start"]
    paris = datetime.fromisoformat(lock.replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Paris"))
    print(f"Pronos : {len(games)} matchs, verrouillage à {paris:%H:%M} (Paris) = {lock}")
    return {"night": t["night"], "lock": lock, "games": games}

def main(path):
    raw = json.loads(Path(path).read_text())
    assert 3 <= len(raw["riddles"]) <= 5, "il faut 5 devinettes (3 ou 4 pour les anciens jours)"
    out = {k: raw[k] for k in ("id", "label", "games")}
    out["matchups"] = raw.get("matchups", [])   # [{"away": "DET", "home": "WAS"}], sans les scores
    out["notes"] = raw.get("notes", [])
    if raw.get("winners"):
        keys = {m["away"] + "-" + m["home"] for m in out["matchups"]}
        assert set(raw["winners"]) <= keys, "winners : clés AWAY-HOME absentes des matchups"
        assert all(w in k.split("-") for k, w in raw["winners"].items()), "winners : vainqueur hors du match"
        out["results"] = hide(raw["winners"])
    if raw.get("tonight"):
        out["tonight"] = build_tonight(raw["tonight"])
    out["riddles"] = []
    for r in raw["riddles"]:
        assert len(r["hints"]) == 3, "il faut 3 indices par devinette"
        accepts = {norm(a) for a in r.get("accepts", [])}
        accepts.add(norm(r["answer"]))
        accepts |= name_variants(r["answer"])
        alien = None
        if r.get("alien"):
            a = r["alien"]
            acc = {norm(x) for x in a.get("accepts", [])} | name_variants(a["answer"])
            alien = {"line": a["line"], "result": a["result"], "check": sorted(h(x) for x in acc if x),
                     "secret": hide({"answer": a["answer"], "team": a["team"], "accepts": sorted(x for x in acc if x)})}
        out["riddles"].append({
            **({"alien": alien} if alien else {}),
            "cat": r["cat"], "desc": r["desc"], "line": r["line"], "result": r["result"],
            "check": sorted(h(a) for a in accepts if a),
            "secret": hide({"answer": r["answer"], "team": r["team"], "hints": r["hints"], "why": r["why"],
                            "accepts": sorted(a for a in accepts if a),
                            "profile": r.get("profile", "")}),
        })
    check_spoilers(raw["riddles"])
    (ROOT / "data/days" / f"{out['id']}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    idx_path = ROOT / "data/days.json"
    idx = json.loads(idx_path.read_text()) if idx_path.exists() else []
    idx = [d for d in idx if d["id"] != out["id"]] + [{"id": out["id"], "label": out["label"]}]
    idx.sort(key=lambda d: d["id"], reverse=True)
    idx_path.write_text(json.dumps(idx, ensure_ascii=False, indent=1))
    print("ok", out["id"])

if __name__ == "__main__":
    if sys.argv[1] == "--tonight":
        # Matin sans devinettes : python3 scripts/make_day.py --tonight brut_tonight.json data/days/<dernière journée>.json
        day_path = Path(sys.argv[3]); d = json.loads(day_path.read_text())
        d["tonight"] = build_tonight(json.loads(Path(sys.argv[2]).read_text()))
        day_path.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n")
    else:
        main(sys.argv[1])
