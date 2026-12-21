import csv
import io
import json
import os
from pathlib import Path
from urllib.parse import urlencode

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from backend.db import Campaign, IntelligenceReport, Lead, PipelineJob, ScrapeJob, Session, URL as DB_URL
from backend.runner import (
    AI_WORKERS,
    MAX_WORKERS,
    launch_pipeline_job,
    launch_scrape_jobs,
    mark_stale_jobs_failed,
    pause_pipeline_job,
    resume_pipeline_job,
    save_intelligence_report,
    stop_pipeline_job,
)
from backend.services import (
    _normalize_url,
    audit_site,
    build_maps_query,
    enrich_site,
    generate_outreach_email,
    get_model,
)

(BASE_DIR / "data").mkdir(exist_ok=True)
mark_stale_jobs_failed()

app = FastAPI(title="LeadPilot In-house")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

NAV = [
    ("/", "Overview"),
    ("/campaigns", "Campaigns"),
    ("/sources", "Google Maps"),
    ("/leads", "Lead Database"),
    ("/enrichment", "Enrichment"),
    ("/intelligence", "Intelligence"),
    ("/outreach", "Outreach Studio"),
    ("/settings", "Settings"),
]
TITLES = dict(NAV)
VALID_STATUSES = {"NEW", "ANALYZED", "QUALIFIED", "CONTACTED", "WON", "LOST"}
MODE_LABELS = {
    "enrich": "AI Enrichment",
    "intelligence": "AI Audit & Intelligence",
    "outreach": "AI Outreach Drafts",
    "full": "Full AI Pipeline (Enrich + Audit + Outreach)",
}

templates.env.filters["safe_url"] = _normalize_url


def redirect_with(path: str, error: str = "", msg: str = "", **params) -> RedirectResponse:
    query = {k: v for k, v in params.items() if v not in (None, "", 0)}
    if error:
        query["error"] = error
    if msg:
        query["msg"] = msg
    target = f"{path}?{urlencode(query)}" if query else path
    return RedirectResponse(target, status_code=303)


def page(request: Request, name: str, title: str = "", **kw):
    path = request.url.path
    resolved_title = title or TITLES.get(path, "Overview")
    company = (os.getenv("COMPANY_NAME") or "").strip() or "Your Company"
    return templates.TemplateResponse(
        request=request,
        name=name,
        context={
            "nav": NAV,
            "path": path,
            "title": resolved_title,
            "company": company,
            "max_workers": MAX_WORKERS,
            "ai_workers": AI_WORKERS,
            "mode_labels": MODE_LABELS,
            **kw,
        },
    )


def db():
    return Session()


def get_campaigns(s):
    return s.scalars(select(Campaign).order_by(Campaign.id.desc())).all()


def get_leads(s, cid: int | None = None):
    q = select(Lead).options(joinedload(Lead.campaign)).order_by(Lead.id.desc())
    if cid:
        q = q.where(Lead.campaign_id == cid)
    return s.scalars(q).all()


def get_recent_jobs(s, limit: int = 25):
    return s.scalars(
        select(ScrapeJob)
        .options(joinedload(ScrapeJob.campaign))
        .order_by(ScrapeJob.id.desc())
        .limit(limit)
    ).all()


def get_recent_pipelines(s, limit: int = 10):
    return s.scalars(
        select(PipelineJob)
        .options(joinedload(PipelineJob.campaign))
        .order_by(PipelineJob.id.desc())
        .limit(limit)
    ).all()


def get_latest_job_by_campaign(s):
    jobs = s.scalars(select(ScrapeJob).order_by(ScrapeJob.id.desc())).all()
    latest: dict[int, ScrapeJob] = {}
    for j in jobs:
        if j.campaign_id not in latest:
            latest[j.campaign_id] = j
    return latest


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    with db() as s:
        cs = get_campaigns(s)
        ls = get_leads(s)
        jobs = get_recent_jobs(s, limit=10)
        pipes = get_recent_pipelines(s, limit=5)
        active_scrapes = sum(j.status in ("queued", "running") for j in jobs)
        active_pipes = sum(p.status in ("queued", "running") for p in pipes)
        stats = {
            "campaigns": len(cs),
            "leads": len(ls),
            "analysed": sum(bool(x.pain_points) for x in ls),
            "drafts": sum(bool(x.email_body) for x in ls),
        }
        return page(
            request,
            "dashboard.html",
            stats=stats,
            recent=ls[:8],
            campaigns=cs,
            active_jobs=active_scrapes,
            active_pipelines=active_pipes,
        )


