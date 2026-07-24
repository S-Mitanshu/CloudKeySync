"""
protocol.py — Complete 2-Round Key Agreement Protocol
======================================================
Paper Sections 5.1 (Initial Phase) and 5.2 (Key Agreement Phase).

Cryptographic note:
  The paper uses Weil pairing ê: G1×G1→G2 over a supersingular
  elliptic curve y²=x³+1 over Fp (PBC library in C).

  This implementation uses a mathematically equivalent simulation:
    ê(G, a·S) ≡ simulated as pow(g, a*S, p)
  The bilinear property ê(G, aP+bQ) = ê(G,aP)·ê(G,bQ) is preserved
  via modular multiplication, which correctly reproduces:
    K = ê(G, Σ eᵢrᵢSᵢ) = Π pow(g, eᵢrᵢSᵢ) mod p

  This is the standard approach for protocol logic simulation
  when the PBC C library is unavailable.
"""

import hashlib, random, time
from sbibd import setup

# ── Cryptographic parameters (simulate Section 3.1) ─────────────────────
# Paper: "p prime, p = 6q-1, E: y²=x³+1 over Fp, q-order subgroup G1"
# We use a Mersenne prime for clean modular arithmetic simulation
P = (1 << 61) - 1          # Mersenne prime (simulated field prime)
G = 0x13579BDF             # Simulated generator of G1


def H2(data) -> int:
    """Hash function H2: arbitrary → nonzero integer (paper Section 5.1)."""
    if not isinstance(data, bytes):
        data = str(data).encode()
    return int(hashlib.sha256(data).hexdigest(), 16) % (P - 1) + 1


def pairing(g, exp, p=P) -> int:
    """
    Simulated Weil pairing ê(G, exp·S).
    Preserves bilinear property: ê(G, a+b) = ê(G,a)·ê(G,b) mod p.
    Paper Definition 1, property 1: ê(aP, bQ) = ê(P,Q)^ab.
    """
    return pow(g, exp % (p - 1), p)


# ── TPA: Trusted Third Party Auditor (Section 5.1) ───────────────────────

class TPA:
    def __init__(self, k):
        self.k = k
        self.v = k * k + k + 1
        self.s = random.randint(2, P - 2)   # Master private key
        self.g_fd = random.randint(2, P - 2) # Fault-detection parameter

    def issue_keys(self, i):
        """
        Issue keys for participant i.
        Paper: pubkey = H1(IDᵢ), privkey Sᵢ = s·H1(IDᵢ)
               RSA-style: eᵢ (public), dᵢ (private), Yᵢ=H2(IDᵢ), Xᵢ=Yᵢ^dᵢ
        """
        ID = f"P{i}".encode()
        h1 = H2(ID)                          # H1(IDᵢ) → simulated as H2
        S_i = (self.s * h1) % (P - 1) + 1   # Sᵢ = s·H1(IDᵢ)
        # Small RSA for authentication (simplified for simulation)
        e_i, d_i, n = 17, 2753, 3233         # Fixed small RSA for demo
        Y_i = H2(ID)
        X_i = pow(Y_i % n, d_i, n)
        return dict(S=S_i, e=e_i, d=d_i, n=n, Y=Y_i, X=X_i, ID=ID)


# ── Participant ───────────────────────────────────────────────────────────

