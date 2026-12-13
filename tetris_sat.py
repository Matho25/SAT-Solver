#!/usr/bin/env python3
"""
Offline Tetris -> SAT (CNF) -> Glucose -> decoded solution.
"""
import os
import subprocess
import sys
from argparse import ArgumentParser

# --------------------------------------------------------------------------
# Pieces
# --------------------------------------------------------------------------

BASE = {
    # letter: (box size, cells of rotation 0 as (row, col))
    "I": (4, [(1, 0), (1, 1), (1, 2), (1, 3)]),
    "O": (2, [(0, 0), (0, 1), (1, 0), (1, 1)]),
    "T": (3, [(0, 1), (1, 0), (1, 1), (1, 2)]),
    "S": (3, [(0, 1), (0, 2), (1, 0), (1, 1)]),
    "Z": (3, [(0, 0), (0, 1), (1, 1), (1, 2)]),
    "J": (3, [(0, 0), (1, 0), (1, 1), (1, 2)]),
    "L": (3, [(0, 2), (1, 0), (1, 1), (1, 2)]),
}


def rotations(letter):
    """List of rotation states; each is a tuple of (row, col) offsets in the box."""
    n, cells = BASE[letter]
    if letter == "O":
        return [tuple(sorted(cells))]
    out, cur = [], cells
    for _ in range(4):
        out.append(tuple(sorted(cur)))
        cur = [(c, n - 1 - r) for r, c in cur]  # clockwise turn inside the box
    return out


# --------------------------------------------------------------------------
# Instance
# --------------------------------------------------------------------------

def read_instance(path):
    with open(path) as f:
        lines = [l.rstrip("\n") for l in f if l.strip() and not l.lstrip().startswith("%")]
    W, H = map(int, lines[0].split())
    rows = [l.strip() for l in lines[1:1 + H]]
    if len(rows) != H or any(len(r) != W or set(r) - set(".#") for r in rows):
        sys.exit(f"bad board: expected {H} rows of {W} chars from '.#'")
    board = [[ch == "#" for ch in r] for r in rows]
    pieces = [ch for l in lines[1 + H:] for ch in l.upper() if not ch.isspace()]
    if set(pieces) - set(BASE):
        sys.exit(f"unknown pieces: {set(pieces) - set(BASE)}")
    # A real game never shows a full row; remove any, as the game would.
    keep = [r for r in board if not all(r)]
    board = [[False] * W for _ in range(H - len(keep))] + keep
    return W, H, board, pieces


# --------------------------------------------------------------------------
# CNF builder
# --------------------------------------------------------------------------

class CNF:
    def __init__(self):
        self.nvars = 0
        self.clauses = []

    def var(self):
        self.nvars += 1
        return self.nvars

    def add(self, clause):
        self.clauses.append(list(clause))

    def iff_or(self, y, xs):
        """y <-> OR(xs)"""
        self.add([-y] + list(xs))
        for x in xs:
            self.add([-x, y])

    def iff_and(self, y, xs):
        """y <-> AND(xs)"""
        self.add([y] + [-x for x in xs])
        for x in xs:
            self.add([-y, x])

    def exactly_one(self, xs):
        """at least one + at most one (sequential counter, Sinz 2005)"""
        self.add(xs)
        if len(xs) < 2:
            return
        s = [self.var() for _ in xs[:-1]]
        self.add([-xs[0], s[0]])
        for i in range(1, len(xs) - 1):
            self.add([-xs[i], s[i]])
            self.add([-s[i - 1], s[i]])
            self.add([-xs[i], -s[i - 1]])
        self.add([-xs[-1], -s[-1]])

    def dimacs(self, path):
        with open(path, "w") as f:
            f.write(f"p cnf {self.nvars} {len(self.clauses)}\n")
            for c in self.clauses:
                f.write(" ".join(map(str, c)) + " 0\n")


# --------------------------------------------------------------------------
# Encoding
# --------------------------------------------------------------------------

def placements(letter, W, H):
    """All in-board states (rot, x, y) -> set of absolute cells (row, col).
    (x, y) is the top-left corner of the bounding box, so rotating keeps it."""
    rots = rotations(letter)
    n = BASE[letter][0]
    res = {}
    for r, shape in enumerate(rots):
        for y in range(-n, H):
            for x in range(-n, W):
                cells = frozenset((y + dr, x + dc) for dr, dc in shape)
                if all(0 <= rr < H and 0 <= cc < W for rr, cc in cells):
                    res[(r, x, y)] = cells
    return res, len(rots)


