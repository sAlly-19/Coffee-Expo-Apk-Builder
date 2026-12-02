from __future__ import annotations

import json
import platform
from collections import Counter
from pathlib import Path
from typing import Any

from coffe_expo_apk_builder import __version__
from coffe_expo_apk_builder.domain.models import EnvironmentReport, utc_now
from coffe_expo_apk_builder.infrastructure.logging_setup import sanitize


def _read_recent_events(log_file: Path, limit: int = 80) -> list[dict[str, Any]]:
    if not log_file.is_file():
        return []
    try:
        lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    events: list[dict[str, Any]] = []
    for raw in lines[-limit:]:
        raw = raw.strip()
        if not raw:
            continue
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if isinstance(item, dict):
            item["event"] = sanitize(str(item.get("event", "")))
            if "exception" in item:
                item["exception"] = sanitize(str(item["exception"]))
            events.append(item)
    return events


def _summarize_timeline(events: list[dict[str, Any]]) -> dict[str, Any]:
    error_levels = {"ERROR", "CRITICAL"}
    first_error_idx = next((idx for idx, item in enumerate(events) if item.get("level") in error_levels), None)
    preceding = events[max(0, first_error_idx - 5):first_error_idx] if first_error_idx is not None else []
    first_error = events[first_error_idx] if first_error_idx is not None else None
    recurring = Counter(
        str(item.get("event", ""))
        for item in events
        if item.get("level") in error_levels or item.get("status") == "failed"
    )
    affected_modules = sorted({
        str(item.get("module", ""))
        for item in events
        if item.get("level") in error_levels and item.get("module")
    })
    return {
        "first_relevant_error": first_error,
        "events_before_first_error": preceding,
        "recurring_errors": [{"event": msg, "count": count} for msg, count in recurring.most_common(10)],
        "affected_modules": affected_modules,
    }


