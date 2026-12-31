"""Delete YouTube API data past its 30-day limit (Developer Policies Sec III.E.4).

Deleting a creator cascades to posts, predictions, audits and allocations. Plans built on
expired evidence keep only their non-YouTube shell (budget, status, timestamps).
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models.tables import Creator, OptimizationRun, PlanRevision
from app.seed import sync_engine


def purge(session: Session, now: datetime, *, dry_run: bool = False) -> dict[str, int]:
    old_creator = Creator.expires_at <= now
    old_plan = (OptimizationRun.evidence_expires_at <= now) & (
        OptimizationRun.response_json.is_not(None)
    )
    counts = {
        "creators": session.scalar(select(func.count()).select_from(Creator).where(old_creator)),
        "plans": session.scalar(select(func.count()).select_from(OptimizationRun).where(old_plan)),
    }
    if not dry_run:
        plan_ids = select(OptimizationRun.plan_id).where(old_plan)
        session.execute(delete(PlanRevision).where(PlanRevision.child_plan_id.in_(plan_ids)))
        session.execute(
            update(OptimizationRun)
            .where(old_plan)
            .values(
                response_json=None,
                evidence_snapshot_json=None,
                narrative_json=None,
                summary_json={},
                exclusions_json=[],
            )
        )
        session.execute(delete(Creator).where(old_creator))
    return {k: int(v or 0) for k, v in counts.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    with Session(sync_engine()) as session, session.begin():
        counts = purge(session, datetime.now(UTC), dry_run=args.dry_run)
    print(f"{'Would purge' if args.dry_run else 'Purged'}: {counts}")


if __name__ == "__main__":
    main()