@app.get("/api/jobs", response_class=JSONResponse)
def api_jobs():
    with db() as s:
        jobs = get_recent_jobs(s, limit=25)
        payload = [
            {
                "id": j.id,
                "campaign_id": j.campaign_id,
                "campaign_name": j.campaign.name if j.campaign else f"Campaign #{j.campaign_id}",
                "query": j.query,
                "target_count": j.target_count,
                "status": j.status,
                "found_count": j.found_count,
                "saved_count": j.saved_count,
                "skipped_count": j.skipped_count,
                "error": j.error,
                "created_at": j.created_at.strftime("%Y-%m-%d %H:%M:%S") if j.created_at else "",
                "finished_at": j.finished_at.strftime("%Y-%m-%d %H:%M:%S") if j.finished_at else "",
            }
            for j in jobs
        ]
        active = sum(1 for j in payload if j["status"] in ("queued", "running"))
        counts = dict(
            s.execute(select(Lead.campaign_id, func.count(Lead.id)).group_by(Lead.campaign_id)).all()
        )
        return {"jobs": payload, "active_count": active, "campaign_counts": counts, "max_workers": MAX_WORKERS}


def _pipeline_remaining(p: PipelineJob) -> int:
    try:
        all_ids = json.loads(p.lead_ids_json or "[]")
        done_ids = set(json.loads(p.completed_ids_json or "[]"))
        return max(0, len([i for i in all_ids if i not in done_ids]))
    except Exception:
        return max(0, p.total_count - p.done_count)


@app.get("/api/pipeline", response_class=JSONResponse)
def api_pipeline():
    with db() as s:
        pipes = get_recent_pipelines(s, limit=15)
        payload = []
        for p in pipes:
            rem = _pipeline_remaining(p)
            payload.append({
                "id": p.id,
                "campaign_id": p.campaign_id,
                "campaign_name": p.campaign.name if p.campaign else "All campaigns",
                "mode": p.mode,
                "mode_label": MODE_LABELS.get(p.mode, p.mode),
                "status": p.status,
                "total_count": p.total_count,
                "done_count": p.done_count,
                "remaining_count": rem,
                "can_resume": p.status in ("paused", "stopped") and rem > 0,
                "success_count": p.success_count,
                "failed_count": p.failed_count,
                "current_lead": p.current_lead,
                "error": p.error,
                "created_at": p.created_at.strftime("%Y-%m-%d %H:%M:%S") if p.created_at else "",
                "finished_at": p.finished_at.strftime("%Y-%m-%d %H:%M:%S") if p.finished_at else "",
            })
        active = sum(1 for p in payload if p["status"] in ("queued", "running"))
        return {"jobs": payload, "active_count": active}


@app.post("/pipeline/{job_id}/{action}")
def control_pipeline(job_id: int, action: str, redirect_to: str = Form("/leads"), campaign_id: int = Form(0)):
    if redirect_to not in ("/", "/campaigns", "/leads", "/enrichment", "/intelligence", "/outreach"):
        redirect_to = "/leads"
    if action == "pause":
        ok, msg = pause_pipeline_job(job_id)
    elif action in ("resume", "start"):
        ok, msg = resume_pipeline_job(job_id)
    elif action == "stop":
        ok, msg = stop_pipeline_job(job_id)
    else:
        ok, msg = False, "Unknown pipeline action."
    if ok:
        return redirect_with(redirect_to, msg=msg, campaign_id=campaign_id)
    return redirect_with(redirect_to, error=msg, campaign_id=campaign_id)