def encode(W, H, board, pieces):
    cnf = CNF()
    N = len(pieces)
    # occ[t][row][col]: cell filled before piece t is dropped (t = 0..N)
    occ = [[[cnf.var() for _ in range(W)] for _ in range(H)] for _ in range(N + 1)]
    for r in range(H):
        for c in range(W):
            cnf.add([occ[0][r][c] if board[r][c] else -occ[0][r][c]])
    # goal: board empty at the end
    for r in range(H):
        for c in range(W):
            cnf.add([-occ[N][r][c]])

    meta = []  # for decoding: per piece, list of (place var, cells)
    for t, letter in enumerate(pieces):
        O = occ[t]
        states, nrot = placements(letter, W, H)

        # ---- reachability: R[(r,x,y)] = "piece can be moved to this state" ----
        # No move goes up, so process anchor rows top-down. Inside one row the
        # moves are left/right/rotate; we iterate K = #states-in-row steps, which
        # is enough for any simple path. Only the "->" direction is needed:
        # a true R-variable must be justified, a false one costs nothing.
        by_row = {}
        for st in states:
            by_row.setdefault(st[2], []).append(st)
        reach = {}
        for y in sorted(by_row):
            row = by_row[y]
            cur = {}
            for st in row:
                v = cnf.var()
                cur[st] = v
                for (rr, cc) in states[st]:
                    cnf.add([-v, -O[rr][cc]])  # must be free
                spawn = min(rr for rr, _ in states[st]) == 0
                above = (st[0], st[1], y - 1)
                if not spawn:
                    cnf.add([-v] + ([reach[above]] if above in reach else []))
            for _ in range(len(row) - 1):
                nxt = {}
                for st in row:
                    r, x, _y = st
                    nbrs = [(r, x - 1, y), (r, x + 1, y)]
                    if nrot > 1:
                        nbrs += [((r + 1) % nrot, x, y), ((r - 1) % nrot, x, y)]
                    v = cnf.var()
                    nxt[st] = v
                    for (rr, cc) in states[st]:
                        cnf.add([-v, -O[rr][cc]])
                    cnf.add([-v, cur[st]] + [cur[q] for q in nbrs if q in cur])
                cur = nxt
            reach.update(cur)

        # ---- final placement: one cell-set, reached and grounded ----
        by_cells = {}
        for st, cells in states.items():
            by_cells.setdefault(cells, []).append(st)
        places = []
        for cells, sts in by_cells.items():
            p = cnf.var()
            places.append((p, cells))
            cnf.add([-p] + [reach[s] for s in sts])
            below = [(rr + 1, cc) for rr, cc in cells if (rr + 1, cc) not in cells]
            if all(rr < H for rr, _ in below):  # not on the floor
                cnf.add([-p] + [O[rr][cc] for rr, cc in below])
        cnf.exactly_one([p for p, _ in places])
        meta.append(places)

        # ---- board after locking ----
        cover = {}
        for p, cells in places:
            for cell in cells:
                cover.setdefault(cell, []).append(p)
        mid = [[cnf.var() for _ in range(W)] for _ in range(H)]
        for r in range(H):
            for c in range(W):
                cnf.iff_or(mid[r][c], [O[r][c]] + cover.get((r, c), []))
        full = [cnf.var() for _ in range(H)]
        for r in range(H):
            cnf.iff_and(full[r], mid[r])

        # ---- line clearing ----
        # cnt[r][k]: exactly k full rows strictly below row r (k <= 4: only rows
        # the piece touched can be full, and it spans at most 4 rows).
        K = 4
        cnt = [[None] * (K + 1) for _ in range(H)]
        for k in range(K + 1):
            cnt[H - 1][k] = cnf.var()
            cnf.add([cnt[H - 1][k]] if k == 0 else [-cnt[H - 1][k]])
        for r in range(H - 2, -1, -1):
            f = full[r + 1]
            for k in range(K + 1):
                v = cnf.var()
                cnt[r][k] = v
                a = cnf.var()  # cnt[r+1][k] & ~f
                cnf.add([-a, cnt[r + 1][k]]); cnf.add([-a, -f])
                cnf.add([a, -cnt[r + 1][k], f])
                terms = [a]
                if k > 0:
                    b = cnf.var()  # cnt[r+1][k-1] & f
                    cnf.add([-b, cnt[r + 1][k - 1]]); cnf.add([-b, f])
                    cnf.add([b, -cnt[r + 1][k - 1], -f])
                    terms.append(b)
                cnf.iff_or(v, terms)
        # new[r'][c] <-> OR over rows r with r + k = r', row r not full, mid[r][c]
        nxt = occ[t + 1]
        for r2 in range(H):
            for c in range(W):
                terms = []
                for k in range(K + 1):
                    r = r2 - k
                    if r < 0:
                        continue
                    g = cnf.var()  # g <-> cnt[r][k] & mid[r][c] & ~full[r]
                    cnf.add([-g, cnt[r][k]]); cnf.add([-g, mid[r][c]]); cnf.add([-g, -full[r]])
                    cnf.add([g, -cnt[r][k], -mid[r][c], full[r]])
                    terms.append(g)
                cnf.iff_or(nxt[r2][c], terms)
    return cnf, occ, meta


