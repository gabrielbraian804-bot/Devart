"""
ClipFy Back-end v2 — usuarios, creditos, link por URL e titulos com GPT.
"""
import os, re, uuid, json, sqlite3, shutil, subprocess
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Literal

from fastapi import FastAPI, UploadFile, BackgroundTasks, HTTPException, Depends
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from passlib.context import CryptContext
import jwt
from faster_whisper import WhisperModel

# ----------------- Config -----------------
SECRET_KEY = os.getenv("SECRET_KEY", "troque-esta-chave-em-producao")
ALGO = "HS256"
TOKEN_EXPIRE_H = 72
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
PLAN_CREDITS = {"free": 60, "creator": 600, "infinite": None}  # minutos/mes; None = infinito

UPLOAD_DIR = Path("storage/uploads"); CLIP_DIR = Path("storage/clips")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True); CLIP_DIR.mkdir(parents=True, exist_ok=True)
DB = Path("storage/clipfy.db")

app = FastAPI(title="ClipFy API", version="0.2")
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")
device = "cuda" if os.getenv("USE_GPU", "0") == "1" else "cpu"
model = WhisperModel(WHISPER_MODEL, device=device, compute_type="float16" if device == "cuda" else "int8")
jobs: dict = {}

# ----------------- Banco (SQLite) -----------------
def db():
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row; return con

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id TEXT PRIMARY KEY, email TEXT UNIQUE, name TEXT,
      pass_hash TEXT, plan TEXT DEFAULT 'free',
      credits_reset TEXT, created TEXT);
    CREATE TABLE IF NOT EXISTS jobs(
      id TEXT PRIMARY KEY, user_id TEXT, status TEXT, progress TEXT,
      credits_used REAL DEFAULT 0, created TEXT);
    """)
    con.commit(); con.close()
init_db()

# ----------------- Auth -----------------
def hash_pw(p): return pwd_ctx.hash(p)
def create_token(uid: str) -> str:
    return jwt.encode({"sub": uid, "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRE_H)},
                      SECRET_KEY, algorithm=ALGO)

def get_user(token: str = Depends(oauth2)) -> dict:
    try:
        uid = jwt.decode(token, SECRET_KEY, algorithms=[ALGO])["sub"]
    except jwt.PyJWTError:
        raise HTTPException(401, "Token inválido ou expirado.")
    con = db(); row = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone(); con.close()
    if not row: raise HTTPException(401, "Usuário não encontrado.")
    return dict(row)

def credits_used_this_month(user_id: str) -> float:
    con = db()
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    r = con.execute("""SELECT COALESCE(SUM(credits_used),0) s FROM jobs
                       WHERE user_id=? AND created LIKE ?""",
                    (user_id, month + "%")).fetchone()
    con.close(); return r["s"]

def consume_credits(user: dict, minutes: float):
    limit = PLAN_CREDITS.get(user["plan"], 60)
    if limit is None:  # plano infinito
        return
    used = credits_used_this_month(user["id"])
    if used + minutes > limit:
        raise HTTPException(402, f"Créditos insuficientes: você usou {used:.0f}/{limit} min este mês. Faça upgrade!")

# ----------------- IA -----------------
HYPE_WORDS = {"insano","louco","impossivel","nao acredito","meu deus","clutch","pentakill","gg","deu ruim","rage","gargalhada","morri","ganhamos","virada"}

def extract_audio(video: Path, out_wav: Path):
    subprocess.run(["ffmpeg","-y","-i",str(video),"-vn","-ac","1","-ar","16000",str(out_wav)],
                   check=True, capture_output=True)

def transcribe(wav_path: Path) -> List[dict]:
    segments, _ = model.transcribe(str(wav_path), word_timestamps=True, language="pt")
    return [{"start": s.start, "end": s.end, "text": s.text.strip(),
             "words": [{"w": w.word, "t": w.start, "p": w.probability} for w in (s.words or [])]}
            for s in segments]

def viral_score(seg) -> float:
    text = seg["text"].lower(); words = re.findall(r"\w+", text)
    score = 2.5 * sum(1 for w in words if w in HYPE_WORDS)
    score += min(len(words) / 8, 1.5)
    if any(w.get("p") and w["p"] > .95 for w in seg.get("words", [])): score += .5
    dur = seg["end"] - seg["start"]
    if 10 <= dur <= 60: score += 1.0
    return max(score, 0.0)

def find_highlights(segments, max_clips=4):
    windows = []
    for i, s in enumerate(segments):
        j = i
        while j < len(segments) and segments[j]["end"] - s["start"] < 45: j += 1
        win = segments[i:j]
        total = sum(viral_score(x) for x in win)
        windows.append({"start": s["start"], "end": win[-1]["end"], "score": total,
                        "text": " ".join(x["text"] for x in win)})
    windows.sort(key=lambda w: -w["score"])
    chosen = []
    for w in windows:
        if w["score"] < 2.0: continue
        if all(abs(w["start"] - c["start"]) > 60 for c in chosen):
            chosen.append({"start": max(0, w["start"] - 2), "end": w["end"] + 2,
                           "score": round(w["score"], 2), "transcript": w["text"][:400]})
        if len(chosen) >= max_clips: break
    return sorted(chosen, key=lambda c: c["score"], reverse=True)

def gpt_titles(clips: List[dict]) -> List[dict]:
    """Gera titulos virais com GPT; cai de volta para o trecho da transcricao."""
    if not OPENAI_API_KEY:
        for c in clips: c["title"] = c["transcript"][:60].strip().title()
        return clips
    try:
        from openai import OpenAI
        client = OpenAI(api_key=OPENAI_API_KEY)
        payload = [{"start": c["start"], "transcript": c["transcript"]} for c in clips]
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "system", "content":
                "Voce cria titulos curtos e chamativos (max 8 palavras) para clipes de live, em pt-BR, estilo TikTok. Responda APENAS um JSON array de strings, na ordem enviada."},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}])
        titles = json.loads(resp.choices[0].message.content)
        for c, t in zip(clips, titles): c["title"] = t
    except Exception:
        for c in clips: c["title"] = c["transcript"][:60].strip().title()
    return clips

def cut_clip(video: Path, clip: dict, job_id: str) -> str:
    fname = f"{job_id}_{int(clip['start'])}s.mp4"; out = CLIP_DIR / fname
    subprocess.run(["ffmpeg","-y","-ss",f"{clip['start']:.2f}","-to",f"{clip['end']:.2f}",
                    "-i",str(video),"-c","copy","-avoid_negative_ts","make_zero",str(out)],
                   check=True, capture_output=True)
    return fname

def download_url(url: str, dest: Path):
    subprocess.run(["yt-dlp","-f","best[height<=1080]/best","-o",str(dest),url],
                   check=True, capture_output=True)

# ----------------- Processamento -----------------
def process_job(job_id: str, video: Path, minutes: float):
    def setp(status, progress):
        jobs[job_id].update(status=status, progress=progress)
        con = db(); con.execute("UPDATE jobs SET status=?, progress=? WHERE id=?",
                                (status, progress, job_id)); con.commit(); con.close()
    try:
        setp("processing", "Extraindo áudio…")
        wav = video.with_suffix(".wav"); extract_audio(video, wav)
        setp("processing", "Transcrevendo com Whisper…")
        segments = transcribe(wav)
        setp("processing", "Detectando highlights…")
        clips = gpt_titles(find_highlights(segments))
        setp("processing", "Cortando clipes…")
        for c in clips: c["file"] = cut_clip(video, c, job_id)
        setp("done", "✅ Concluído")
        con = db(); con.execute("UPDATE jobs SET credits_used=? WHERE id=?", (minutes, job_id))
        con.commit(); con.close()
        jobs[job_id]["clips"] = clips
    except Exception as e:
        setp("error", str(e))
    finally:
        wav.unlink(missing_ok=True)

def video_minutes(p: Path) -> float:
    r = subprocess.run(["ffprobe","-v","quiet","-show_entries","format=duration",
                        "-of","csv=p=0",str(p)], capture_output=True, text=True)
    try: return float(r.stdout.strip()) / 60
    except ValueError: return 1.0

# ----------------- Schemas -----------------
class RegisterIn(BaseModel):
    email: EmailStr; name: str; password: str
class ClipOut(BaseModel):
    title: str; start: float; end: float; score: float; file: Optional[str] = None
class JobOut(BaseModel):
    job_id: str; status: str; progress: str; credits_used_this_month: float; credits_limit: Optional[float]; clips: List[ClipOut] = []
class URLIn(BaseModel):
    url: str  # YouTube, Twitch (VOD), Kick...

# ----------------- Endpoints -----------------
@app.post("/auth/register")
def register(data: RegisterIn):
    uid = uuid.uuid4().hex[:12]
    try:
        con = db()
        con.execute("INSERT INTO users VALUES(?,?,?,?,?,?,?)",
                    (uid, data.email, data.name, hash_pw(data.password), "free",
                     datetime.now(timezone.utc).isoformat(), datetime.now(timezone.utc).isoformat()))
        con.commit(); con.close()
    except sqlite3.IntegrityError:
        raise HTTPException(409, "E-mail já cadastrado.")
    return {"access_token": create_token(uid), "token_type": "bearer", "plan": "free"}

@app.post("/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends()):
    con = db()
    u = con.execute("SELECT * FROM users WHERE email=?", (form.username,)).fetchone(); con.close()
    if not u or not pwd_ctx.verify(form.password, u["pass_hash"]):
        raise HTTPException(401, "E-mail ou senha incorretos.")
    return {"access_token": create_token(u["id"]), "token_type": "bearer", "plan": u["plan"]}

@app.get("/me")
def me(user=Depends(get_user)):
    limit = PLAN_CREDITS[user["plan"]]
    return {"email": user["email"], "plan": user["plan"],
            "credits_used": credits_used_this_month(user["id"]), "credits_limit": limit}

@app.post("/plan/{plan}")
def upgrade(plan: Literal["free","creator","infinite"], user=Depends(get_user)):
    """Em producao, exigir webhook de pagamento (Stripe/Gerencianet) aqui."""
    con = db(); con.execute("UPDATE users SET plan=? WHERE id=?", (plan, user["id"]))
    con.commit(); con.close()
    return {"plan": plan}

def start_job(background: BackgroundTasks, user: dict, video: Path) -> JobOut:
    minutes = video_minutes(video)
    consume_credits(user, minutes)
    job_id = uuid.uuid4().hex[:12]
    con = db()
    con.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?)",
                (job_id, user["id"], "processing", "Na fila…", 0, datetime.now(timezone.utc).isoformat()))
    con.commit(); con.close()
    jobs[job_id] = {"job_id": job_id, "status": "processing", "progress": "Na fila…", "clips": []}
    background.add_task(process_job, job_id, video, minutes)
    return job_out(job_id, user)

def job_out(job_id: str, user: dict) -> JobOut:
    j = jobs.get(job_id, {})
    return JobOut(job_id=job_id, status=j.get("status","processing"), progress=j.get("progress",""),
                  credits_used_this_month=credits_used_this_month(user["id"]),
                  credits_limit=PLAN_CREDITS[user["plan"]], clips=j.get("clips", []))

@app.post("/jobs/upload", response_model=JobOut)
async def upload(background: BackgroundTasks, file: UploadFile, user=Depends(get_user)):
    if not file.filename.lower().endswith((".mp4",".mkv",".mov",".webm")):
        raise HTTPException(415, "Formato não suportado.")
    dest = UPLOAD_DIR / f"{uuid.uuid4().hex[:8]}_{file.filename}"
    with dest.open("wb") as f: shutil.copyfileobj(file.file, f)
    return start_job(background, user, dest)

@app.post("/jobs/url", response_model=JobOut)
def from_url(background: BackgroundTasks, data: URLIn, user=Depends(get_user)):
    if not re.match(r"^https?://(www\.)?(youtube\.com|youtu\.be|twitch\.tv|kick\.com)", data.url):
        raise HTTPException(400, "Use um link de YouTube, Twitch (VOD) ou Kick.")
    dest = UPLOAD_DIR / f"{uuid.uuid4().hex[:8]}.mp4"
    download_url(data.url, dest)
    return start_job(background, user, dest)

@app.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, user=Depends(get_user)):
    if job_id not in jobs: raise HTTPException(404, "Job não encontrado.")
    return job_out(job_id, user)

@app.get("/clips/{filename}")
def download_clip(filename: str, _user=Depends(get_user)):
    path = CLIP_DIR / Path(filename).name
    if not path.exists(): raise HTTPException(404, "Clipe não encontrado.")
    return FileResponse(path, media_type="video/mp4", filename=filename)

@app.get("/health")
def health(): return {"ok": True, "device": device}