@app.post("/pipeline/run")
async def run_pipeline(request: Request):
    form = await request.form()
    mode = str(form.get("mode") or "full").strip().lower()
    scope = str(form.get("scope") or "selected").strip().lower()
    redirect_to = str(form.get("redirect_to") or "/leads")
    if redirect_to not in ("/", "/campaigns", "/leads", "/enrichment", "/intelligence", "/outreach"):
        redirect_to = "/leads"

    try:
        campaign_id = int(form.get("campaign_id") or 0)
    except ValueError:
        campaign_id = 0

    if mode not in MODE_LABELS:
        return redirect_with(redirect_to, error="Invalid AI action.", campaign_id=campaign_id)

    if scope == "all":
        with db() as s:
            q = select(Lead.id)
            if campaign_id:
                q = q.where(Lead.campaign_id == campaign_id)
            lead_ids = list(s.scalars(q).all())
    else:
        lead_ids = []
        for raw in form.getlist("lead_ids"):
            try:
                lead_ids.append(int(raw))
            except ValueError:
                continue

    if not lead_ids:
        return redirect_with(
            redirect_to,
            error="Select at least one lead (or click Run All).",
            campaign_id=campaign_id,
        )

    jid, err = launch_pipeline_job(lead_ids, mode=mode, campaign_id=campaign_id or None)
    if err:
        return redirect_with(redirect_to, error=err, campaign_id=campaign_id)

    return redirect_with(
        redirect_to,
        msg=f"Started {MODE_LABELS[mode]} for {len(set(lead_ids))} leads (Job #{jid}). Progress updates live below.",
        campaign_id=campaign_id,
    )


@app.get("/campaigns", response_class=HTMLResponse)
def campaign_page(request: Request):
    with db() as s:
        rows = get_campaigns(s)
        counts = {
            c.id: s.scalar(select(func.count(Lead.id)).where(Lead.campaign_id == c.id)) or 0
            for c in rows
        }
        latest_jobs = get_latest_job_by_campaign(s)
        queries = {c.id: build_maps_query(c.name, c.category, c.location) for c in rows}
        active_count = sum(1 for j in latest_jobs.values() if j.status in ("queued", "running"))
        pipes = get_recent_pipelines(s, limit=5)
        active_pipelines = sum(p.status in ("queued", "running") for p in pipes)
        return page(
            request,
            "campaigns.html",
            campaigns=rows,
            counts=counts,
            latest_jobs=latest_jobs,
            queries=queries,
            active_count=active_count,
            pipelines=pipes,
            active_pipelines=active_pipelines,
        )


@app.post("/campaigns")
def create_campaign(name: str = Form(...), category: str = Form(""), location: str = Form("")):
    name = name.strip()
    category = category.strip()
    location = location.strip()
    if not name:
        return redirect_with("/campaigns", error="Campaign name is required.")
    with db() as s:
        exists = s.scalar(select(Campaign).where(func.lower(Campaign.name) == name.lower()))
        if exists:
            return redirect_with("/campaigns", error=f'Campaign "{name}" already exists.')
        try:
            s.add(Campaign(name=name, category=category, location=location))
            s.commit()
        except IntegrityError:
            s.rollback()
            return redirect_with("/campaigns", error=f'Campaign "{name}" already exists.')
    return redirect_with("/campaigns", msg=f'Campaign "{name}" created.')


@app.post("/campaigns/{cid}/run")
def run_single_campaign(cid: int, target_count: int = Form(20), query: str = Form("")):
    with db() as s:
        camp = s.get(Campaign, cid)
        if not camp:
            return redirect_with("/campaigns", error="Campaign not found.")
        q = query.strip() or build_maps_query(camp.name, camp.category, camp.location)
    launched, skipped = launch_scrape_jobs([(cid, q, target_count)])
    if launched:
        msg = f'Google Maps scrape started for "{camp.name}" (target {min(max(target_count, 1), 100)} leads).'
        return redirect_with("/campaigns", msg=msg)
    return redirect_with("/campaigns", error="; ".join(skipped) or "Could not start campaign.")


@app.post("/campaigns/{cid}/delete")
def delete_campaign(cid: int):
    with db() as s:
        c = s.get(Campaign, cid)
        if not c:
            return redirect_with("/campaigns", error="Campaign not found.")
        name = c.name
        s.delete(c)
        s.commit()
    return redirect_with("/campaigns", msg=f'Campaign "{name}" deleted.')


@app.get("/sources", response_class=HTMLResponse)
def sources(request: Request):
    with db() as s:
        cs = get_campaigns(s)
        jobs = get_recent_jobs(s, limit=25)
        queries = {c.id: build_maps_query(c.name, c.category, c.location) for c in cs}
        counts = {
            c.id: s.scalar(select(func.count(Lead.id)).where(Lead.campaign_id == c.id)) or 0
            for c in cs
        }
        active_count = sum(1 for j in jobs if j.status in ("queued", "running"))
        return page(
            request,
            "sources.html",
            title="Google Maps Scraper",
            campaigns=cs,
            jobs=jobs,
            queries=queries,
            counts=counts,
            active_count=active_count,
            serper_ok=bool((os.getenv("SERPER_API_KEY") or "").strip()),
        )


