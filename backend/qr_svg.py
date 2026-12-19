"""QR Model 2, byte mode, versions 1–10, ECC L/M. No links or scripts."""
from functools import lru_cache
from itertools import groupby

# Indexed by version. Each block has the same ECC length. Long blocks come last.
_TOTAL = (0, 26, 44, 70, 100, 134, 172, 196, 242, 292, 346)
_ECC = {"L": (0, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18),
        "M": (0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26)}
_BLOCKS = {"L": (0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4),
           "M": (0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5)}


def _mul(a, b):
    value = 0
    while b:
        if b & 1:
            value ^= a
        a = (a << 1) ^ (0x11D if a & 128 else 0)
        b >>= 1
    return value


def _parity(block, count):
    generator, root = [1], 1
    for _ in range(count):
        generator = [a ^ _mul(b, root) for a, b in zip(generator + [0], [0] + generator)]
        root = _mul(root, 2)
    rem = [0] * count
    for byte in block:
        lead = rem[0] ^ byte
        rem = [a ^ _mul(lead, b) for a, b in zip(rem[1:] + [0], generator[1:])]
    return rem


def _encode(raw, level):
    for version in range(1, 11):
        count, ecc = _BLOCKS[level][version], _ECC[level][version]
        capacity = _TOTAL[version] - count * ecc
        width = 8 if version < 10 else 16
        if len(raw) + width // 8 + 1 <= capacity:
            break
    else:
        raise ValueError("QR payload exceeds version 10")
    bits = "0100" + format(len(raw), f"0{width}b") + "".join(f"{b:08b}" for b in raw) + "0000"
    data = bytearray(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
    data.extend(([236, 17] * capacity)[:capacity - len(data)])
    size, extra = divmod(capacity, count)
    blocks, offset = [], 0
    for i in range(count):
        end = offset + size + (i >= count - extra)
        blocks.append(data[offset:end])
        offset = end
    parity = [_parity(block, ecc) for block in blocks]
    return version, "".join(f"{block[i]:08b}" for group in (blocks, parity)
                            for i in range(len(group[-1])) for block in group if i < len(block))


def _bch(number, degree, polynomial):
    work = number << degree
    while work.bit_length() > degree:
        work ^= polynomial << (work.bit_length() - degree - 1)
    return (number << degree) | work


def _layout(version):
    n = 17 + 4 * version
    grid = [[None] * n for _ in range(n)]
    for i in range(n):
        grid[6][i] = grid[i][6] = i % 2 == 0
    for x, y in ((3, 3), (3, n - 4), (n - 4, 3)):
        for j in range(max(0, y - 4), min(n, y + 5)):
            for i in range(max(0, x - 4), min(n, x + 5)):
                grid[j][i] = max(abs(x - i), abs(y - j)) not in (2, 4)
    if version > 1:
        centers = [6, n - 7] if version < 7 else [6, n // 2, n - 7]
        for y in centers:
            for x in centers:
                if (x, y) in ((6, 6), (6, n - 7), (n - 7, 6)):
                    continue
                for j in range(-2, 3):
                    for i in range(-2, 3):
                        grid[y + j][x + i] = max(abs(i), abs(j)) != 1
    if version >= 7:
        word = _bch(version, 12, 0x1F25)
        for k in range(18):
            x, y = n - 11 + k % 3, k // 3
            grid[y][x] = grid[x][y] = bool(word >> k & 1)
    return grid


def _format(grid, level, mask):
    n = len(grid)
    word = _bch((8 if level == "L" else 0) | mask, 10, 0x537) ^ 0x5412
    for i in range(15):
        bit = bool(word >> i & 1)
        if i < 8:
            grid[i + (i >= 6)][8] = grid[8][n - 1 - i] = bit
        else:
            grid[8][14 - i + (i == 8)] = grid[n - 15 + i][8] = bit
    grid[n - 8][8] = True


def _penalty(grid):
    total = 0
    for row in grid + list(zip(*grid)):
        for _, group in groupby(row):
            length = len(list(group))
            if length >= 5:
                total += length - 2
        line = "".join("1" if cell else "0" for cell in row)
        total += 40 * (line.count("10111010000") + line.count("00001011101"))
    for a, b in zip(grid, grid[1:]):
        total += 3 * sum(a[i] == a[i-1] == b[i] == b[i-1] for i in range(1, len(a)))
    area = len(grid) ** 2
    return total + 10 * (abs(sum(map(sum, grid)) * 20 - area * 10) // area)


def matrix(text, level="M"):
    version, bits = _encode(text.encode("utf-8"), level)
    base = _layout(version)
    _format(base, level, 0)
    n, i, up = len(base), 0, True
    cells = []
    for right in range(n - 1, 0, -2):
        if right <= 6:
            right -= 1
        for y in range(n - 1, -1, -1) if up else range(n):
            for x in (right, right - 1):
                if base[y][x] is None:
                    p = x * y
                    masks = ((x+y)%2, y%2, x%3, (x+y)%3, (y//2+x//3)%2,
                             p%2+p%3, (p%2+p%3)%2, ((x+y)%2+p%3)%2)
                    cells.append((x, y, i < len(bits) and bits[i] == "1", masks))
                    i += 1
        up = not up
    assert 0 <= i - len(bits) <= 7
    best, score = None, float("inf")
    for mask in range(8):
        grid = [row[:] for row in base]
        _format(grid, level, mask)
        for x, y, bit, masks in cells:
            grid[y][x] = bit ^ (masks[mask] == 0)
        cost = _penalty(grid)
        if cost < score:
            best, score = grid, cost
    return best


@lru_cache(maxsize=128)
def qr_svg(text: str, level="M") -> str:
    grid = matrix(text, level)
    size = len(grid) + 8
    paths = "".join(f"M{x+4} {y+4}h1v1h-1z" for y, row in enumerate(grid)
                    for x, cell in enumerate(row) if cell)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
            f'width="{size*8}" height="{size*8}" shape-rendering="crispEdges">'
            f'<path fill="white" d="M0 0h{size}v{size}H0z"/><path fill="black" d="{paths}"/></svg>')