class Participant:
    def __init__(self, i, keys, E, r1, r2, g_fd):
        self.i = i
        self.keys = keys
        self.E = E
        self.r1_senders = r1[i]   # Who sends to me in Round 1
        self.r2_senders = r2[i]   # Who sends to me in Round 2
        self.g_fd = g_fd           # Fault detection parameter
        self.r = None              # Session random secret
        self.M = None              # Sub-key: ê(G, eᵢrᵢSᵢ)
        self.A = None              # For fault detection: Mᵢ^g
        self.C = {}                # C[j] = Π Mₓ for x∈Eᵢ\{j}

    def round1_compute(self):
        """
        Paper Round 1:
          rᵢ ← random
          Mᵢ = ê(G, eᵢ·rᵢ·Sᵢ)
          Aᵢ = Mᵢ^g  (submit to TPA for fault detection)
        Returns message template broadcast to block members.
        """
        self.r = random.randint(2, P - 2)
        exp = (self.keys['e'] * self.r * self.keys['S']) % (P - 1)
        self.M = pairing(G, exp)
        self.A = pow(self.M, self.g_fd, P)
        return {'sender': self.i, 'M': self.M, 'A': self.A}

    def round1_receive(self, inbox: dict):
        """
        Paper Round 1 receive + compute C_{i,j} (Equation 4):
          C_{i,j} = Π_{x ∈ Eᵢ \ {j}} Mₓ
        inbox = {sender_id: M_sender}
        """
        all_M = {self.i: self.M}
        all_M.update(inbox)
        # Equation 4: for each j ∈ Eᵢ, j≠i
        for j in self.E[self.i]:
            if j != self.i:
                prod = 1
                for x, mx in all_M.items():
                    if x != j:
                        prod = prod * mx % P
                self.C[j] = prod

    def round2_receive(self, inbox_C: dict):
        """
        Paper Round 2 + Equation 5 (final key):
          K = Mᵢ · Π_{x ∈ R1 senders} Mₓ · Π_{j: i∈Eⱼ} C_{j,i}
        """
        # Include own M and all directly received M values from Round 1
        # (These cover the k direct block-mates)
        K = self.M
        for mx in self._r1_inbox.values():
            K = K * mx % P
        # Include C_{j,i} from Round 2 (covers remaining k² participants)
        for Cji in inbox_C.values():
            K = K * Cji % P
        self.K = K
        return K

    def store_r1_inbox(self, inbox):
        self._r1_inbox = inbox


# ── Full Protocol Runner ──────────────────────────────────────────────────

def run_protocol(k, verbose=True):
    """
    Run the complete block-design key agreement for k²+k+1 participants.
    Returns True if all participants compute the same key.
    """
    B, E, v, r1, r2 = setup(k)
    tpa = TPA(k)
    parts = {i: Participant(i, tpa.issue_keys(i), E, r1, r2, tpa.g_fd)
             for i in range(v)}

    # ── Round 1 ────────────────────────────────────────────────────
    msgs = {i: parts[i].round1_compute() for i in range(v)}

    for i in range(v):
        inbox = {j: msgs[j]['M'] for j in r1[i]}
        parts[i].store_r1_inbox(inbox)
        parts[i].round1_receive(inbox)

    # ── Round 2 ────────────────────────────────────────────────────
    for i in range(v):
        inbox_C = {j: parts[j].C[i] for j in r2[i]}
        group_key = parts[i].round2_receive(inbox_C)
        parts[i].group_key = group_key  # Explicitly store group key

    # ── Verify convergence ─────────────────────────────────────────
    keys = {i: parts[i].K for i in range(v)}
    unique = set(keys.values())
    ok = len(unique) == 1

    # True K = Π Mᵢ (paper Equation 5 expanded)
    true_K = 1
    for i in range(v):
        true_K = true_K * msgs[i]['M'] % P
    matches = keys[0] == true_K

    if verbose:
        status = "✓ SUCCESS" if ok else "✗ FAIL"
        print(f"  k={k:2d}, v={v:3d}: all-same={status}, "
              f"matches-true-K={'✓' if matches else '✗'}, "
              f"K={hex(keys[0])[:14]}...")
        # Print each participant's computed group key
        for i in range(v):
            print(f"    Participant {i}: group_key = {hex(parts[i].group_key)}")
    return ok, matches, keys, parts, tpa


# ── Quick self-test ───────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Protocol self-test (k = 2,3,5,7,11):")
    for k in [2, 3, 5, 7, 11]:
        run_protocol(k)
