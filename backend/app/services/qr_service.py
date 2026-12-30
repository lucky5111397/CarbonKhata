"""Pure-Python local ISO/IEC 18004 QR Code encoder (Byte mode, ECC level M, Versions 1-10).

Zero external dependencies and zero network calls.
Generates deterministic module matrices and compact vector SVG strings suitable
for on-screen rendering and vector PDF embedding without any external libraries.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# GF(256) arithmetic (primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 = 0x11D)
# ---------------------------------------------------------------------------

_GF_EXP: List[int] = [0] * 512
_GF_LOG: List[int] = [0] * 256


def _init_gf_tables() -> None:
    x = 1
    for i in range(255):
        _GF_EXP[i] = x
        _GF_LOG[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        _GF_EXP[i] = _GF_EXP[i - 255]


_init_gf_tables()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(ec_len: int) -> List[int]:
    """Compute Reed-Solomon generator polynomial of degree ec_len (highest degree first)."""
    poly = [1]
    for i in range(ec_len):
        factor = [1, _GF_EXP[i]]
        result = [0] * (len(poly) + 1)
        for j, a in enumerate(poly):
            for k, b in enumerate(factor):
                result[j + k] ^= _gf_mul(a, b)
        poly = result
    return poly


def _rs_encode(data: List[int], ec_len: int) -> List[int]:
    """Compute ec_len Reed-Solomon error correction bytes for data."""
    gen = _rs_generator_poly(ec_len)
    buf = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = buf[i]
        if coef != 0:
            for j in range(1, len(gen)):
                buf[i + j] ^= _gf_mul(gen[j], coef)
    return buf[len(data) :]


# ---------------------------------------------------------------------------
# ISO/IEC 18004 Table specs — ECC level M, Versions 1..10
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _VersionSpec:
    version: int
    total_data_cw: int
    ec_cw_per_block: int
    g1_blocks: int
    g1_data_cw: int
    g2_blocks: int
    g2_data_cw: int
    alignment_centers: Tuple[int, ...]

    @property
    def size(self) -> int:
        return 21 + 4 * (self.version - 1)

    @property
    def count_bits(self) -> int:
        return 8 if self.version <= 9 else 16

    @property
    def max_bytes(self) -> int:
        return (self.total_data_cw * 8 - 4 - self.count_bits) // 8


_VERSION_SPECS_M: Tuple[_VersionSpec, ...] = (
    _VersionSpec(1, 16, 10, 1, 16, 0, 0, ()),
    _VersionSpec(2, 28, 16, 1, 28, 0, 0, (6, 18)),
    _VersionSpec(3, 44, 26, 1, 44, 0, 0, (6, 22)),
    _VersionSpec(4, 64, 18, 2, 32, 0, 0, (6, 26)),
    _VersionSpec(5, 86, 24, 2, 43, 0, 0, (6, 30)),
    _VersionSpec(6, 108, 16, 4, 27, 0, 0, (6, 34)),
    _VersionSpec(7, 124, 18, 4, 31, 0, 0, (6, 22, 38)),
    _VersionSpec(8, 154, 22, 2, 38, 2, 39, (6, 24, 42)),
    _VersionSpec(9, 182, 22, 3, 36, 2, 37, (6, 26, 46)),
    _VersionSpec(10, 216, 26, 4, 43, 1, 44, (6, 28, 50)),
)

# Format info: ECC level M indicator is 0b00; BCH(15,5) poly 0x537; XOR mask 0x5412.
_FORMAT_ECC_M = 0b00
_FORMAT_BCH_POLY = 0x537
_FORMAT_XOR_MASK = 0x5412

# Version info (v >= 7): BCH(18,6) poly 0x1F25.
_VERSION_BCH_POLY = 0x1F25

MAX_QR_BYTES = _VERSION_SPECS_M[-1].max_bytes  # 213 bytes


def _bch_remainder(value: int, poly: int, poly_deg: int) -> int:
    rem = value
    top = 1 << poly_deg
    while rem.bit_length() > poly_deg:
        shift = rem.bit_length() - (poly_deg + 1)
        rem ^= poly << shift
    return rem & (top - 1)


def compute_format_bits_m(mask_id: int) -> int:
    """Return 15-bit ISO/IEC 18004 format information word for ECC level M and mask_id (0..7)."""
    if not 0 <= mask_id <= 7:
        raise ValueError(f"mask_id must be in 0..7, got {mask_id}")
    data5 = (_FORMAT_ECC_M << 3) | mask_id
    raw = (data5 << 10) | _bch_remainder(data5 << 10, _FORMAT_BCH_POLY, 10)
    return raw ^ _FORMAT_XOR_MASK


def compute_version_bits(version: int) -> int:
    """Return 18-bit ISO/IEC 18004 version information word for version >= 7."""
    if version < 7:
        raise ValueError(f"Version info applies only to versions >= 7, got {version}")
    return (version << 12) | _bch_remainder(version << 12, _VERSION_BCH_POLY, 12)


# ---------------------------------------------------------------------------
# Bit encoding & block interleaving
# ---------------------------------------------------------------------------


def _select_spec(byte_len: int) -> _VersionSpec:
    if byte_len <= 0:
        raise ValueError("QR payload must be non-empty.")
    for spec in _VERSION_SPECS_M:
        if byte_len <= spec.max_bytes:
            return spec
    raise ValueError(
        f"QR payload too large ({byte_len} bytes); maximum supported capacity is {MAX_QR_BYTES} bytes (Version 10, ECC M)."
    )


def _encode_data_codewords(payload: bytes, spec: _VersionSpec) -> List[int]:
    bits: List[int] = []

    def append_bits(val: int, count: int) -> None:
        for i in range(count - 1, -1, -1):
            bits.append((val >> i) & 1)

    # Byte mode indicator = 0100
    append_bits(0b0100, 4)
    # Character count indicator (8 bits for v1..9, 16 bits for v10)
    append_bits(len(payload), spec.count_bits)
    # Data bytes
    for b in payload:
        append_bits(b, 8)

    capacity_bits = spec.total_data_cw * 8
    # Terminator (up to 4 zero bits)
    terminator_len = min(4, capacity_bits - len(bits))
    bits.extend([0] * terminator_len)
    # Pad to byte boundary
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords: List[int] = []
    for i in range(0, len(bits), 8):
        val = 0
        for b in bits[i : i + 8]:
            val = (val << 1) | b
        codewords.append(val)

    # Alternating pad bytes 0xEC, 0x11
    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(codewords) < spec.total_data_cw:
        codewords.append(pad_bytes[pad_idx])
        pad_idx ^= 1

    return codewords


def _interleave_codewords(data_cw: List[int], spec: _VersionSpec) -> List[int]:
    data_blocks: List[List[int]] = []
    ec_blocks: List[List[int]] = []
    offset = 0

    for _ in range(spec.g1_blocks):
        blk = data_cw[offset : offset + spec.g1_data_cw]
        offset += spec.g1_data_cw
        data_blocks.append(blk)
        ec_blocks.append(_rs_encode(blk, spec.ec_cw_per_block))

    for _ in range(spec.g2_blocks):
        blk = data_cw[offset : offset + spec.g2_data_cw]
        offset += spec.g2_data_cw
        data_blocks.append(blk)
        ec_blocks.append(_rs_encode(blk, spec.ec_cw_per_block))

    if offset != len(data_cw):
        raise AssertionError("Data codeword block partitioning mismatch.")

    result: List[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for i in range(max_data_len):
        for blk in data_blocks:
            if i < len(blk):
                result.append(blk[i])
    for i in range(spec.ec_cw_per_block):
        for ec in ec_blocks:
            result.append(ec[i])
    return result


# ---------------------------------------------------------------------------
# Matrix construction, masking & penalty scoring
# ---------------------------------------------------------------------------


def _build_base_matrix(spec: _VersionSpec) -> Tuple[List[List[bool]], List[List[bool]]]:
    size = spec.size
    modules: List[List[bool]] = [[False] * size for _ in range(size)]
    is_func: List[List[bool]] = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, dark: bool) -> None:
        modules[r][c] = dark
        is_func[r][c] = True

    # Finder patterns + 1-module white separator
    def place_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    dark = in_outer and (on_border or in_center)
                    set_func(r, c, dark)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    # Timing patterns (row 6 and col 6)
    for i in range(8, size - 8):
        dark = (i % 2) == 0
        set_func(6, i, dark)
        set_func(i, 6, dark)

    # Alignment patterns (5x5), skipping finder corners
    centers = spec.alignment_centers
    if centers:
        last = len(centers) - 1
        for i, cr in enumerate(centers):
            for j, cc in enumerate(centers):
                if (i == 0 and j == 0) or (i == 0 and j == last) or (i == last and j == 0):
                    continue
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        dist = max(abs(dr), abs(dc))
                        set_func(cr + dr, cc + dc, dist != 1)

    # Dark module at (4*version + 9, 8)
    set_func(size - 8, 8, True)

    # Reserve format info modules (written per mask candidate)
    for i in range(9):
        if i != 6:
            set_func(8, i, False)
            set_func(i, 8, False)
    for i in range(8):
        set_func(8, size - 1 - i, False)
    for i in range(7):
        set_func(size - 1 - i, 8, False)

    # Version info modules (versions >= 7)
    if spec.version >= 7:
        vbits = compute_version_bits(spec.version)
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            a = size - 11 + (i % 3)
            b = i // 3
            set_func(a, b, bit)
            set_func(b, a, bit)

    return modules, is_func


def _place_codewords(
    modules: List[List[bool]],
    is_func: List[List[bool]],
    codewords: List[int],
) -> None:
    size = len(modules)
    bit_idx = 0
    total_bits = len(codewords) * 8

    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        row_range = range(size - 1, -1, -1) if upward else range(size)
        for row in row_range:
            for dc in (0, 1):
                c = col - dc
                if not is_func[row][c]:
                    if bit_idx < total_bits:
                        cw = codewords[bit_idx >> 3]
                        dark = bool((cw >> (7 - (bit_idx & 7))) & 1)
                        bit_idx += 1
                    else:
                        dark = False
                    modules[row][c] = dark
        upward = not upward
        col -= 2

    if bit_idx != total_bits:
        raise AssertionError(f"Not all codeword bits placed ({bit_idx}/{total_bits}).")


def _mask_condition(mask_id: int, r: int, c: int) -> bool:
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
    if mask_id == 7:
        return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0
    raise ValueError(f"Invalid mask_id: {mask_id}")


def _write_format_bits(modules: List[List[bool]], mask_id: int) -> None:
    size = len(modules)
    fbits = compute_format_bits_m(mask_id)

    def bit(pos: int) -> bool:
        return bool((fbits >> pos) & 1)

    # Copy 1: top-left around finder
    tl_row_coords = (
        (8, 0),
        (8, 1),
        (8, 2),
        (8, 3),
        (8, 4),
        (8, 5),
        (8, 7),
        (8, 8),
    )
    for idx, (r, c) in enumerate(tl_row_coords):
        modules[r][c] = bit(14 - idx)

    tl_col_coords = (
        (7, 8),
        (5, 8),
        (4, 8),
        (3, 8),
        (2, 8),
        (1, 8),
        (0, 8),
    )
    for idx, (r, c) in enumerate(tl_col_coords):
        modules[r][c] = bit(6 - idx)

    # Copy 2: bottom-left vertical & top-right horizontal
    for i in range(7):
        modules[size - 1 - i][8] = bit(14 - i)
    for i in range(8):
        modules[8][size - 8 + i] = bit(7 - i)


def _apply_mask_copy(
    base_modules: List[List[bool]],
    is_func: List[List[bool]],
    mask_id: int,
) -> List[List[bool]]:
    size = len(base_modules)
    candidate = [row[:] for row in base_modules]
    for r in range(size):
        for c in range(size):
            if not is_func[r][c] and _mask_condition(mask_id, r, c):
                candidate[r][c] = not candidate[r][c]
    _write_format_bits(candidate, mask_id)
    return candidate


def _penalty_line_runs_and_finder(line: List[bool]) -> int:
    penalty = 0
    # Rule 1: runs of 5+ identical modules
    run_len = 1
    prev = line[0]
    for cell in line[1:]:
        if cell == prev:
            run_len += 1
        else:
            if run_len >= 5:
                penalty += 3 + (run_len - 5)
            prev = cell
            run_len = 1
    if run_len >= 5:
        penalty += 3 + (run_len - 5)

    # Rule 3: finder-like pattern 1011101 with 4 light modules on either side
    n = len(line)
    # 1 = dark, 0 = light
    pat_a = (False, False, False, False, True, False, True, True, True, False, True)
    pat_b = (True, False, True, True, True, False, True, False, False, False, False)
    for i in range(n - 10):
        seg = tuple(line[i : i + 11])
        if seg == pat_a or seg == pat_b:
            penalty += 40
    return penalty


def _compute_penalty(matrix: List[List[bool]]) -> int:
    size = len(matrix)
    penalty = 0

    # Rules 1 & 3 across rows and columns
    for r in range(size):
        penalty += _penalty_line_runs_and_finder(matrix[r])
    for c in range(size):
        col = [matrix[r][c] for r in range(size)]
        penalty += _penalty_line_runs_and_finder(col)

    # Rule 2: 2x2 solid blocks
    for r in range(size - 1):
        row0 = matrix[r]
        row1 = matrix[r + 1]
        for c in range(size - 1):
            val = row0[c]
            if row0[c + 1] == val and row1[c] == val and row1[c + 1] == val:
                penalty += 3

    # Rule 4: dark module ratio deviation from 50%
    dark = sum(1 for row in matrix for cell in row if cell)
    total = size * size
    k = (abs(dark * 20 - total * 10)) // total
    penalty += k * 10
    return penalty


# ---------------------------------------------------------------------------
# Public API & SVG renderer
# ---------------------------------------------------------------------------


def encode_qr(
    data: str,
    *,
    module_size: int = 4,
    border: int = 4,
) -> Dict[str, Any]:
    """Encode UTF-8 text into a deterministic QR code matrix + SVG (ECC level M, v1-10)."""
    if not isinstance(data, str):
        raise ValueError("QR payload must be a string.")
    if module_size < 1 or module_size > 64:
        raise ValueError("module_size must be between 1 and 64.")
    if border < 0 or border > 32:
        raise ValueError("border (quiet zone) must be between 0 and 32.")

    payload = data.encode("utf-8")
    spec = _select_spec(len(payload))
    data_cw = _encode_data_codewords(payload, spec)
    interleaved = _interleave_codewords(data_cw, spec)

    base_modules, is_func = _build_base_matrix(spec)
    _place_codewords(base_modules, is_func, interleaved)

    best_mask = 0
    best_matrix: Optional[List[List[bool]]] = None
    best_penalty: Optional[int] = None
    for mask_id in range(8):
        cand = _apply_mask_copy(base_modules, is_func, mask_id)
        pen = _compute_penalty(cand)
        if best_penalty is None or pen < best_penalty:
            best_penalty = pen
            best_mask = mask_id
            best_matrix = cand

    assert best_matrix is not None
    svg = render_qr_svg_from_matrix(best_matrix, module_size=module_size, border=border)
    return {
        "version": spec.version,
        "size": spec.size,
        "border": border,
        "module_size": module_size,
        "ecc_level": "M",
        "mask_id": best_mask,
        "byte_length": len(payload),
        "matrix": best_matrix,
        "svg": svg,
    }


def generate_qr_matrix(data: str) -> List[List[bool]]:
    """Return the deterministic NxN boolean QR module matrix (True=dark, False=light)."""
    return encode_qr(data)["matrix"]


def render_qr_svg_from_matrix(
    matrix: List[List[bool]],
    *,
    module_size: int = 4,
    border: int = 4,
    fg_color: str = "#000000",
    bg_color: str = "#ffffff",
) -> str:
    """Render a compact, deterministic SVG string from a square boolean QR module matrix."""
    if not matrix or not all(len(row) == len(matrix) for row in matrix):
        raise ValueError("QR matrix must be non-empty and square.")
    if module_size < 1 or border < 0:
        raise ValueError("module_size must be >= 1 and border must be >= 0.")

    size = len(matrix)
    total_modules = size + 2 * border
    px_size = total_modules * module_size

    # Merge contiguous dark horizontal runs per row for compact, crisp vector output.
    path_parts: List[str] = []
    for r, row in enumerate(matrix):
        c = 0
        while c < size:
            if row[c]:
                start = c
                while c < size and row[c]:
                    c += 1
                width = c - start
                path_parts.append(f"M{start + border},{r + border}h{width}v1h-{width}z")
            else:
                c += 1

    path_d = "".join(path_parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {total_modules} {total_modules}" '
        f'width="{px_size}" height="{px_size}" '
        f'shape-rendering="crispEdges" role="img" aria-label="Carbon Passport QR code">'
        f'<rect width="{total_modules}" height="{total_modules}" fill="{bg_color}"/>'
        f'<path d="{path_d}" fill="{fg_color}"/>'
        f"</svg>"
    )


def generate_qr_svg(
    data: str,
    module_size: int = 4,
    border: int = 4,
) -> str:
    """Generate a deterministic local QR SVG string for data (zero deps, zero network)."""
    return encode_qr(data, module_size=module_size, border=border)["svg"]


def verify_qr_matrix(matrix: List[List[bool]], version: int) -> Dict[str, Any]:
    """Run structural ISO/IEC 18004 self-consistency checks on a generated QR matrix."""
    expected_size = 21 + 4 * (version - 1)
    size_ok = len(matrix) == expected_size and all(len(row) == expected_size for row in matrix)

    def _finder_ok(top: int, left: int) -> bool:
        for dr in range(7):
            for dc in range(7):
                expected = dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)
                if matrix[top + dr][left + dc] is not expected:
                    return False
        return True

    finders_ok = size_ok and (
        _finder_ok(0, 0)
        and _finder_ok(0, expected_size - 7)
        and _finder_ok(expected_size - 7, 0)
    )
    timing_ok = size_ok and all(
        matrix[6][i] is ((i % 2) == 0) and matrix[i][6] is ((i % 2) == 0)
        for i in range(8, expected_size - 8)
    )
    dark_module_ok = size_ok and matrix[expected_size - 8][8] is True

    # Decode format bits copy 1 & copy 2 and verify exact match + valid ECC-M BCH codeword
    fmt1 = 0
    tl_row = ((8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8))
    tl_col = ((7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8))
    for r, c in tl_row + tl_col:
        fmt1 = (fmt1 << 1) | (1 if matrix[r][c] else 0)

    fmt2 = 0
    for i in range(7):
        fmt2 = (fmt2 << 1) | (1 if matrix[expected_size - 1 - i][8] else 0)
    for i in range(8):
        fmt2 = (fmt2 << 1) | (1 if matrix[8][expected_size - 8 + i] else 0)

    valid_format_words = {compute_format_bits_m(m): m for m in range(8)}
    format_bch_ok = size_ok and fmt1 == fmt2 and fmt1 in valid_format_words

    version_ok = True
    if version >= 7 and size_ok:
        expected_vbits = compute_version_bits(version)
        v1 = 0
        v2 = 0
        for i in range(17, -1, -1):
            a = expected_size - 11 + (i % 3)
            b = i // 3
            v1 = (v1 << 1) | (1 if matrix[a][b] else 0)
            v2 = (v2 << 1) | (1 if matrix[b][a] else 0)
        version_ok = v1 == expected_vbits and v2 == expected_vbits

    return {
        "valid": bool(size_ok and finders_ok and timing_ok and dark_module_ok and format_bch_ok and version_ok),
        "version": version,
        "size": len(matrix),
        "size_ok": size_ok,
        "finders_ok": finders_ok,
        "timing_ok": timing_ok,
        "dark_module_ok": dark_module_ok,
        "format_bch_ok": format_bch_ok,
        "detected_mask_id": valid_format_words.get(fmt1),
        "version_info_ok": version_ok,
    }
