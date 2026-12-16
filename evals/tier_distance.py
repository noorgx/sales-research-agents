TIERS = "ABCD"


def get_assert(output, context):
    got, expected = output.strip()[:1], context["vars"]["expected"]
    if got not in TIERS:
        return {"pass": False, "score": 0, "reason": f"not a tier: {output!r}"}
    distance = abs(TIERS.index(got) - TIERS.index(expected))
    return {"pass": distance <= 1, "score": 1 - distance / 3, "reason": f"expected {expected}, got {got}"}
