"""Record an actual deployment or its end independently of knowledge publication."""

import argparse
from datetime import datetime
import os
import re
import sys

import psycopg
from dogstack.deployment import end_deployment, record_deployment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("service", "environment", "artifact", "commit", "instance"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--started-at", required=True, type=datetime.fromisoformat)
    parser.add_argument("--ended-at", type=datetime.fromisoformat)
    parser.add_argument("--release")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", args.commit):
        parser.error("expected full deployed commit SHA")
    if not os.getenv("DOGSTACK_DSN"):
        parser.error("missing DOGSTACK_DSN")
    if any(not value.strip() for value in vars(args).values() if isinstance(value, str)):
        parser.error("empty deployment identity")
    if args.started_at.utcoffset() is None or (args.ended_at and args.ended_at.utcoffset() is None):
        parser.error("timestamps must include a timezone")
    if args.ended_at and args.ended_at <= args.started_at:
        parser.error("end time must be after start time")
    with psycopg.connect(os.environ["DOGSTACK_DSN"]) as conn, conn.transaction():
        deployment_id = record_deployment(
            conn, environment=args.environment, service=args.service, artifact=args.artifact,
            commit=args.commit, instance=args.instance, started_at=args.started_at, release=args.release,
        )
        if args.ended_at:
            end_deployment(conn, deployment_id, args.ended_at)
    print(f"deployment {deployment_id} recorded")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, psycopg.Error) as error:
        sys.exit(f"deployment registration failed: {type(error).__name__}")
