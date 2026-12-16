"""Army ranks. A unit needs a commander of a rank fitting the men under it (its own and its
subordinate units'). Ranks are set at the start from age, army skill and influence, and the
player can promote officers below their own rank for influence."""

RANKS = ["Lieutenant", "Captain", "Major", "Lieutenant Colonel", "Colonel", "Brigadier General", "General"]
RANKS_SHORT = ["Lieut.", "Captain", "Major", "Lt. Colonel", "Colonel", "Brig. General", "General"]
CADET = "Cadet"                       # army people under ADULT_AGE: no rank, no command
ADULT_AGE = 18

# (most men commanded, lowest rank for that command); above the last line: General.
RANK_FOR_MEN = [(150, 0), (400, 1), (800, 2), (1500, 3), (4000, 4), (10000, 5)]
START_RANK_MAX = 5                    # nobody starts a General
START_RANK_STEP = 2.5
# Starting officer corps as a pyramid: share of each nation's adult officers at each rank,
# Lieutenant first. The most senior by seniority_score get the top ranks.
PYRAMID = [0.40, 0.27, 0.16, 0.09, 0.05, 0.03, 0.0]

# Influence: relieving a commander costs DISMISS_IP_BASE + DISMISS_IP_PER_RANK x the rank the
# command needs; promoting costs PROMOTE_IP_BASE + PROMOTE_IP_PER_RANK x the new rank.
DISMISS_IP_BASE = 5
DISMISS_IP_PER_RANK = 5
PROMOTE_IP_BASE = 10
PROMOTE_IP_PER_RANK = 5
PROMOTED_OPINION = 15


def rank_name(rank):
    return RANKS[rank] if rank is not None and 0 <= rank < len(RANKS) else ""


def rank_short(rank):
    return RANKS_SHORT[rank] if rank is not None and 0 <= rank < len(RANKS_SHORT) else ""


def rank_from_title(title):
    return RANKS.index(title) if title in RANKS else None


def starting_rank(person):
    """From age, army skill and influence: a 20-year-old is a lieutenant or captain, a seasoned
    officer of 45 a colonel."""
    if person.age < ADULT_AGE:
        return None
    score = (person.age - ADULT_AGE) / 6 + person.skill_army / 25 + person.influence / 50
    return max(0, min(START_RANK_MAX, int(score / START_RANK_STEP)))


def seniority_score(person):
    """Who rises: age first, then army skill, then influence."""
    return (person.age - ADULT_AGE) / 6 + person.skill_army / 25 + person.influence / 50


def pyramid_ranks(people):
    """{person id: rank} for one nation's adult officers, shaped by PYRAMID."""
    ordered = sorted(people, key=seniority_score)            # most junior first
    result, start = {}, 0
    total = len(ordered)
    for rank, share in enumerate(PYRAMID):
        count = round(total * sum(PYRAMID[:rank + 1])) - start
        for person in ordered[start:start + count]:
            result[person.id] = rank
        start += count
    for person in ordered[start:]:                           # rounding leftovers: the top rank in use
        result[person.id] = max(r for r, s in enumerate(PYRAMID) if s > 0)
    return result


def required_rank(men):
    for limit, rank in RANK_FOR_MEN:
        if men <= limit:
            return rank
    return len(RANKS) - 1


def set_rank(person, rank):
    person.rank = rank
    person.title = rank_name(rank) if rank is not None else CADET


def dismiss_cost(rank_needed):
    return DISMISS_IP_BASE + DISMISS_IP_PER_RANK * rank_needed


def promote_cost(new_rank):
    return PROMOTE_IP_BASE + PROMOTE_IP_PER_RANK * new_rank
