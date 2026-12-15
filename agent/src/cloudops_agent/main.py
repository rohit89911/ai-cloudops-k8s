"""HTTP API: Alertmanager webhook, incident list, approve/reject, health and metrics."""

from __future__ import annotations

import hmac
import logging

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Response
from fastapi.responses import HTMLResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from . import __version__
from .collectors import KubeReader, LokiClient, PrometheusClient
from .config import Settings
from .llm import OllamaAnalyzer
from .models import AlertmanagerPayload, Incident
from .notify import Notifier
from .remediation import KubeExecutor
from .service import IncidentService

logging.basicConfig(level=logging.INFO)

DASHBOARD = """<!doctype html><meta charset=utf-8><title>CloudOps agent</title>
<style>body{font:14px system-ui;margin:2rem;max-width:60rem}td,th{padding:.3rem .6rem;
border-bottom:1px solid #ddd;text-align:left}button{margin-right:.3rem}</style>
<h2>CloudOps agent incidents</h2><table id=t></table>
<script>
async function load(){const r=await fetch('incidents');const d=await r.json();
document.getElementById('t').innerHTML='<tr><th>id<th>alert<th>workload<th>status<th>cause<th>'+
d.map(i=>`<tr><td>${i.id}<td>${i.alertname}<td>${i.namespace}/${i.pod}<td>${i.status}`+
`<td>${i.analysis?i.analysis.root_cause:''}<td>`+(i.status=='awaiting_approval'?
`<button onclick="act('${i.id}','approve')">approve</button>`+
`<button onclick="act('${i.id}','reject')">reject</button>`:'')).join('')}
async function act(id,a){const k=prompt('Approver token');if(!k)return;
await fetch(`incidents/${id}/${a}`,{method:'POST',headers:{'X-Approver-Token':k}});load()}
load();setInterval(load,5000)
</script>"""


def build_service(settings: Settings) -> IncidentService:
    analyzer = (
        OllamaAnalyzer(settings.ollama_url, settings.ollama_model, settings.llm_timeout_s)
        if settings.ollama_url
        else None
    )
    return IncidentService(
        settings=settings,
        reader=KubeReader(),
        executor=KubeExecutor(),
        notifier=Notifier(settings.notify_webhook_url),
        analyzer=analyzer,
        prom=PrometheusClient(settings.prometheus_url) if settings.prometheus_url else None,
        loki=LokiClient(settings.loki_url) if settings.loki_url else None,
    )


def create_app(service: IncidentService | None = None) -> FastAPI:
    svc = service or build_service(Settings.from_env())
    app = FastAPI(title="cloudops-agent", version=__version__)

    def approver(x_approver_token: str | None = Header(default=None)) -> str:
        expected = svc.settings.approver_token
        if not expected:
            raise HTTPException(403, "approvals are disabled: APPROVER_TOKEN is not set")
        if not x_approver_token or not hmac.compare_digest(x_approver_token, expected):
            raise HTTPException(401, "invalid approver token")
        return "token-holder"

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/", response_class=HTMLResponse)
    def dashboard() -> str:
        return DASHBOARD

    @app.post("/webhook/alertmanager", status_code=202)
    def alertmanager(payload: AlertmanagerPayload, tasks: BackgroundTasks) -> dict[str, int]:
        for alert in payload.alerts:
            tasks.add_task(svc.handle_alert, alert)
        return {"accepted": len(payload.alerts)}

    @app.get("/incidents")
    def incidents() -> list[Incident]:
        return svc.list()

    @app.get("/incidents/{incident_id}")
    def incident(incident_id: str) -> Incident:
        inc = svc.get(incident_id)
        if inc is None:
            raise HTTPException(404, "unknown incident")
        return inc

    @app.post("/incidents/{incident_id}/approve")
    def approve(incident_id: str, who: str = Depends(approver)) -> Incident:
        try:
            return svc.approve(incident_id, who)
        except KeyError:
            raise HTTPException(404, "unknown incident") from None
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None

    @app.post("/incidents/{incident_id}/reject")
    def reject(incident_id: str, who: str = Depends(approver)) -> Incident:
        try:
            return svc.reject(incident_id, who)
        except KeyError:
            raise HTTPException(404, "unknown incident") from None
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None

    return app
