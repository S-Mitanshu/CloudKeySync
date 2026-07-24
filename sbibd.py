"""
sbibd.py — SBIBD Construction and Group Data Sharing Model
===========================================================
Implements Algorithm 1 and Algorithm 2 from:
  Shen et al., "Block Design-Based Key Agreement for Group Data
  Sharing in Cloud Computing," IEEE TDSC, 2019.

Algorithm 1 (Section 4.1): Construct (v, k+1, 1)-design
Algorithm 2 (Section 4.2): Reconstruct B → E so that i ∈ E[i]
"""

from sympy import isprime


def construct_B(k):
    """Algorithm 1: Generate the (v, k+1, 1)-design block structure B."""
    if not isprime(k):
        raise ValueError(f"k={k} must be prime")
    v = k * k + k + 1
    B = []
    for i in range(k + 1):
        block = [0] + [i * k + j for j in range(1, k + 1)]
        B.append(block)
    for i in range(k + 1, v):
        block = [(i - 1) // k]
        for j in range(1, k + 1):
            val = j * k + 1 + ((i - j + (j - 1) * ((i - 1) // k)) % k)
            block.append(val)
        B.append(block)
    return B, v


def reconstruct_E(B, k):
    """Algorithm 2: Reconstruct B into E such that i ∈ E[i]."""
    v = k * k + k + 1
    E = [None] * v
    flag = [False] * v
    E[0] = B[0][:]
    flag[0] = True
    for t in range(1, k + 1):
        idx = t * k + 1
        E[t] = B[idx][:]
        flag[idx] = True
    for t in range(1, k + 1):
        Et_t = E[t][t]
        b_idx = (Et_t - 1) // k
        if not flag[b_idx]:
            E[Et_t] = B[b_idx][:]
            flag[b_idx] = True
    for i in range(k + 1, v):
        if not flag[i]:
            x = (i - 1) // k
            e_idx = B[i][x]
            E[e_idx] = B[i][:]
            flag[i] = True
    return E


def build_model(E, v):
    """
    Build round1/round2 sender lists from E.
    Paper Section 4.2:
      Round 1: j ∈ E[i], j ≠ i  → j sends to i
      Round 2: i ∈ E[j], j ≠ i  → j sends to i
    """
    r1 = {i: [j for j in E[i] if j != i] for i in range(v)}
    r2 = {i: [j for j in range(v) if i in E[j] and j != i] for i in range(v)}
    return r1, r2


def verify(B_or_E, v, k, label=""):
    """Verify both SBIBD properties hold."""
    from collections import Counter
    cnt = Counter(x for block in B_or_E for x in block)
    p1 = all(c == k + 1 for c in cnt.values())
    pairs = Counter()
    for block in B_or_E:
        for a in range(len(block)):
            for b in range(a + 1, len(block)):
                pairs[(min(block[a], block[b]), max(block[a], block[b]))] += 1
    p2 = all(c == 1 for c in pairs.values())
    p3 = all(i in B_or_E[i] for i in range(v))  # i ∈ E[i]
    print(f"  [{label}] Each element appears k+1={k+1} times: {'✓' if p1 else '✗'}")
    print(f"  [{label}] Every pair appears exactly once:       {'✓' if p2 else '✗'}")
    print(f"  [{label}] i ∈ E[i] for all i:                   {'✓' if p3 else '✗'}")
    return p1 and p2 and p3


def setup(k):
    """Full setup: build B, reconstruct E, build communication model."""
    B, v = construct_B(k)
    E = reconstruct_E(B, k)
    r1, r2 = build_model(E, v)
    return B, E, v, r1, r2