def build_diagnostic_payload(
    *,
    project_name: str,
    report: EnvironmentReport | None,
    recent_runs: list[dict[str, Any]],
    log_directory: Path,
    preferences_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble a sanitized diagnostic report payload separating observed facts from hypotheses."""
    events = _read_recent_events(log_directory / "application.jsonl")
    timeline_summary = _summarize_timeline(events)
    provision_logs = sorted(log_directory.glob("provision-*.log")) if log_directory.is_dir() else []
    latest_provision_log = sanitize(str(provision_logs[-1])) if provision_logs else ""

    observed_checks = [
        {
            "name": check.label,
            "status": check.status.value,
            "version": check.version,
            "source": sanitize(check.source),
            "detail": sanitize(check.detail),
            "required": check.required,
        }
        for check in (report.checks if report else ())
    ]
    observed_blockers = [sanitize(b) for b in (report.blockers if report else ())]

    possible_hypotheses: list[str] = []
    if report:
        for check in report.checks:
            if check.required and not check.is_ready:
                possible_hypotheses.append(
                    f"Requisito '{check.label}' com estado '{check.status.value}' pode impedir o build."
                )
        for vol, free_bytes in report.disk_free.items():
            if free_bytes < 10 * 1024**3:
                possible_hypotheses.append(
                    f"Espaço livre reduzido no volume {vol} ({free_bytes / (1024**3):.1f} GB) pode causar falha de empacotamento."
                )

    return {
        "application": "Coffe Expo Apk Builder",
        "vendor": "Café - Sistemas & Softwares",
        "version": __version__,
        "generated_at": utc_now(),
        "platform": platform.platform(),
        "project_name": sanitize(project_name) if project_name else "",
        "expo_version": report.expo_version if report else "",
        "preferences": {
            "theme": (preferences_summary or {}).get("theme", "dark"),
            "architecture": (preferences_summary or {}).get("architecture", "arm64-v8a"),
            "reduced_motion": bool((preferences_summary or {}).get("reduced_motion", False)),
            "memory_mode": (preferences_summary or {}).get("memory_mode", "auto"),
        },
        "observed_facts": {
            "checks": observed_checks,
            "blockers": observed_blockers,
            "latest_provision_log": latest_provision_log,
            "free_space_bytes": report.disk_free if report else {},
            "recent_attempts": [
                {
                    "attempt_id": item.get("attempt_id"),
                    "project": sanitize(str(item.get("project_name", ""))),
                    "status": item.get("status"),
                    "architecture": item.get("architecture"),
                    "simulated": bool(item.get("simulated")),
                    "started_at": item.get("started_at"),
                    "exit_code": item.get("exit_code"),
                    "error": sanitize(str(item.get("error_summary", ""))),
                }
                for item in recent_runs[:20]
            ],
        },
        "analysis": {
            "possible_causes": possible_hypotheses,
            "error_summary": timeline_summary,
        },
        "timeline": events[-50:],
    }


def format_diagnostic_text(payload: dict[str, Any]) -> str:
    """Render a concise human-readable diagnostic summary alongside the structured JSON."""
    lines = [
        "COFFE EXPO APK BUILDER - RELATORIO DE DIAGNOSTICO SANITIZADO",
        f"Fornecedor: {payload.get('vendor', '')}",
        f"Versao: {payload.get('version', '')}",
        f"Gerado em: {payload.get('generated_at', '')}",
        f"Plataforma: {payload.get('platform', '')}",
        f"Projeto: {payload.get('project_name') or 'Nenhum selecionado'}",
        "",
        "FATOS OBSERVADOS — AMBIENTE",
    ]
    facts = payload.get("observed_facts", {})
    checks = facts.get("checks", [])
    if not checks:
        lines.append("- Nenhum diagnostico executado nesta sessao.")
    for item in checks:
        lines.append(f"- {item['name']}: {item['status']} ({item.get('version') or 'sem versao'}) - {item.get('detail', '')}")

    blockers = facts.get("blockers", [])
    if blockers:
        lines.append("")
        lines.append("BLOQUEIOS DETECTADOS")
        for blocker in blockers:
            lines.append(f"- {blocker}")

    prov_log = facts.get("latest_provision_log")
    if prov_log:
        lines.append("")
        lines.append(f"LOG DE PROVISIONAMENTO MAIS RECENTE: {prov_log}")

    hypotheses = payload.get("analysis", {}).get("possible_causes", [])
    if hypotheses:
        lines.append("")
        lines.append("HIPOTESES PROVAVEIS (NAO CONFIRMADAS AUTOMATICAMENTE)")
        for item in hypotheses:
            lines.append(f"- {item}")

    lines.append("")
    lines.append("LINHA DO TEMPO RECENTE (ULTIMOS EVENTOS)")
    for ev in payload.get("timeline", [])[-20:]:
        ts = ev.get("timestamp", "")
        lvl = ev.get("level", "")
        msg = ev.get("event", "")
        cid = ev.get("correlation_id", "")
        suffix = f" [cid={cid}]" if cid else ""
        lines.append(f"- {ts} [{lvl}] {msg}{suffix}")
    return "\n".join(lines) + "\n"


def export_diagnostic_report(
    destination_json: Path,
    *,
    project_name: str,
    report: EnvironmentReport | None,
    recent_runs: list[dict[str, Any]],
    log_directory: Path,
    preferences_summary: dict[str, Any] | None = None,
) -> tuple[Path, Path]:
    """Write both sanitized JSON and companion TXT diagnostic reports to disk."""
    if destination_json.suffix.lower() != ".json":
        destination_json = destination_json.with_suffix(".json")
    destination_txt = destination_json.with_suffix(".txt")
    payload = build_diagnostic_payload(
        project_name=project_name,
        report=report,
        recent_runs=recent_runs,
        log_directory=log_directory,
        preferences_summary=preferences_summary,
    )
    destination_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    destination_txt.write_text(format_diagnostic_text(payload), encoding="utf-8")
    return destination_json, destination_txt