@app.post("/sources/scrape")
async def scrape_multiple(request: Request):
    form = await request.form()
    raw_ids = form.getlist("campaign_ids")
    redirect_to = str(form.get("redirect_to") or "/sources")
    if redirect_to not in ("/sources", "/campaigns"):
        redirect_to = "/sources"

    try:
        target_count = min(max(int(form.get("target_count") or 20), 1), 100)
    except ValueError:
        target_count = 20

    campaign_ids: list[int] = []
    for raw in raw_ids:
        try:
            cid = int(raw)
            if cid not in campaign_ids:
                campaign_ids.append(cid)
        except ValueError:
            continue

    if not campaign_ids:
        return redirect_with(redirect_to, error="Select at least one campaign to scrape from Google Maps.")

    if not (os.getenv("SERPER_API_KEY") or "").strip():
        return redirect_with(redirect_to, error="SERPER_API_KEY missing in .env. Add it and restart the server.")

    specs: list[tuple[int, str, int]] = []
    with db() as s:
        for cid in campaign_ids:
            camp = s.get(Campaign, cid)
            if not camp:
                continue
            custom_q = str(form.get(f"query_{cid}") or "").strip()
            q = custom_q or build_maps_query(camp.name, camp.category, camp.location)
            specs.append((cid, q, target_count))

    if not specs:
        return redirect_with(redirect_to, error="No valid campaigns found.")

    launched, skipped = launch_scrape_jobs(specs)
    parts = []
    if launched:
        parts.append(
            f"Started {len(launched)} Google Maps campaign scrape{'s' if len(launched) != 1 else ''} "
            f"(up to {MAX_WORKERS} run in parallel)."
        )
    if skipped:
        parts.append("Skipped: " + " | ".join(skipped))

    if launched:
        return redirect_with(redirect_to, msg=" ".join(parts))
    return redirect_with(redirect_to, error=" ".join(parts) or "No jobs started.")


@app.get("/leads", response_class=HTMLResponse)
def lead_page(request: Request, q: str = "", campaign_id: int = 0):
    q = q.strip()
    with db() as s:
        query = select(Lead).options(joinedload(Lead.campaign)).order_by(Lead.id.desc())
        if campaign_id:
            query = query.where(Lead.campaign_id == campaign_id)
        if q:
            like = f"%{q}%"
            query = query.where(
                or_(
                    Lead.business_name.ilike(like),
                    Lead.email.ilike(like),
                    Lead.phone.ilike(like),
                    Lead.website.ilike(like),
                    Lead.address.ilike(like),
                )
            )
        pipes = get_recent_pipelines(s, limit=5)
        active_pipelines = sum(p.status in ("queued", "running") for p in pipes)
        return page(
            request,
            "leads.html",
            leads=s.scalars(query).all(),
            campaigns=get_campaigns(s),
            q=q,
            campaign_id=campaign_id,
            pipelines=pipes,
            active_pipelines=active_pipelines,
        )


@app.post("/leads/{lid}/update")
def update_lead(lid: int, status: str = Form(...), q: str = Form(""), campaign_id: int = Form(0)):
    status = status.strip().upper()
    if status not in VALID_STATUSES:
        return redirect_with("/leads", error="Invalid status value.", q=q, campaign_id=campaign_id)
    with db() as s:
        x = s.get(Lead, lid)
        if x:
            x.status = status
            s.commit()
    return redirect_with("/leads", q=q, campaign_id=campaign_id)


@app.post("/leads/{lid}/delete")
def delete_lead(lid: int, q: str = Form(""), campaign_id: int = Form(0)):
    with db() as s:
        x = s.get(Lead, lid)
        if x:
            s.delete(x)
            s.commit()
    return redirect_with("/leads", msg="Lead deleted.", q=q, campaign_id=campaign_id)


