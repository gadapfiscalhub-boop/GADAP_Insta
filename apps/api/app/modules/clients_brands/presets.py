"""Curated Brazilian industry presets for brand pre-registration."""

from __future__ import annotations

from typing import Any

INDUSTRY_PRESETS: tuple[dict[str, Any], ...] = (
    {
        "code": "SAUDE_ESTETICA",
        "label": "Saúde & Estética",
        "daily_feed_post_limit": 2,
        "min_feed_interval_hours": 4,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
        "monthly_render_cap": 60,
        "monthly_revision_cap": 40,
        "suggested_prices_cents": {
            "REEL": 45000,
            "CAROUSEL": 25000,
            "IMAGE": 15000,
            "STORY": 9000,
        },
    },
    {
        "code": "GASTRONOMIA",
        "label": "Gastronomia & Bebidas",
        "daily_feed_post_limit": 3,
        "min_feed_interval_hours": 3,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
        "monthly_render_cap": 90,
        "monthly_revision_cap": 50,
        "suggested_prices_cents": {
            "REEL": 40000,
            "CAROUSEL": 22000,
            "IMAGE": 12000,
            "STORY": 8000,
        },
    },
    {
        "code": "VAREJO_MODA",
        "label": "Varejo & Moda",
        "daily_feed_post_limit": 3,
        "min_feed_interval_hours": 3,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
        "monthly_render_cap": 120,
        "monthly_revision_cap": 60,
        "suggested_prices_cents": {
            "REEL": 42000,
            "CAROUSEL": 24000,
            "IMAGE": 14000,
            "STORY": 8500,
        },
    },
    {
        "code": "IMOBILIARIO",
        "label": "Mercado Imobiliário",
        "daily_feed_post_limit": 2,
        "min_feed_interval_hours": 4,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
        "monthly_render_cap": 50,
        "monthly_revision_cap": 30,
        "suggested_prices_cents": {
            "REEL": 55000,
            "CAROUSEL": 28000,
            "IMAGE": 16000,
            "STORY": 10000,
        },
    },
    {
        "code": "SERVICOS_B2B",
        "label": "Serviços Corporativos & B2B",
        "daily_feed_post_limit": 2,
        "min_feed_interval_hours": 4,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
        "monthly_render_cap": 40,
        "monthly_revision_cap": 25,
        "suggested_prices_cents": {
            "REEL": 48000,
            "CAROUSEL": 26000,
            "IMAGE": 15000,
            "STORY": 9500,
        },
    },
    {
        "code": "EDUCACAO",
        "label": "Educação & Cursos",
        "daily_feed_post_limit": 3,
        "min_feed_interval_hours": 3,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
        "monthly_render_cap": 80,
        "monthly_revision_cap": 45,
        "suggested_prices_cents": {
            "REEL": 43000,
            "CAROUSEL": 23000,
            "IMAGE": 13000,
            "STORY": 8500,
        },
    },
)
