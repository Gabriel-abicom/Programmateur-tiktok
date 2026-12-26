"""Programmateur TikTok, via le service Upload-Post.

En ligne     : build  pip install -r requirements.txt
               start  gunicorn programmateur_tiktok:app --timeout 600
Variables    : UPLOAD_POST_API_KEY, UPLOAD_POST_PROFILE, MOT_DE_PASSE
"""
import hmac
import os

import requests
from flask import Flask, abort, jsonify, request

CLE = os.environ.get("UPLOAD_POST_API_KEY", "")
PROFIL = os.environ.get("UPLOAD_POST_PROFILE", "")
MOT_DE_PASSE = os.environ.get("MOT_DE_PASSE", "")
API = "https://api.upload-post.com/api"

app = Flask(__name__)


@app.before_request
def proteger():
    # L'appli est en ligne : sans le mot de passe, personne ne peut publier.
    auth = request.authorization
    saisi = (auth.password or "") if auth else ""
    if not MOT_DE_PASSE or not hmac.compare_digest(saisi.encode(), MOT_DE_PASSE.encode()):
        return "Mot de passe requis", 401, {"WWW-Authenticate": 'Basic realm="Programmateur"'}
    if request.method != "GET" and request.headers.get("X-App") != "1":
        abort(403)


def appeler(methode, chemin, **options):
    try:
        r = requests.request(methode, API + chemin, timeout=600,
                             headers={"Authorization": f"Apikey {CLE}"}, **options)
        return jsonify(r.json()), r.status_code
    except (requests.RequestException, ValueError) as e:
        return jsonify(error=f"Le service n'a pas répondu correctement : {e}"), 502


@app.post("/programmer")
def programmer():
    f = request.form
    video = request.files.get("video")
    if not (CLE and PROFIL):
        return jsonify(error="Clé API ou profil manquant (voir en haut du fichier)."), 400
    if not video or not f.get("quand"):
        return jsonify(error="Choisis une vidéo et une heure."), 400
    donnees = {
        "user": PROFIL,
        "platform[]": "tiktok",
        "title": f.get("legende", ""),
        "scheduled_date": f["quand"],
        "timezone": f.get("fuseau", "Europe/Paris"),
        "privacy_level": f.get("visibilite", "PUBLIC_TO_EVERYONE"),
        "is_aigc": "true" if f.get("ia") else "false",
    }
    return appeler("POST", "/upload", data=donnees,
                   files={"video": (video.filename, video.stream, video.mimetype)})


@app.get("/liste")
def liste():
    return appeler("GET", "/uploadposts/schedule", params={"profile_username": PROFIL})


@app.delete("/annuler/<job_id>")
def annuler(job_id):
    if not job_id.isalnum():
        abort(400)
    return appeler("DELETE", f"/uploadposts/schedule/{job_id}")


PAGE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="apple-mobile-web-app-capable" content="yes">
<title>Programmateur TikTok</title>
<style>
:root{color-scheme:light dark;--fond:#eef1f8;--carte:#fff;--encre:#14213d;--trait:#c5cde0;--bleu:#2b50e0}
@media(prefers-color-scheme:dark){:root{--fond:#0f1628;--carte:#18223a;--encre:#e8ecf7;--trait:#35425f;--bleu:#7d98ff}}
body{margin:0;padding:24px 16px;background:var(--fond);color:var(--encre);font:16px/1.5 system-ui,sans-serif}
main{max-width:520px;margin:auto}
h1{font-size:1.8rem;letter-spacing:-.02em}
form,li{background:var(--carte);border:1px solid var(--trait);border-radius:10px;padding:16px}
label{display:block;margin-bottom:14px;font-weight:600}
input,textarea,select{box-sizing:border-box;width:100%;margin-top:4px;padding:10px;font:inherit;
 color:inherit;background:var(--carte);border:1px solid var(--trait);border-radius:6px}
#quand{font-size:1.5rem;border:2px solid var(--bleu)}
input[type=checkbox]{width:auto;margin-right:8px}
button{padding:10px 16px;font:inherit;font-weight:600;border:0;border-radius:6px;background:var(--bleu);color:var(--carte);cursor:pointer}
ul{list-style:none;padding:0}li{margin-bottom:8px;overflow-wrap:anywhere}
#message{min-height:1.5em;font-weight:600}
</style></head><body><main>
<h1>Programmer une vidéo</h1>
<form id="form">
 <label>Vidéo<input type="file" name="video" accept="video/*" required></label>
 <label>Légende et hashtags<textarea name="legende" rows="3" maxlength="2200"></textarea></label>
 <label>Publier le<input type="datetime-local" id="quand" name="quand" required></label>
 <label>Qui peut voir<select name="visibilite">
  <option value="PUBLIC_TO_EVERYONE">Tout le monde</option>
  <option value="MUTUAL_FOLLOW_FRIENDS">Amis</option>
  <option value="SELF_ONLY">Moi uniquement</option></select></label>
 <label><input type="checkbox" name="ia" value="1">Vidéo générée par IA</label>
 <button id="bouton">Programmer</button>
</form>
<p id="message" role="status"></p>
<h2>Vidéos programmées</h2>
<ul id="liste"></ul>
</main>
<script>
const $ = id => document.getElementById(id);
const dire = t => $("message").textContent = t;

async function appel(url, options = {}) {
  const r = await fetch(url, {...options, headers: {"X-App": "1"}});
  const d = await r.json().catch(() => ({}));
  if (!r.ok || d.success === false) throw new Error(d.error || d.message || "Erreur " + r.status);
  return d;
}

async function actualiser() {
  try {
    const d = await appel("/liste");
    const jobs = d.scheduled_posts || [];
    $("liste").replaceChildren(...jobs.map(j => {
      const li = document.createElement("li");
      const brut = j.scheduled_date;
      const date = new Date(/Z|[+-]\\d\\d:\\d\\d$/.test(brut) ? brut : brut + "Z");
      const texte = document.createElement("p");
      texte.textContent = date.toLocaleString("fr-FR") + " : " + (j.title || j.source_filename || "Sans titre");
      const b = document.createElement("button");
      b.textContent = "Annuler";
      b.onclick = async () => {
        b.disabled = true;
        try { await appel("/annuler/" + j.job_id, {method: "DELETE"}); dire("Publication annulée."); }
        catch (e) { dire(e.message); }
        actualiser();
      };
      li.append(texte, b);
      return li;
    }));
    if (!jobs.length) $("liste").textContent = "Rien de programmé pour l'instant.";
  } catch (e) { $("liste").textContent = e.message; }
}

$("form").onsubmit = async e => {
  e.preventDefault();
  if (new Date($("quand").value) <= new Date()) return dire("Choisis une heure à venir.");
  const corps = new FormData(e.target);
  corps.append("fuseau", Intl.DateTimeFormat().resolvedOptions().timeZone);
  $("bouton").disabled = true;
  dire("Envoi en cours, garde la page ouverte…");
  try {
    await appel("/programmer", {method: "POST", body: corps});
    dire("Vidéo programmée.");
    e.target.reset();
    actualiser();
  } catch (err) { dire(err.message); }
  $("bouton").disabled = false;
};
actualiser();
</script></body></html>"""


@app.get("/")
def accueil():
    return PAGE


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)))