@app.get("/leads/export")
def export_leads(campaign_id: int = 0):
    with db() as s:
        rows = get_leads(s, campaign_id or None)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([
            "business_name", "category", "email", "phone", "website",
            "address", "rating", "reviews", "place_id", "source",
            "status", "score", "subject", "body",
        ])
        for x in rows:
            w.writerow([
                x.business_name, x.category, x.email, x.phone, x.website,
                x.address, x.rating or "", x.reviews or "", x.place_id, x.source,
                x.status, x.score, x.subject, x.email_body,
            ])
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="leadpilot_leads.csv"'},
    )


@app.get("/enrichment", response_class=HTMLResponse)
def enrichment(request: Request, campaign_id: int = 0):
    with db() as s:
        pipes = get_recent_pipelines(s, limit=5)
        active_pipelines = sum(p.status in ("queued", "running") for p in pipes)
        return page(
            request,
            "enrichment.html",
            leads=get_leads(s, campaign_id or None),
            campaigns=get_campaigns(s),
            campaign_id=campaign_id,
            pipelines=pipes,
            active_pipelines=active_pipelines,
        )


@app.post("/enrichment/run")
def run_enrichment(lead_id: int = Form(...), campaign_id: int = Form(0)):
    with db() as s:
        x = s.get(Lead, lead_id)
        if not x:
            return redirect_with("/enrichment", error="Lead not found.", campaign_id=campaign_id)
        if not x.website:
            return redirect_with("/enrichment", error=f'"{x.business_name}" has no website URL.', campaign_id=campaign_id)
        data = enrich_site(x.website, business_name=x.business_name)
        if data.get("error"):
            return redirect_with("/enrichment", error=f'Enrichment failed for "{x.business_name}": {data["error"]}', campaign_id=campaign_id)
        found = []
        if not x.email and data["email"]:
            x.email = data["email"]
            found.append("email")
        if not x.phone and data["phone"]:
            x.phone = data["phone"]
            found.append("phone")
        s.commit()
        name = x.business_name
    if found:
        return redirect_with("/enrichment", msg=f'Enriched "{name}" ({", ".join(found)} added).', campaign_id=campaign_id)
    if data["email"] or data["phone"]:
        return redirect_with("/enrichment", msg=f'No new fields added for "{name}" (existing contacts preserved).', campaign_id=campaign_id)
    return redirect_with("/enrichment", msg=f'No public email or phone found on "{name}".', campaign_id=campaign_id)


def _backfill_reports(s) -> None:
    """Ensure any previously analyzed leads with saved pain_points also appear in intelligence_reports."""
    existing_ids = set(s.scalars(select(IntelligenceReport.lead_id)).all())
    legacy_leads = s.scalars(
        select(Lead).where(Lead.pain_points != "", Lead.pain_points.is_not(None))
    ).all()
    added = False
    for lead in legacy_leads:
        if lead.id in existing_ids:
            continue
        raw = lead.pain_points or ""
        parts = raw.split("AI INSIGHTS", 1)
        pain_part = parts[0].strip()
        insights_part = parts[1].strip() if len(parts) > 1 else ""
        s.add(
            IntelligenceReport(
                lead_id=lead.id,
                score=lead.score or 0,
                checks_json="{}",
                pain_points=pain_part,
                insights=insights_part,
                recommendations=lead.recommendations or "",
                outreach_suggestions="",
                raw_report=raw,
                model_used="",
            )
        )
        added = True
    if added:
        s.commit()


@app.get("/intelligence", response_class=HTMLResponse)
def intelligence(request: Request, campaign_id: int = 0, report: int = 0):
    with db() as s:
        _backfill_reports(s)
        pipes = get_recent_pipelines(s, limit=5)
        active_pipelines = sum(p.status in ("queued", "running") for p in pipes)
        leads = get_leads(s, campaign_id or None)

        rep_q = (
            select(IntelligenceReport)
            .join(Lead, IntelligenceReport.lead_id == Lead.id)
            .options(joinedload(IntelligenceReport.lead).joinedload(Lead.campaign))
            .order_by(IntelligenceReport.score.desc(), IntelligenceReport.updated_at.desc())
        )
        if campaign_id:
            rep_q = rep_q.where(Lead.campaign_id == campaign_id)
        reports = s.scalars(rep_q).all()

        selected_report = None
        selected_checks = {}
        if report:
            selected_report = next((r for r in reports if r.lead_id == report), None)
            if not selected_report:
                selected_report = s.scalar(
                    select(IntelligenceReport)
                    .options(joinedload(IntelligenceReport.lead).joinedload(Lead.campaign))
                    .where(IntelligenceReport.lead_id == report)
                )
        elif reports:
            selected_report = reports[0]

        if selected_report:
            try:
                selected_checks = json.loads(selected_report.checks_json or "{}")
            except Exception:
                selected_checks = {}

        return page(
            request,
            "intelligence.html",
            leads=leads,
            reports=reports,
            selected_report=selected_report,
            selected_checks=selected_checks,
            campaigns=get_campaigns(s),
            campaign_id=campaign_id,
            pipelines=pipes,
            active_pipelines=active_pipelines,
        )