# --------------------------------------------------------------------------
# Solver + decoding (same interface as the sliding-puzzle template)
# --------------------------------------------------------------------------

def load_instance(input_file_name):
    # read the input instance: board width/height, the board, the piece sequence
    return read_instance(input_file_name)


def call_solver(cnf, output_name, solver_name, verbosity):
    # print CNF into the output file in DIMACS format
    cnf.dimacs(output_name)
    # call the solver and return the output ('./' only for a bare name, as in the template)
    solver = solver_name if os.sep in solver_name else "./" + solver_name
    return subprocess.run([solver, "-model", "-verb=" + str(verbosity), output_name],
                          stdout=subprocess.PIPE)


def show(board, cells=(), letter="X"):
    cells = set(cells)
    return "\n".join(
        "|" + "".join(letter if (r, c) in cells else ("#" if board[r][c] else ".")
                      for c in range(len(board[0]))) + "|"
        for r in range(len(board)))


def print_result(result, instance, occ, meta):
    W, H, board, pieces = instance
    out = result.stdout.decode("utf-8")
    print(out)                          # raw solver output

    # returncode for SAT is 10, for UNSAT is 20
    if result.returncode == 20:
        print("UNSAT: the board cannot be cleared with this piece sequence.")
        return
    if result.returncode != 10:
        print("Solver did not finish (return code %d)." % result.returncode)
        return

    # parse the model: lines starting with 'v', ending with 0
    model = set()
    for line in out.split("\n"):
        if line.startswith("v"):
            model.update(int(v) for v in line.split()[1:] if int(v) > 0)

    print()
    print("##################################################################")
    print("##############[ Human readable result of the Tetris ]#############")
    print("##################################################################")
    print()

    # decode: which placement each piece got, and the board before it
    for t, (letter, places) in enumerate(zip(pieces, meta)):
        cells = sorted(next(cs for p, cs in places if p in model))
        state = [[occ[t][r][c] in model for c in range(W)] for r in range(H)]
        print("Piece %d: %s at %s" % (t + 1, letter, cells))
        print(show(state, cells, letter))
        print()
    final = [[occ[len(pieces)][r][c] in model for c in range(W)] for r in range(H)]
    print("Final board:")
    print(show(final))


if __name__ == "__main__":

    parser = ArgumentParser()
    parser.add_argument("-i", "--input", default="input.in", type=str,
                        help="The instance file.")
    parser.add_argument("-o", "--output", default="formula.cnf", type=str,
                        help="Output file for the DIMACS format (i.e. the CNF formula).")
    parser.add_argument("-s", "--solver", default="glucose-syrup", type=str,
                        help="The SAT solver to be used.")
    parser.add_argument("-v", "--verb", default=1, type=int, choices=range(0, 2),
                        help="Verbosity of the SAT solver used.")
    args = parser.parse_args()

    # get the input instance
    instance = load_instance(args.input)

    # encode the problem to create CNF formula
    cnf, occ, meta = encode(*instance)

    # call the SAT solver and get the result
    result = call_solver(cnf, args.output, args.solver, args.verb)

    # interpret the result and print it in a human-readable format
    print_result(result, instance, occ, meta)
