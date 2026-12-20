"""Public Brazilian APIs client: BrasilAPI, OpenCEP -> ViaCEP & IBGE."""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

import httpx

from app.core.config import Settings
from app.core.repository import PlatformRepository
from app.core.user_messages import catalog as msg

CNPJ_RE = re.compile(r"^[A-Z0-9]{14}$")
CEP_RE = re.compile(r"^[0-9]{8}$")
UF_RE = re.compile(r"^[A-Z]{2}$")


class PublicApiService:
    """Cached HTTP adapter with silent fallback and proactive 3-failure alerting."""

    def __init__(
        self,
        *,
        settings: Settings,
        repo: PlatformRepository,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self._http_client = http_client

    def _get_json(self, url: str) -> Any:
        own_client = self._http_client is None
        client = self._http_client or httpx.Client(timeout=8.0)
        try:
            response = client.get(url, timeout=8.0)
            response.raise_for_status()
            return response.json()
        finally:
            if own_client:
                client.close()

    def _handle_failure(
        self,
        provider: str,
        error_msg: str,
        *,
        brand_profile_id: UUID | None = None,
    ) -> None:
        service_name = f"public_api:{provider}"
        hb = self.repo.record_provider_failure(service_name, error_msg)
        threshold = max(1, int(self.settings.public_api_failure_alert_threshold))
        if int(hb["consecutive_failures"]) >= threshold:
            self.repo.append_audit_log(
                actor_user_id=None,
                actor_role="SYSTEM",
                brand_profile_id=brand_profile_id,
                action="health.public_api_degraded",
                resource_type="external_api",
                resource_id=provider,
                metadata={
                    "provider": provider,
                    "consecutive_failures": hb["consecutive_failures"],
                },
            )
            if brand_profile_id is not None:
                self.repo.create_notification(
                    {
                        "brand_profile_id": brand_profile_id,
                        "category": "SYSTEM",
                        "title": msg.PUBLIC_API_DEGRADED_TITLE,
                        "body": (
                            f"A consulta automática ({provider}) falhou "
                            f"{hb['consecutive_failures']} vezes consecutivas. "
                            "O preenchimento manual segue disponível."
                        ),
                        "client_visible": False,
                    }
                )

    def _handle_success(self, provider: str) -> None:
        self.repo.record_provider_success(f"public_api:{provider}")

    def lookup_cnpj(
        self,
        raw_cnpj: str,
        *,
        brand_profile_id: UUID | None = None,
    ) -> dict[str, Any]:
        cnpj = re.sub(r"[^A-Za-z0-9]", "", raw_cnpj).upper()
        if not CNPJ_RE.match(cnpj):
            raise ValueError("invalid_cnpj")

        cache_key = f"brasilapi:cnpj:{cnpj}"
        cached = self.repo.get_api_cache(cache_key)
        if cached:
            return {
                "provider": "BRASILAPI",
                "cached": True,
                "manual_fallback": False,
                "data": cached["payload"],
            }

        try:
            payload = self._get_json(f"https://brasilapi.com.br/api/cnpj/v1/{cnpj}")
        except Exception as exc:
            self._handle_failure("BRASILAPI", str(exc), brand_profile_id=brand_profile_id)
            return {
                "provider": "BRASILAPI",
                "cached": False,
                "manual_fallback": True,
                "data": None,
            }

        normalized = {
            "cnpj": cnpj,
            "legal_name": payload.get("razao_social"),
            "trade_name": payload.get("nome_fantasia"),
            "state_uf": payload.get("uf"),
            "city_name": payload.get("municipio"),
            "cep": re.sub(r"\D", "", str(payload.get("cep") or "")) or None,
            "cnae_description": payload.get("cnae_fiscal_descricao"),
        }
        self._handle_success("BRASILAPI")
        self.repo.set_api_cache(
            cache_key=cache_key,
            provider="BRASILAPI",
            payload=normalized,
            ttl_seconds=self.settings.public_api_cache_ttl_seconds,
        )
        return {
            "provider": "BRASILAPI",
            "cached": False,
            "manual_fallback": False,
            "data": normalized,
        }

    def lookup_cep(
        self,
        raw_cep: str,
        *,
        brand_profile_id: UUID | None = None,
    ) -> dict[str, Any]:
        cep = re.sub(r"\D", "", raw_cep)
        if not CEP_RE.match(cep):
            raise ValueError("invalid_cep")

        cache_key = f"cep:{cep}"
        cached = self.repo.get_api_cache(cache_key)
        if cached:
            return {
                "provider": cached["provider"],
                "cached": True,
                "manual_fallback": False,
                "data": cached["payload"],
            }

        # Primary: OpenCEP
        try:
            data = self._get_json(f"https://opencep.com/v1/{cep}.json")
            normalized = {
                "cep": cep,
                "street": data.get("logradouro"),
                "neighborhood": data.get("bairro"),
                "city_name": data.get("localidade"),
                "state_uf": data.get("uf"),
                "ibge_city_code": data.get("ibge"),
            }
            self._handle_success("OPENCEP")
            self.repo.set_api_cache(
                cache_key=cache_key,
                provider="OPENCEP",
                payload=normalized,
                ttl_seconds=self.settings.public_api_cache_ttl_seconds,
            )
            return {
                "provider": "OPENCEP",
                "cached": False,
                "manual_fallback": False,
                "data": normalized,
            }
        except Exception as opencep_err:
            # Secondary fallback: ViaCEP
            try:
                data = self._get_json(f"https://viacep.com.br/ws/{cep}/json/")
                if isinstance(data, dict) and data.get("erro"):
                    raise ValueError("cep_not_found")
                normalized = {
                    "cep": cep,
                    "street": data.get("logradouro"),
                    "neighborhood": data.get("bairro"),
                    "city_name": data.get("localidade"),
                    "state_uf": data.get("uf"),
                    "ibge_city_code": data.get("ibge"),
                }
                self._handle_success("VIACEP")
                self.repo.set_api_cache(
                    cache_key=cache_key,
                    provider="VIACEP",
                    payload=normalized,
                    ttl_seconds=self.settings.public_api_cache_ttl_seconds,
                )
                return {
                    "provider": "VIACEP",
                    "cached": False,
                    "manual_fallback": False,
                    "data": normalized,
                }
            except Exception as viacep_err:
                self._handle_failure(
                    "OPENCEP",
                    f"opencep={opencep_err}; viacep={viacep_err}",
                    brand_profile_id=brand_profile_id,
                )
                return {
                    "provider": "OPENCEP",
                    "cached": False,
                    "manual_fallback": True,
                    "data": None,
                }

    def list_holidays(
        self,
        year: int,
        *,
        brand_profile_id: UUID | None = None,
    ) -> dict[str, Any]:
        cache_key = f"brasilapi:holidays:{year}"
        cached = self.repo.get_api_cache(cache_key)
        if cached:
            return {
                "provider": "BRASILAPI",
                "cached": True,
                "manual_fallback": False,
                "data": cached["payload"],
            }
        try:
            payload = self._get_json(f"https://brasilapi.com.br/api/feriados/v1/{year}")
        except Exception as exc:
            self._handle_failure("BRASILAPI", str(exc), brand_profile_id=brand_profile_id)
            return {
                "provider": "BRASILAPI",
                "cached": False,
                "manual_fallback": True,
                "data": [],
            }
        self._handle_success("BRASILAPI")
        self.repo.set_api_cache(
            cache_key=cache_key,
            provider="BRASILAPI",
            payload=payload,
            ttl_seconds=self.settings.public_api_cache_ttl_seconds,
        )
        return {
            "provider": "BRASILAPI",
            "cached": False,
            "manual_fallback": False,
            "data": payload,
        }

    def list_banks(self, *, brand_profile_id: UUID | None = None) -> dict[str, Any]:
        cache_key = "brasilapi:banks"
        cached = self.repo.get_api_cache(cache_key)
        if cached:
            return {
                "provider": "BRASILAPI",
                "cached": True,
                "manual_fallback": False,
                "data": cached["payload"],
            }
        try:
            payload = self._get_json("https://brasilapi.com.br/api/banks/v1")
        except Exception as exc:
            self._handle_failure("BRASILAPI", str(exc), brand_profile_id=brand_profile_id)
            return {
                "provider": "BRASILAPI",
                "cached": False,
                "manual_fallback": True,
                "data": [],
            }
        self._handle_success("BRASILAPI")
        self.repo.set_api_cache(
            cache_key=cache_key,
            provider="BRASILAPI",
            payload=payload,
            ttl_seconds=self.settings.public_api_cache_ttl_seconds,
        )
        return {
            "provider": "BRASILAPI",
            "cached": False,
            "manual_fallback": False,
            "data": payload,
        }

    def list_ibge_states(self, *, brand_profile_id: UUID | None = None) -> dict[str, Any]:
        cache_key = "ibge:states"
        cached = self.repo.get_api_cache(cache_key)
        if cached:
            return {
                "provider": "IBGE",
                "cached": True,
                "manual_fallback": False,
                "data": cached["payload"],
            }
        try:
            payload = self._get_json(
                "https://servicodados.ibge.gov.br/api/v1/localidades/estados?orderBy=nome"
            )
        except Exception as exc:
            self._handle_failure("IBGE", str(exc), brand_profile_id=brand_profile_id)
            return {
                "provider": "IBGE",
                "cached": False,
                "manual_fallback": True,
                "data": [],
            }
        self._handle_success("IBGE")
        self.repo.set_api_cache(
            cache_key=cache_key,
            provider="IBGE",
            payload=payload,
            ttl_seconds=self.settings.public_api_cache_ttl_seconds,
        )
        return {
            "provider": "IBGE",
            "cached": False,
            "manual_fallback": False,
            "data": payload,
        }

    def list_ibge_cities(
        self,
        raw_uf: str,
        *,
        brand_profile_id: UUID | None = None,
    ) -> dict[str, Any]:
        uf = raw_uf.strip().upper()
        if not UF_RE.match(uf):
            raise ValueError("invalid_uf")
        cache_key = f"ibge:cities:{uf}"
        cached = self.repo.get_api_cache(cache_key)
        if cached:
            return {
                "provider": "IBGE",
                "cached": True,
                "manual_fallback": False,
                "data": cached["payload"],
            }
        try:
            payload = self._get_json(
                f"https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"
            )
        except Exception as exc:
            self._handle_failure("IBGE", str(exc), brand_profile_id=brand_profile_id)
            return {
                "provider": "IBGE",
                "cached": False,
                "manual_fallback": True,
                "data": [],
            }
        self._handle_success("IBGE")
        self.repo.set_api_cache(
            cache_key=cache_key,
            provider="IBGE",
            payload=payload,
            ttl_seconds=self.settings.public_api_cache_ttl_seconds,
        )
        return {
            "provider": "IBGE",
            "cached": False,
            "manual_fallback": False,
            "data": payload,
        }