@app.post("/intelligence/run")
def run_intelligence(lead_id: int = Form(...), campaign_id: int = Form(0)):
    with db() as s:
        x = s.get(Lead, lead_id)
        if not x:
            return redirect_with("/intelligence", error="Lead not found.", campaign_id=campaign_id)
        audit = audit_site(x.website, business_name=x.business_name, category=x.category)
        x.pain_points = audit["report"]
        if not audit["ok"]:
            s.commit()
            return redirect_with("/intelligence", error=f'Audit failed for "{x.business_name}": {audit["report"]}', campaign_id=campaign_id)

        if audit.get("recommendations"):
            x.recommendations = audit["recommendations"]

        contact_bonus = (10 if x.email else 0) + (5 if x.phone else 0)
        x.score = min(100, audit["score_base"] + contact_bonus)
        if x.status == "NEW":
            x.status = "ANALYZED"
        save_intelligence_report(s, x.id, audit, x.score)
        s.commit()
        name = x.business_name
        lid = x.id
        ai_err = audit.get("ai_error") or ""

    if ai_err:
        return redirect_with("/intelligence", msg=f'Website audit saved for "{name}", but AI note: {ai_err}', campaign_id=campaign_id, report=lid)
    return redirect_with("/intelligence", msg=f'Full AI report saved for "{name}".', campaign_id=campaign_id, report=lid)


@app.get("/outreach", response_class=HTMLResponse)
def outreach(request: Request, campaign_id: int = 0):
    with db() as s:
        pipes = get_recent_pipelines(s, limit=5)
        active_pipelines = sum(p.status in ("queued", "running") for p in pipes)
        return page(
            request,
            "outreach.html",
            leads=get_leads(s, campaign_id or None),
            campaigns=get_campaigns(s),
            campaign_id=campaign_id,
            pipelines=pipes,
            active_pipelines=active_pipelines,
        )


@app.post("/outreach/generate")
def generate_outreach(lead_id: int = Form(...), campaign_id: int = Form(0)):
    with db() as s:
        x = s.get(Lead, lead_id)
        if not x:
            return redirect_with("/outreach", error="Lead not found.", campaign_id=campaign_id)
        ok, subj_or_err, body = generate_outreach_email(
            business_name=x.business_name,
            category=x.category,
            website=x.website,
            pain_points=x.pain_points,
            recommendations=x.recommendations,
        )
        if not ok:
            return redirect_with("/outreach", error=subj_or_err, campaign_id=campaign_id)
        x.subject = subj_or_err
        x.email_body = body
        name = x.business_name
        s.commit()
    return redirect_with("/outreach", msg=f'Draft generated for "{name}".', campaign_id=campaign_id)


@app.get("/outreach/export")
def export_outreach(campaign_id: int = 0):
    with db() as s:
        rows = [x for x in get_leads(s, campaign_id or None) if x.email_body]
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["receiverid", "subject", "body"])
        for x in rows:
            w.writerow([x.email, x.subject, x.email_body])
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="leadpilot_outreach.csv"'},
    )


@app.get("/settings", response_class=HTMLResponse)
def settings(request: Request):
    db_ok = False
    db_error = ""
    try:
        with db() as s:
            s.execute(text("SELECT 1"))
        db_ok = True
    except Exception as e:
        db_error = str(e)
    return page(
        request,
        "settings.html",
        db_url=DB_URL,
        db_ok=db_ok,
        db_error=db_error,
        groq=bool((os.getenv("GROQ_API_KEY") or "").strip()),
        serper=bool((os.getenv("SERPER_API_KEY") or "").strip()),
        model=get_model(),
    )
