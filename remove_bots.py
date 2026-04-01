#!/usr/bin/env python3
"""
Instagram bot follower remover.

Loads follower JSON exports, detects accounts that followed in a tight
time cluster (the bot wave), and removes them via instagrapi.

Usage:
    pip install instagrapi
    python remove_bots.py
"""

import json
import time
import random
import sys
import os
import getpass
from datetime import datetime
from pathlib import Path

try:
    from instagrapi import Client
    from instagrapi.exceptions import UserNotFound, ClientError, TwoFactorRequired
except ImportError:
    print("ERROR: instagrapi not installed. Run: pip install instagrapi")
    sys.exit(1)


# ── Config ────────────────────────────────────────────────────────────────────

JSON_DIR = Path(__file__).parent / "json"

# Delay range between removals — randomised to look human.
DELAY_MIN = 3.0
DELAY_MAX = 7.0

# Pause after this many removals to avoid sustained-burst detection.
CHUNK_SIZE = 50
CHUNK_PAUSE_SECONDS = 120


# ── Load followers from JSON exports ─────────────────────────────────────────

def load_followers(json_dir: Path) -> list[dict]:
    """Return all follower records sorted newest-first."""
    records = []
    for path in sorted(json_dir.glob("followers_*.json")):
        with open(path) as f:
            data = json.load(f)
        for entry in data:
            sld = entry.get("string_list_data", [])
            if not sld:
                continue
            item = sld[0]
            records.append({
                "username": item["value"],
                "href": item["href"],
                "timestamp": item["timestamp"],
                "followed_at": datetime.fromtimestamp(item["timestamp"]),
            })
    records.sort(key=lambda r: r["timestamp"], reverse=True)
    return records


# ── Detect bot wave ───────────────────────────────────────────────────────────

def detect_bot_wave(records: list[dict], gap_seconds: int = 3600) -> tuple[list[dict], list[dict]]:
    """
    Split records into (bots, real_followers).

    Strategy: walk from the newest follower forward. If there is a timestamp
    gap >= gap_seconds between two consecutive followers, everything newer than
    the gap is considered the bot wave. This handles the case where 10k bots
    piled on in a short burst that is clearly separated from organic followers.
    """
    if not records:
        return [], []

    for i in range(len(records) - 1):
        delta = records[i]["timestamp"] - records[i + 1]["timestamp"]
        if delta >= gap_seconds:
            bots = records[:i + 1]
            real = records[i + 1:]
            return bots, real

    # No clear gap found — return everything as bots only if the window is
    # suspiciously tight (all followed within 4 hours).
    span = records[0]["timestamp"] - records[-1]["timestamp"]
    if span < 4 * 3600 and len(records) > 500:
        return records, []

    return [], records


# ── Instagram removal ─────────────────────────────────────────────────────────

def make_client(session_file: Path, username: str, password: str) -> Client:
    """Create a Client reusing the saved session (no re-login needed)."""
    cl = Client()
    cl.load_settings(session_file)
    cl.login(username, password)
    return cl


def remove_follower(cl: Client, username: str) -> bool:
    """Remove a single follower. Returns True on success."""
    try:
        # user_info_by_username_v1 returns full user object in one call,
        # avoiding the separate user_id_from_username round-trip.
        user = cl.user_info_by_username_v1(username)
        cl.user_remove_follower(user.pk)
        return True
    except UserNotFound:
        print(f"  [skip] @{username} — not found")
        return False
    except ClientError as e:
        print(f"  [error] @{username} — {e}")
        return False


