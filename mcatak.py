#!/usr/bin/env python3
"""Offline synthetic-data generator for PlayerCHEATSstats, intended for Termux.

It creates test fixtures only. It does not connect to Minecraft, create real
accounts, send packets, or test the plugin's live detector.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

MIN_ACCOUNTS = 2
MAX_ACCOUNTS = 2000
OUTPUT = Path("mcatak_test_data.json")


def ask_count() -> int:
    while True:
        try:
            count = int(input(f"Liczba symulowanych kont ({MIN_ACCOUNTS}-{MAX_ACCOUNTS}): ").strip())
        except ValueError:
            print("Wpisz poprawną liczbę.")
            continue
        if MIN_ACCOUNTS <= count <= MAX_ACCOUNTS:
            return count
        print(f"Podaj liczbę od {MIN_ACCOUNTS} do {MAX_ACCOUNTS}.")


def main() -> int:
    print("=" * 58)
    print(" PlayerCHEATSstats | MCATAK — SYMULATOR OFFLINE")
    print(" Termux / bez Discorda / bez API / bez połączeń sieciowych")
    print("=" * 58)
    print("\nTo jest test generatora danych, nie prawdziwych kont Minecraft.")
    print("Skrypt nie łączy się z serwerem i nie wysyła żadnego ruchu.\n")

    count = ask_count()
    label = input("Nazwa testu [PCS-local-test]: ").strip() or "PCS-local-test"

    # One synthetic group: useful for checking fixture import and scaling.
    # This marker is artificial and is never derived from a real IP address.
    generated_at = datetime.now(timezone.utc).isoformat()
    accounts = [
        {
            "name": f"PCS_Test{i:04d}",
            "synthetic": True,
            "fixture_group": "SIMULATED_SHARED_GROUP",
            "first_seen": generated_at,
            "last_seen": generated_at,
        }
        for i in range(1, count + 1)
    ]

    payload = {
        "format": "playercheatsstats-alt-test-fixture-v1",
        "test_name": label[:80],
        "mode": "offline_simulation",
        "generated_at": generated_at,
        "account_count": count,
        "expected_synthetic_groups": 1,
        "warning": (
            "Synthetic fixture only. Not real Minecraft accounts, not real "
            "network identifiers, and not proof of account ownership."
        ),
        "accounts": accounts,
    }

    try:
        OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"Nie można zapisać pliku: {exc}")
        return 1

    print("\n[OK] Utworzono dane testowe.")
    print(f"Liczba rekordów: {count}")
    print("Oczekiwane grupy syntetyczne: 1")
    print(f"Plik: {OUTPUT.resolve()}")
    print("\nPrzykładowe nicki:")
    for account in accounts[:10]:
        print(f"  {account['name']}")
    if count > 10:
        print(f"  ... oraz {count - 10} kolejnych")

    print("\n[INFO] To sprawdza generowanie i skalę danych.")
    print("Nie sprawdza wykrywania przez działający plugin.")
    print("Do testu detektora potrzebny będzie osobny, lokalny adapter")
    print("testowy w pluginie, który przyjmie te syntetyczne rekordy.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
