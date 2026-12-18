"""Zero-dependency ISO/IEC 18004 QR Code SVG generator (Byte mode, ECC Level M)."""

from __future__ import annotations

import html

# (version): (total_codewords, ec_per_block, num_g1_blocks, g1_data_cw, num_g2_blocks, g2_data_cw)
_LEVEL_M_SPECS: dict[int, tuple[int, int, int, int, int, int]] = {
    1: (26, 10, 1, 16, 0, 0),
    2: (44, 16, 1, 28, 0, 0),
    3: (70, 26, 1, 44, 0, 0),
    4: (100, 18, 2, 32, 0, 0),
    5: (134, 24, 2, 43, 0, 0),
    6: (172, 16, 4, 27, 0, 0),
    7: (196, 18, 4, 31, 0, 0),
    8: (242, 22, 2, 38, 2, 39),
    9: (292, 22, 3, 36, 2, 37),
    10: (346, 26, 4, 43, 1, 44),
}

_ALIGNMENT_CENTERS: dict[int, tuple[int, ...]] = {
    1: (),
    2: (6, 18),
    3: (6, 22),
    4: (6, 26),
    5: (6, 30),
    6: (6, 34),
    7: (6, 22, 38),
    8: (6, 24, 42),
    9: (6, 26, 46),
    10: (6, 28, 50),
}

_REMAINDER_BITS: dict[int, int] = {
    1: 0,
    2: 7,
    3: 7,
    4: 7,
    5: 7,
    6: 7,
    7: 0,
    8: 0,
    9: 0,
    10: 0,
}


def _gf_tables() -> tuple[list[int], list[int]]:
    exp = [0] * 512
    log = [0] * 256
    x = 1
    for i in range(255):
        exp[i] = x
        log[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    return exp, log


_GF_EXP, _GF_LOG = _gf_tables()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        factor = [1, _GF_EXP[i]]
        nxt = [0] * (len(poly) + 1)
        for idx_a, ca in enumerate(poly):
            for idx_b, cb in enumerate(factor):
                nxt[idx_a + idx_b] ^= _gf_mul(ca, cb)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_count: int) -> list[int]:
    gen = _rs_generator_poly(ec_count)
    buf = list(data) + [0] * ec_count
    for i in range(len(data)):
        coef = buf[i]
        if coef != 0:
            for j in range(len(gen)):
                buf[i + j] ^= _gf_mul(gen[j], coef)
    return buf[len(data) :]


def _append_bits(bits: list[int], value: int, length: int) -> None:
    for shift in range(length - 1, -1, -1):
        bits.append((value >> shift) & 1)


def _choose_version(byte_len: int) -> int:
    for version, (_, _, g1_b, g1_c, g2_b, g2_c) in _LEVEL_M_SPECS.items():
        total_data_cw = g1_b * g1_c + g2_b * g2_c
        count_bits = 8 if version <= 9 else 16
        needed_bits = 4 + count_bits + byte_len * 8
        if needed_bits <= total_data_cw * 8:
            return version
    raise ValueError("Payload is too long for QR Version 1-10 Level M.")


def _encode_codewords(payload: bytes) -> tuple[int, list[int]]:
    version = _choose_version(len(payload))
    _, ec_per_block, g1_b, g1_c, g2_b, g2_c = _LEVEL_M_SPECS[version]
    total_data_cw = g1_b * g1_c + g2_b * g2_c
    capacity_bits = total_data_cw * 8

    bits: list[int] = []
    _append_bits(bits, 0b0100, 4)  # Byte mode
    count_bits = 8 if version <= 9 else 16
    _append_bits(bits, len(payload), count_bits)
    for byte_val in payload:
        _append_bits(bits, byte_val, 8)

    # Terminator and byte boundary padding
    term_len = min(4, capacity_bits - len(bits))
    bits.extend([0] * term_len)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_cw = [
        sum(bits[i + b] << (7 - b) for b in range(8))
        for i in range(0, len(bits), 8)
    ]
    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(data_cw) < total_data_cw:
        data_cw.append(pad_bytes[pad_idx & 1])
        pad_idx += 1

    # Split into RS blocks and compute EC codewords
    data_blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []
    offset = 0
    for _ in range(g1_b):
        blk = data_cw[offset : offset + g1_c]
        offset += g1_c
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_per_block))
    for _ in range(g2_b):
        blk = data_cw[offset : offset + g2_c]
        offset += g2_c
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_per_block))

    interleaved: list[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for idx in range(max_data_len):
        for blk in data_blocks:
            if idx < len(blk):
                interleaved.append(blk[idx])
    for idx in range(ec_per_block):
        for blk in ec_blocks:
            interleaved.append(blk[idx])

    final_bits: list[int] = []
    for cw in interleaved:
        _append_bits(final_bits, cw, 8)
    final_bits.extend([0] * _REMAINDER_BITS[version])
    return version, final_bits


def _draw_finder(grid: list[list[int]], fixed: list[list[bool]], r0: int, c0: int) -> None:
    size = len(grid)
    for dr in range(-1, 8):
        for dc in range(-1, 8):
            r, c = r0 + dr, c0 + dc
            if not (0 <= r < size and 0 <= c < size):
                continue
            fixed[r][c] = True
            if dr in (-1, 7) or dc in (-1, 7):
                grid[r][c] = 0
            elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                grid[r][c] = 1
            else:
                grid[r][c] = 0


def _draw_alignment(grid: list[list[int]], fixed: list[list[bool]], cr: int, cc: int) -> None:
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            r, c = cr + dr, cc + dc
            fixed[r][c] = True
            if abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0):
                grid[r][c] = 1
            else:
                grid[r][c] = 0


