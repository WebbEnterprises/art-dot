# Modified ART Dot V2 R3.2 source derivative from ART Duet V9; see UPSTREAM.md. Apache-2.0.
"""V2 workflow policy, independent of experimental geometry and reviewer toggles.
Only V2 imports this module; V1 is unchanged. No model or provider dependencies.
"""
def mastery(good,total):return type(good)is int and type(total)is int and total>0 and good==total

def next_exam_allowed(*,known_unresolved=False,grade_pending=False,operator_review=False):
    """A numeric round count is not an admission criterion."""
    return not (known_unresolved or grade_pending or operator_review)

def hold_again(open_count,stagnant,hold_limit):
    """Review actual repeated unresolved state rather than elapsed time or lesson round."""
    return open_count>0 and stagnant<hold_limit

def elapsed_review(now,deadline):
    """Elapsed threshold is a review event only, not cancellation."""
    return deadline is not None and now>=deadline

VERSION="v2-full-mastery-review-v1"

def valid_prior_pass(record,complete):
    return record.get("workflow_policy_version")==VERSION and complete(record) is True

def full_mastery(good,total,old_kept,old_total,pending,unknown):
    return mastery(good,total) and old_kept==old_total and not pending and not unknown

def stop_expired(now,requested_at,checkpoint_writing=False,grace=90):
    """Honor cooperative stop; never kill solely for user pause during atomic checkpoint."""
    return requested_at is not None and now-requested_at>=grace and not checkpoint_writing
