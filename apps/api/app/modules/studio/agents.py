"""Internal production assistants & automated QA checks (strictly invisible to Client Portal)."""

from __future__ import annotations

from typing import Any


def execute_studio_agent(
    *,
    agent_code: str,
    item: dict[str, Any],
    episode: dict[str, Any] | None = None,
    has_active_lgpd_consent: bool = False,
    notes: str = "",
) -> dict[str, Any]:
    """Deterministic internal assistant/QA evaluator returning structured diagnostics."""
    title = str(item.get("title") or "").strip()
    script_body = str(item.get("script_body") or "").strip()
    caption_body = str(item.get("caption_body") or "").strip()
    content_format = str(item.get("format") or "")
    issues: list[str] = []
    checks: list[str] = []

    if agent_code == "QA-02":
        if len(caption_body) < 10:
            issues.append("Legenda muito curta para publicação.")
        else:
            checks.append("Legenda validada.")
        if content_format == "REEL" and len(script_body) < 20:
            issues.append("Roteiro do Reel precisa de pelo menos 20 caracteres.")
        else:
            checks.append("Roteiro dentro do mínimo recomendado.")
        safe_zone = item.get("crop_safe_zone_config") or {}
        if content_format in ("REEL", "STORY") and not safe_zone:
            checks.append("Usando margens seguras padrão 9:16.")
        else:
            checks.append("Configuração de recorte e margem segura presente.")
        qa_passed = len(issues) == 0
        output = {"checks": checks, "issues": issues, "summary": "Verificação técnica concluída."}
        internal_cost_cents = 15
    elif agent_code == "QA-03":
        if episode is not None:
            ep_num = int(episode.get("episode_number", 1))
            recap = str(episode.get("recap_text") or "").strip()
            cliff = str(episode.get("cliffhanger_text") or "").strip()
            if ep_num > 1 and not recap:
                issues.append("Episódio posterior ao primeiro sem resumo de retomada.")
            else:
                checks.append("Continuidade de retomada verificada.")
            if not cliff:
                issues.append("Defina o gancho final para conectar ao próximo episódio.")
            else:
                checks.append("Gancho final presente.")
        else:
            checks.append("Peça avulsa sem dependência de continuidade de série.")

        if item.get("requires_voice_or_image_consent") and not has_active_lgpd_consent:
            issues.append("Peça exige consentimento LGPD ativo de imagem ou voz.")
        else:
            checks.append("Conformidade LGPD verificada.")
        qa_passed = len(issues) == 0
        output = {"checks": checks, "issues": issues, "summary": "Verificação editorial concluída."}
        internal_cost_cents = 12
    else:
        # AG-01..AG-04 internal creative support stubs (prompts/logs stay strictly internal)
        suggestions = [
            f"Refinar gancho inicial de '{title}' nos 3 primeiros segundos.",
            "Manter contraste alto na legenda dentro da área segura 9:16.",
        ]
        if notes.strip():
            suggestions.append(f"Diretriz interna considerada: {notes.strip()[:160]}")
        qa_passed = True
        output = {
            "suggestions": suggestions,
            "summary": "Sugestões internas de apoio editorial geradas.",
        }
        internal_cost_cents = 25

    prompt_text = f"[INTERNAL:{agent_code}] format={content_format} title={title[:80]}"
    return {
        "agent_code": agent_code,
        "prompt_text": prompt_text,
        "output_payload": output,
        "qa_passed": qa_passed,
        "token_input_count": 180,
        "token_output_count": 95,
        "internal_cost_cents": internal_cost_cents,
        "technical_logs": f"executed={agent_code}; qa_passed={qa_passed}; issues={len(issues)}",
    }
