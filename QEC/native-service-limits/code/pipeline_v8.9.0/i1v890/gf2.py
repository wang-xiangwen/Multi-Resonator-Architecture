"""Exact GF(2) linear algebra on rows stored as Python integers (bit c = column c)."""
from __future__ import annotations


def rows_to_ints(rows):
    out = []
    for row in rows:
        value = 0
        for column in row:
            value ^= 1 << int(column)
        out.append(value)
    return out


def popcount(value):
    return int(value).bit_count()


def reduce_rows(rows):
    """Fully reduced row echelon form.  Returns list of (pivot_column, row_bits)."""
    pivots = []
    for row in rows:
        for column, prow in pivots:
            if (row >> column) & 1:
                row ^= prow
        if row == 0:
            continue
        column = row.bit_length() - 1
        pivots = [(c, r ^ row if (r >> column) & 1 else r) for c, r in pivots]
        pivots.append((column, row))
    return pivots


def rank(rows):
    """Rank via a pivot dictionary keyed by leading bit (no back-substitution)."""
    pivots = {}
    for row in rows:
        while row:
            lead = row.bit_length() - 1
            pivot = pivots.get(lead)
            if pivot is None:
                pivots[lead] = row
                break
            row ^= pivot
    return len(pivots)


def solve(rows, rhs):
    """Return x (int bitset) with A x = b, rows given as ints, or None."""
    pivots = []  # (column, row, rhs bit)
    for row, bit in zip(rows, rhs):
        for column, prow, pbit in pivots:
            if (row >> column) & 1:
                row ^= prow
                bit ^= pbit
        if row == 0:
            if bit:
                return None
            continue
        column = row.bit_length() - 1
        new = []
        for c, r, b in pivots:
            if (r >> column) & 1:
                r ^= row
                b ^= bit
            new.append((c, r, b))
        pivots = new + [(column, row, bit)]
    x = 0
    for column, _, bit in pivots:
        if bit:
            x |= 1 << column
    return x


def right_inverse(rows):
    """Columns of R with H R = I (requires full row rank).  Returns list of ints."""
    m = len(rows)
    columns = []
    for k in range(m):
        x = solve(rows, [int(r == k) for r in range(m)])
        if x is None:
            return None
        columns.append(x)
    return columns


def matvec(rows, x):
    """Return (A x) as a list of bits."""
    return [popcount(row & x) & 1 for row in rows]


def kernel_basis(rows, ncols):
    pivots = reduce_rows(list(rows))
    pivot_columns = {c for c, _ in pivots}
    basis = []
    for free in range(ncols):
        if free in pivot_columns:
            continue
        vector = 1 << free
        for column, row in pivots:
            if (row >> free) & 1:
                vector |= 1 << column
        basis.append(vector)
    return basis


def min_weight(basis):
    """Exhaustive Gray-code enumeration of all nonzero words of span(basis)."""
    k = len(basis)
    if k == 0:
        return None, 0
    word, best, count = 0, None, 0
    for step in range(1, 1 << k):
        bit = (step & -step).bit_length() - 1
        word ^= basis[bit]
        weight = popcount(word)
        count += 1
        if word and (best is None or weight < best):
            best = weight
    return best, count