def bulk_remove(session_file: Path, ig_username: str, ig_password: str,
                bots: list[dict], dry_run: bool = False) -> None:
    total = len(bots)

    if dry_run:
        for i, bot in enumerate(bots, 1):
            print(f"  [{i}/{total}] would remove @{bot['username']} "
                  f"(followed {bot['followed_at'].strftime('%Y-%m-%d %H:%M:%S')})")
        return

    removed = 0
    failed = 0
    cl = make_client(session_file, ig_username, ig_password)
    chunks = [bots[i:i + CHUNK_SIZE] for i in range(0, total, CHUNK_SIZE)] if CHUNK_SIZE else [bots]

    global_idx = 1
    for chunk_num, chunk in enumerate(chunks, 1):
        for i, bot in enumerate(chunk):
            idx = global_idx + i
            ok = remove_follower(cl, bot["username"])
            status = "done" if ok else "fail"
            print(f"  [{idx}/{total}] @{bot['username']} — {status}", flush=True)
            if ok:
                removed += 1
            else:
                failed += 1
            time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
        global_idx += len(chunk)

        if chunk_num < len(chunks):
            print(f"\n  --- Chunk {chunk_num}/{len(chunks)} done. "
                  f"Pausing {CHUNK_PAUSE_SECONDS}s ---\n")
            time.sleep(CHUNK_PAUSE_SECONDS)

    print(f"\nDone. Removed: {removed}, Failed/skipped: {failed}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  Instagram Bot Follower Remover")
    print("=" * 60)

    # Load and analyse followers
    print(f"\nLoading follower data from {JSON_DIR} ...")
    records = load_followers(JSON_DIR)
    print(f"Total followers in export: {len(records)}")

    bots, real = detect_bot_wave(records)

    if not bots:
        print("\nNo clear bot wave detected. Exiting.")
        sys.exit(0)

    bot_start = bots[-1]["followed_at"].strftime("%Y-%m-%d %H:%M:%S")
    bot_end   = bots[0]["followed_at"].strftime("%Y-%m-%d %H:%M:%S")
    span_min  = (bots[0]["timestamp"] - bots[-1]["timestamp"]) // 60

    print(f"\nBot wave detected:")
    print(f"  Count : {len(bots):,}")
    print(f"  Window: {bot_start}  →  {bot_end}  ({span_min} minutes)")
    print(f"\nReal followers that will be kept: {len(real):,}")
    if real:
        print(f"  Oldest kept: @{real[-1]['username']} ({real[-1]['followed_at'].strftime('%Y-%m-%d')})")

    # Dry-run preview
    print("\n--- First 20 accounts that would be removed ---")
    for r in bots[:20]:
        print(f"  @{r['username']}  ({r['followed_at'].strftime('%Y-%m-%d %H:%M:%S')})")
    if len(bots) > 20:
        print(f"  ... and {len(bots) - 20:,} more")

    # Login first so we can offer a dry-run that doesn't need credentials
    print("\nInstagram login")
    username = input("  Username: ").strip()
    password = getpass.getpass("  Password: ")

    cl = Client()
    session_file = Path(f".session_{username}.json")

    if session_file.exists():
        print("  Loading saved session ...")
        cl.load_settings(session_file)

    print("  Logging in ...")
    try:
        cl.login(username, password)
    except TwoFactorRequired:
        code = input("  2FA code (SMS or authenticator app): ").strip()
        cl.login(username, password, verification_code=code)

    cl.dump_settings(session_file)
    print(f"  Session saved to {session_file}")

    answer = input("\nDo a full DRY RUN first (no changes)? [Y/n]: ").strip().lower()
    if answer not in ("n", "no"):
        print("\n--- DRY RUN ---")
        bulk_remove(session_file, username, password, bots, dry_run=True)
        confirm = input("\nProceed with REAL removal? [y/N]: ").strip().lower()
        if confirm not in ("y", "yes"):
            print("Aborted.")
            sys.exit(0)
    else:
        confirm = input(f"\nThis will remove {len(bots):,} followers. Are you sure? [y/N]: ").strip().lower()
        if confirm not in ("y", "yes"):
            print("Aborted.")
            sys.exit(0)

    print(f"\nStarting removal of {len(bots):,} bot followers ...\n")
    bulk_remove(session_file, username, password, bots, dry_run=False)


if __name__ == "__main__":
    main()
