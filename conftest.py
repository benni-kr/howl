"""Install safe process defaults before pytest imports any application modules."""

import os

# Spawned workers inherit these values as well. Fixtures provide each file-backed DB.
os.environ.update(
    HOWL_LOAD_DOTENV="0",
    AUTH_SECRET="test-admin",
    GUEST_SECRET="test-guest",
    DISCORD_WEBHOOK_URL="",
    DATABASE_URL="sqlite:///:memory:",
    HOWL_TABLEBASE=":memory:",
    HOWL_TABLEBASE_READONLY="0",
    OMP_NUM_THREADS="1",
)
