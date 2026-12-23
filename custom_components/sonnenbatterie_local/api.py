"""Zugriff auf /api/v1/status der sonnenBatterie (ohne Anmeldung)."""

from __future__ import annotations

from typing import Any

import aiohttp
from yarl import URL

from .const import REQUEST_TIMEOUT, STATUS_PATH


class SonnenApiError(Exception):
    """Die Batterie ist nicht erreichbar oder antwortet mit einem Fehler."""


class SonnenInvalidResponse(SonnenApiError):
    """Die Antwort sind keine Statusdaten einer sonnenBatterie."""


def normalize_host(value: str) -> str:
    """IP/Hostname (ggf. mit Port) aus der Eingabe, auch aus einer ganzen URL.

    Löst ValueError aus, wenn die Eingabe keinen Host enthält.
    """
    value = value.strip()
    url = URL(value if "://" in value else f"http://{value}")
    if not url.host or any(char.isspace() for char in url.host):
        raise ValueError("no host")
    return url.host if url.port in (None, 80) else f"{url.host}:{url.port}"


async def async_get_status(
    session: aiohttp.ClientSession, host: str
) -> dict[str, Any]:
    """Statusdaten lesen."""
    try:
        async with session.get(
            f"http://{host}{STATUS_PATH}",
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as response:
            response.raise_for_status()
            # content_type=None: den Content-Type der Batterie nicht prüfen
            data = await response.json(content_type=None)
    except ValueError as err:  # kein (gültiges) JSON
        raise SonnenInvalidResponse(f"Ungültige Antwort von {host}: {err}") from err
    except (aiohttp.ClientError, TimeoutError) as err:
        raise SonnenApiError(
            f"Abfrage von {host} fehlgeschlagen: {type(err).__name__} {err}"
        ) from err

    if not isinstance(data, dict) or "USOC" not in data:
        raise SonnenInvalidResponse(f"Keine sonnenBatterie-Statusdaten von {host}")
    return data
