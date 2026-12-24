#!/usr/bin/env python3
"""Standalone Termux client for the PlayerCHEATSstats alt-account API.

This client does not log Minecraft accounts in or infer ownership from nicknames.
It sends a test request to an authenticated HTTP bridge provided by the server plugin.
"""
from __future__ import annotations

import getpass
import json
import os
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit


API_PATH = "/api/v1/alts/test"
MIN_ACCOUNTS = 2
MAX_ACCOUNTS = 20


def ask_count() -> int:
    while True:
        raw = input(f"Liczba kont testowych ({MIN_ACCOUNTS}-{MAX_ACCOUNTS}): ").strip()
        try:
            value = int(raw)
        except ValueError:
            print("Wpisz liczbę.")
            continue
        if MIN_ACCOUNTS <= value <= MAX_ACCOUNTS:
            return value
        print(f"Dozwolony zakres: {MIN_ACCOUNTS}-{MAX_ACCOUNTS}.")


def valid_mc_address(value: str) -> bool:
    if not value or len(value) > 253 or any(ch.isspace() for ch in value):
        return False
    if "://" in value or any(ch in value for ch in "/?#@"):
        return False
    host = value
    if value.count(":") == 1:
        host, port = value.rsplit(":", 1)
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            return False
    elif value.count(":") > 1:
        return False
    return bool(host) and bool(re.fullmatch(r"[A-Za-z0-9.-]+", host))


def valid_api_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme in ("https", "http")
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def request_api(api_url: str, token: str, server: str, names: list[str]) -> dict:
    endpoint = api_url.rstrip("/") + API_PATH
    payload = {
        "mode": "live_lookup",
        "minecraft_server": server,
        "accounts": [{"name": name} for name in names],
    }
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "PlayerCHEATSstats-Termux-CLI/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        raw = response.read(1024 * 1024)
        return json.loads(raw.decode("utf-8"))


def main() -> int:
    print("=" * 54)
    print(" PlayerCHEATSstats | TEST POWIĄZANYCH KONT")
    print(" Tryb terminalowy — bez Discorda")
    print("=" * 54)
    print("Używaj wyłącznie na serwerze, którego jesteś właścicielem")
    print("lub masz zgodę administratora. Nicki są etykietami testowymi.\n")

    server = input("Adres serwera Minecraft (np. mc.example.net:25565): ").strip()
    if not valid_mc_address(server):
        print("[BŁĄD] Niepoprawny adres serwera.")
        return 2

    count = ask_count()
    names = [f"PCS_Test{i:02d}" for i in range(1, count + 1)]

    print("\nWygenerowane etykiety testowe:")
    for name in names:
        print(f"  • {name}")

    api_url = os.getenv("PCS_API_URL", "").strip()
    if not api_url:
        api_url = input(
            "\nAdres HTTP API pluginu (np. https://twoja-domena.example): "
        ).strip()
    if not valid_api_url(api_url):
        print("[BŁĄD] Podaj poprawny adres API HTTP/HTTPS.")
        return 2

    token = os.getenv("PCS_API_TOKEN", "").strip()
    if not token:
        token = getpass.getpass("Token API (nie będzie wyświetlany): ").strip()
    if not token:
        print("[BŁĄD] Brak tokenu API.")
        return 2

    print("\n[API] Wysyłanie zapytania...")
    try:
        result = request_api(api_url, token, server, names)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            print("[BRAK API] Plugin nie udostępnia jeszcze endpointu /api/v1/alts/test.")
            print("Ten klient jest gotowy, ale most HTTP trzeba najpierw dodać do pluginu.")
        elif exc.code in (401, 403):
            print("[ODMOWA] Token API jest nieprawidłowy albo nie ma uprawnień.")
        else:
            print(f"[HTTP {exc.code}] API odrzuciło zapytanie.")
        return 1
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"[BŁĄD POŁĄCZENIA] {exc}")
        return 1
    except (json.JSONDecodeError, UnicodeDecodeError):
        print("[BŁĄD] API zwróciło niepoprawny JSON.")
        return 1
    except Exception as exc:
        print(f"[BŁĄD] {type(exc).__name__}: {exc}")
        return 1

    print("\n" + "=" * 54)
    print("ODPOWIEDŹ API")
    print("=" * 54)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("\nUwaga: powiązanie kont jest sygnałem do sprawdzenia, nie dowodem")
    print("wspólnego właściciela. Nie używaj wyniku do automatycznych kar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
