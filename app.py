"""The dashboard. Each page is one short function. Templates only display values."""
import os
import threading
import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import views
from auditor import storage
from auditor.coaching import summaries
from auditor.config import ROOT, Config
from auditor.loader import LoadError, UnknownSpeakers, decode, load_bytes
from auditor.pipeline import audit_call, connect
from auditor.privacy import mask_result
from auditor.score import review_order
from evaluation.report import accuracy_pages

PUBLIC_MODE = os.environ.get("PUBLIC_MODE", "0") == "1" or "VERCEL" in os.environ
MAX_UPLOAD = 1_000_000  # bytes
MAX_CALLS = 20          # calls in one live check
STATUSES = ["PASS", "PARTIAL", "FAIL", "NOT_APPLICABLE"]

app = FastAPI(title="Call Quality Auditor", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")
templates.env.globals.update(signal=views.signal, strip_of=views.strip, problems_of=views.problems_of, slug=lambda r: slug(r), WORDS=views.WORDS,
                             version=views.asset_version())
jobs = {}                      # live checks in this process: job id -> progress
model_lock = threading.Lock()  # one live check at a time, because the laptop runs one model


@app.middleware("http")
async def own_scripts_only(request: Request, call_next):
    """Only our own script files may run. Code hidden inside a transcript never can."""
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; base-uri 'self'"
    return response


def page(request, template, status_code=200, **values):
    values.update(public=PUBLIC_MODE, active=template)
    if template == "check":
        values["items"] = Config().items
    return templates.TemplateResponse(request, f"{template}.html", values, status_code=status_code)


def slug(result):
    return storage.file_name(result.call.call_id).removesuffix(".json")


def get_results():
    """Published results plus, in the full version, everything checked on this computer."""
    found = {r.call.call_id: r for r in storage.load_all(storage.PUBLIC)}
    if not PUBLIC_MODE:
        found.update({r.call.call_id: r for r in storage.load_all(storage.LOCAL)})
    return [mask_result(r) for r in found.values()]


def full_version_only():
    if PUBLIC_MODE:
        raise HTTPException(403, "This public page is for viewing only. Run the project with Docker to do this.")


@app.exception_handler(HTTPException)
def show_error(request: Request, error: HTTPException):
    return page(request, "error", error.status_code, message=error.detail)


@app.get("/")
def home(request: Request, risk: str = "", item: str = "", agent: str = "", language: str = ""):
    config, results = Config(), get_results()
    chosen = [r for r in results
              if (not risk or r.risk == risk) and (not agent or r.call.agent_id == agent)
              and (not language or r.call.language == language)
              and (not item or any(i.item_id == item and i.status in ("FAIL", "PARTIAL", "UNSURE") for i in r.items))]
    chosen.sort(key=lambda r: review_order(r, config))
    return page(request, "home", stats=views.overview(results), rows=[(slug(r), r) for r in chosen], total=len(results),
                items=config.items, agents=sorted({r.call.agent_id for r in results if r.call.agent_id}),
                languages=sorted({r.call.language for r in results}),
                chosen={"risk": risk, "item": item, "agent": agent, "language": language},
                newest=max((r.audited_at for r in results), default="")[:10],
                models=", ".join(sorted({r.model for r in results})))


@app.get("/calls/{name}")
def call_details(request: Request, name: str):
    result = next((r for r in get_results() if slug(r) == name), None)
    if not result:
        raise HTTPException(404, "That call was not found.")
    decisions = {} if PUBLIC_MODE else storage.read_decisions().get(result.call.call_id, {})
    return page(request, "call", r=result, name=name, decisions=decisions, statuses=STATUSES,
                critical={i["id"] for i in Config().items if i["critical"]})


@app.post("/calls/{name}/decision")
def decide(name: str, item_id: str = Form(), status: str = Form(), note: str = Form("", max_length=1000)):
    full_version_only()
    result = next((r for r in get_results() if slug(r) == name), None)
    if not result or item_id not in {i.item_id for i in result.items} or status not in STATUSES + ["AGREE"]:
        raise HTTPException(400, "That decision could not be saved.")
    storage.save_decision(result.call.call_id, item_id, status, note.strip())
    return RedirectResponse(f"/calls/{name}#item-{item_id}", status_code=303)


@app.get("/search.json")
def search_index():
    """What the search box (Ctrl+K) looks through."""
    return [{"id": r.call.call_id, "link": f"/calls/{slug(r)}", "risk": r.risk, "reason": r.main_reason,
             "agent": r.call.agent_id or "", "language": r.call.language} for r in get_results()]


@app.get("/problems")
def problems(request: Request):
    results = get_results()
    return page(request, "problems", rows=views.insights(results, Config(), slug), total=len(results))


@app.get("/agents")
def agents(request: Request):
    results, config = get_results(), Config()
    return page(request, "agents", items=config.items, heat=views.heatmap(results, config), rows=[
        {**row, "problems": [{**p, "examples": [(slug(r), r, i) for r, i in p["examples"]]} for p in row["problems"]]}
        for row in summaries(results, config)])


@app.get("/accuracy")
def accuracy(request: Request):
    return page(request, "accuracy", reports=accuracy_pages(), names={i["id"]: i["name"] for i in Config().items})


@app.get("/check")
def check_form(request: Request):
    return page(request, "check", error="", names=[], text="", filename="")


@app.post("/check")
async def check_start(request: Request, file: UploadFile | None = File(None), text: str = Form(""),
                      filename: str = Form(""), agent_name: str = Form(""), customer_name: str = Form("")):
    full_version_only()
    raw = await file.read(MAX_UPLOAD + 1) if file and file.filename else text.encode("utf-8")
    filename = file.filename if file and file.filename else filename
    speaker_map = {name: role for name, role in ((agent_name, "agent"), (customer_name, "customer")) if name}
    try:
        if len(raw) > MAX_UPLOAD:
            raise LoadError("The file is larger than 1 MB. Please upload a smaller one.")
        calls, errors = load_bytes(raw, filename, speaker_map)
        if not calls:
            raise LoadError(" ".join(errors))
        if len(calls) > MAX_CALLS:
            raise LoadError(f"This page checks up to {MAX_CALLS} calls at once. Use the command line for more.")
    except UnknownSpeakers as error:  # ask the person, never guess
        return page(request, "check", 400, error=str(error), names=error.names, text=decode(raw), filename=filename)
    except LoadError as error:
        return page(request, "check", 400, error=str(error), names=[], text=text, filename="")
    job_id = uuid.uuid4().hex
    jobs[job_id] = {"total": len(calls), "done": [], "errors": errors, "finished": False, "started": time.time(),
                    "calls": calls, "results": [], "client": None}
    threading.Thread(target=run_job, args=(jobs[job_id], calls), daemon=True).start()
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


def run_job(job, calls):
    """Runs in the background. Never uses saved model answers: a live check is always live."""
    try:
        with model_lock:
            config = Config()
            client, problem = connect(config, use_cache=False)
            if problem:
                job["errors"].append(problem + " Only the code checks ran, so most items need a person.")
            job["client"] = client  # the page shows how many questions it has really answered
            for call in calls:
                result = audit_call(call, config, client)
                job["results"].append(result)
                storage.save(result)
                job["errors"] += result.errors
                job["done"].append((slug(result), call.call_id, result.risk))
    except Exception as error:  # show the problem on the page instead of refreshing forever
        job["errors"].append(f"The check stopped: {error}")
    job["finished"] = True


@app.get("/jobs/{job_id}")
def job_progress(request: Request, job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "That check was not found. It may have ended when the program restarted.")
    job = jobs[job_id]
    return page(request, "job", job=job, answers=job["client"].calls if job["client"] else 0,
                seconds=int(time.time() - jobs[job_id]["started"]))