def _reserve_format_area(fixed: list[list[bool]]) -> None:
    size = len(fixed)
    for i in range(9):
        if i != 6:
            fixed[8][i] = True
            fixed[i][8] = True
    for i in range(8):
        fixed[8][size - 1 - i] = True
    for i in range(7):
        fixed[size - 1 - i][8] = True


def _format_bits(mask_id: int) -> int:
    # ECC Level M -> 00
    data = (0b00 << 3) | mask_id
    rem = data << 10
    gen = 0b10100110111
    for shift in range(14, 9, -1):
        if rem & (1 << shift):
            rem ^= gen << (shift - 10)
    return ((data << 10) | rem) ^ 0b101010000010010


def _apply_format(grid: list[list[int]], mask_id: int) -> None:
    size = len(grid)
    bits = _format_bits(mask_id)
    coords_a = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    coords_b = [
        (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
        (size - 5, 8), (size - 6, 8), (size - 7, 8),
        (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
        (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
    ]
    for idx in range(15):
        bit = (bits >> (14 - idx)) & 1
        ra, ca = coords_a[idx]
        rb, cb = coords_b[idx]
        grid[ra][ca] = bit
        grid[rb][cb] = bit


def _mask_bit(mask_id: int, r: int, c: int) -> bool:
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask_id == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _penalty(grid: list[list[int]]) -> int:
    size = len(grid)
    score = 0

    # Rule 1: runs of 5+ same color
    for r in range(size):
        run = 1
        for c in range(1, size):
            if grid[r][c] == grid[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    for c in range(size):
        run = 1
        for r in range(1, size):
            if grid[r][c] == grid[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)

    # Rule 2: 2x2 blocks
    for r in range(size - 1):
        for c in range(size - 1):
            v = grid[r][c]
            if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                score += 3

    # Rule 3: finder-like 1:1:3:1:1 patterns
    p1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    p2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
    for r in range(size):
        row = grid[r]
        for c in range(size - 10):
            seg = row[c : c + 11]
            if seg == p1 or seg == p2:
                score += 40
    for c in range(size):
        col = [grid[r][c] for r in range(size)]
        for r in range(size - 10):
            seg = col[r : r + 11]
            if seg == p1 or seg == p2:
                score += 40

    # Rule 4: balance of dark modules
    dark = sum(sum(row) for row in grid)
    total = size * size
    pct = (dark * 100) / total
    score += int(min(abs(int(pct // 5) * 5 - 50), abs(int((pct + 4.999) // 5) * 5 - 50)) // 5) * 10
    return score


def generate_qr_matrix(text: str) -> list[list[bool]]:
    """Encode UTF-8 text into a standard QR matrix (list of boolean rows)."""
    version, bit_stream = _encode_codewords(text.encode("utf-8"))
    size = version * 4 + 17
    base_grid = [[0] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    _draw_finder(base_grid, fixed, 0, 0)
    _draw_finder(base_grid, fixed, 0, size - 7)
    _draw_finder(base_grid, fixed, size - 7, 0)

    centers = _ALIGNMENT_CENTERS[version]
    for cr in centers:
        for cc in centers:
            if not fixed[cr][cc]:
                _draw_alignment(base_grid, fixed, cr, cc)

    for i in range(8, size - 8):
        fixed[6][i] = True
        fixed[i][6] = True
        val = 1 if i % 2 == 0 else 0
        base_grid[6][i] = val
        base_grid[i][6] = val

    # Dark module
    fixed[4 * version + 9][8] = True
    base_grid[4 * version + 9][8] = 1

    _reserve_format_area(fixed)

    # Zig-zag data placement
    bit_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not fixed[r][c]:
                    base_grid[r][c] = bit_stream[bit_idx] if bit_idx < len(bit_stream) else 0
                    bit_idx += 1
        upward = not upward
        col -= 2

    best_grid: list[list[int]] | None = None
    best_score: int | None = None
    for mask_id in range(8):
        cand = [
            [
                base_grid[r][c] ^ (1 if (not fixed[r][c] and _mask_bit(mask_id, r, c)) else 0)
                for c in range(size)
            ]
            for r in range(size)
        ]
        _apply_format(cand, mask_id)
        sc = _penalty(cand)
        if best_score is None or sc < best_score:
            best_score = sc
            best_grid = cand

    assert best_grid is not None
    return [[bool(cell) for cell in row] for row in best_grid]


def render_qr_svg(
    text: str,
    *,
    pixel_size: int = 128,
    dark_color: str = "#0f172a",
    light_color: str = "#ffffff",
    label: str = "Certificate verification QR code",
) -> str:
    """Render a crisp vector QR SVG with standard 4-module quiet zone."""
    matrix = generate_qr_matrix(text)
    dim = len(matrix)
    quiet = 4
    total_units = dim + quiet * 2

    paths: list[str] = []
    for r, row in enumerate(matrix):
        c = 0
        while c < dim:
            if row[c]:
                start = c
                while c < dim and row[c]:
                    c += 1
                paths.append(f"M{start + quiet},{r + quiet}h{c - start}v1h-{c - start}z")
            else:
                c += 1

    path_d = "".join(paths)
    escaped_label = html.escape(label, quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_units} {total_units}" '
        f'width="{pixel_size}" height="{pixel_size}" role="img" aria-label="{escaped_label}" '
        f'shape-rendering="crispEdges">'
        f'<rect width="{total_units}" height="{total_units}" fill="{light_color}"/>'
        f'<path d="{path_d}" fill="{dark_color}"/>'
        f"</svg>"
    )
