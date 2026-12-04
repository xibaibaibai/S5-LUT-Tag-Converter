"""S5L sampling and encoding from the S5 Assistant 2.0.4 Luminol baker."""
from __future__ import annotations

import math
import struct
import zlib
from typing import Callable

S5L_MAGIC = 0x314C3553  # "S5L1"
S5L_VERSION = 1
S5L_FLAG_BEEF9 = 0x01
S5L_FLAG_YCBCR17 = 0x02
S5L_FLAG_YCBCR33 = 0x04
S5L_HEADER_SIZE = 64
S5L_BEEF9_SIZE = 2944
S5L_YCBCR17_NODES = 17 * 17 * 17
S5L_YCBCR17_SIZE = S5L_YCBCR17_NODES * 4
S5L_YCBCR33_NODES = 33 * 33 * 33
S5L_YCBCR33_SIZE = S5L_YCBCR33_NODES * 4
S5L_TOTAL_SIZE = S5L_HEADER_SIZE + S5L_BEEF9_SIZE + S5L_YCBCR17_SIZE
S5L33_TOTAL_SIZE = S5L_HEADER_SIZE + S5L_BEEF9_SIZE + S5L_YCBCR33_SIZE

# Verified Panasonic DC-S5 V2.9 (MC801) 0x06E39EB4 9^3 octant slot map
# Indexed by (b*81 + g*9 + r), yields octant slot index in 0..728.
BEEF9_SLOT_OFF = (
    0, 125, 1, 126, 2, 127, 3, 128, 96, 405, 505, 406, 506, 407, 507, 408,
    508, 485, 16, 141, 17, 142, 18, 143, 19, 144, 100, 421, 521, 422, 522, 423,
    523, 424, 524, 489, 32, 157, 33, 158, 34, 159, 35, 160, 104, 437, 537, 438,
    538, 439, 539, 440, 540, 493, 48, 173, 49, 174, 50, 175, 51, 176, 108, 453,
    553, 454, 554, 455, 555, 456, 556, 497, 64, 189, 65, 190, 66, 191, 67, 192,
    116, 225, 325, 226, 326, 227, 327, 228, 328, 305, 585, 665, 586, 666, 587, 667,
    588, 668, 649, 241, 341, 242, 342, 243, 343, 244, 344, 309, 601, 681, 602, 682,
    603, 683, 604, 684, 653, 257, 357, 258, 358, 259, 359, 260, 360, 313, 617, 697,
    618, 698, 619, 699, 620, 700, 657, 273, 373, 274, 374, 275, 375, 276, 376, 317,
    633, 713, 634, 714, 635, 715, 636, 716, 661, 289, 389, 290, 390, 291, 391, 292,
    392, 321, 4, 129, 5, 130, 6, 131, 7, 132, 97, 409, 509, 410, 510, 411,
    511, 412, 512, 486, 20, 145, 21, 146, 22, 147, 23, 148, 101, 425, 525, 426,
    526, 427, 527, 428, 528, 490, 36, 161, 37, 162, 38, 163, 39, 164, 105, 441,
    541, 442, 542, 443, 543, 444, 544, 494, 52, 177, 53, 178, 54, 179, 55, 180,
    109, 457, 557, 458, 558, 459, 559, 460, 560, 498, 68, 193, 69, 194, 70, 195,
    71, 196, 117, 229, 329, 230, 330, 231, 331, 232, 332, 306, 589, 669, 590, 670,
    591, 671, 592, 672, 650, 245, 345, 246, 346, 247, 347, 248, 348, 310, 605, 685,
    606, 686, 607, 687, 608, 688, 654, 261, 361, 262, 362, 263, 363, 264, 364, 314,
    621, 701, 622, 702, 623, 703, 624, 704, 658, 277, 377, 278, 378, 279, 379, 280,
    380, 318, 637, 717, 638, 718, 639, 719, 640, 720, 662, 293, 393, 294, 394, 295,
    395, 296, 396, 322, 8, 133, 9, 134, 10, 135, 11, 136, 98, 413, 513, 414,
    514, 415, 515, 416, 516, 487, 24, 149, 25, 150, 26, 151, 27, 152, 102, 429,
    529, 430, 530, 431, 531, 432, 532, 491, 40, 165, 41, 166, 42, 167, 43, 168,
    106, 445, 545, 446, 546, 447, 547, 448, 548, 495, 56, 181, 57, 182, 58, 183,
    59, 184, 110, 461, 561, 462, 562, 463, 563, 464, 564, 499, 72, 197, 73, 198,
    74, 199, 75, 200, 118, 233, 333, 234, 334, 235, 335, 236, 336, 307, 593, 673,
    594, 674, 595, 675, 596, 676, 651, 249, 349, 250, 350, 251, 351, 252, 352, 311,
    609, 689, 610, 690, 611, 691, 612, 692, 655, 265, 365, 266, 366, 267, 367, 268,
    368, 315, 625, 705, 626, 706, 627, 707, 628, 708, 659, 281, 381, 282, 382, 283,
    383, 284, 384, 319, 641, 721, 642, 722, 643, 723, 644, 724, 663, 297, 397, 298,
    398, 299, 399, 300, 400, 323, 12, 137, 13, 138, 14, 139, 15, 140, 99, 417,
    517, 418, 518, 419, 519, 420, 520, 488, 28, 153, 29, 154, 30, 155, 31, 156,
    103, 433, 533, 434, 534, 435, 535, 436, 536, 492, 44, 169, 45, 170, 46, 171,
    47, 172, 107, 449, 549, 450, 550, 451, 551, 452, 552, 496, 60, 185, 61, 186,
    62, 187, 63, 188, 111, 465, 565, 466, 566, 467, 567, 468, 568, 500, 76, 201,
    77, 202, 78, 203, 79, 204, 119, 237, 337, 238, 338, 239, 339, 240, 340, 308,
    597, 677, 598, 678, 599, 679, 600, 680, 652, 253, 353, 254, 354, 255, 355, 256,
    356, 312, 613, 693, 614, 694, 615, 695, 616, 696, 656, 269, 369, 270, 370, 271,
    371, 272, 372, 316, 629, 709, 630, 710, 631, 711, 632, 712, 660, 285, 385, 286,
    386, 287, 387, 288, 388, 320, 645, 725, 646, 726, 647, 727, 648, 728, 664, 301,
    401, 302, 402, 303, 403, 304, 404, 324, 80, 205, 81, 206, 82, 207, 83, 208,
    120, 469, 569, 470, 570, 471, 571, 472, 572, 501, 84, 209, 85, 210, 86, 211,
    87, 212, 121, 473, 573, 474, 574, 475, 575, 476, 576, 502, 88, 213, 89, 214,
    90, 215, 91, 216, 122, 477, 577, 478, 578, 479, 579, 480, 580, 503, 92, 217,
    93, 218, 94, 219, 95, 220, 123, 481, 581, 482, 582, 483, 583, 484, 584, 504,
    112, 221, 113, 222, 114, 223, 115, 224, 124,
)
assert len(BEEF9_SLOT_OFF) == 729 and len(set(BEEF9_SLOT_OFF)) == 729


def clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def clamp_u8(v: float) -> int:
    iv = int(round(v))
    return 0 if iv < 0 else (255 if iv > 255 else iv)


def clamp_s8(v: float) -> int:
    iv = int(round(v))
    return -128 if iv < -128 else (127 if iv > 127 else iv)


def make_rgb_sampler(lut_n: int, triplets: list[tuple[float, float, float]]) -> Callable[[float, float, float], tuple[float, float, float]]:
    """High-precision floating-point tetrahedral sampler over an N^3 RGB LUT (0..1 -> 0..1)."""
    scale = float(lut_n - 1)
    n = lut_n
    n2 = n * n

    def sample(r: float, g: float, b: float) -> tuple[float, float, float]:
        rf = clamp01(r) * scale
        gf = clamp01(g) * scale
        bf = clamp01(b) * scale
        ri = min(n - 2, int(rf))
        gi = min(n - 2, int(gf))
        bi = min(n - 2, int(bf))
        dr, dg, db = rf - ri, gf - gi, bf - bi

        base = bi * n2 + gi * n + ri
        c0 = triplets[base]
        c7 = triplets[base + n2 + n + 1]
        if dr >= dg:
            if dg >= db:
                c1, c2 = triplets[base + 1], triplets[base + n + 1]
                w1, w2, w3 = dr, dg, db
            elif dr >= db:
                c1, c2 = triplets[base + 1], triplets[base + n2 + 1]
                w1, w2, w3 = dr, db, dg
            else:
                c1, c2 = triplets[base + n2], triplets[base + n2 + 1]
                w1, w2, w3 = db, dr, dg
        else:
            if db > dg:
                c1, c2 = triplets[base + n2], triplets[base + n2 + n]
                w1, w2, w3 = db, dg, dr
            elif db > dr:
                c1, c2 = triplets[base + n], triplets[base + n2 + n]
                w1, w2, w3 = dg, db, dr
            else:
                c1, c2 = triplets[base + n], triplets[base + n + 1]
                w1, w2, w3 = dg, dr, db

        ro = c0[0] + (c1[0] - c0[0]) * w1 + (c2[0] - c1[0]) * w2 + (c7[0] - c2[0]) * w3
        go = c0[1] + (c1[1] - c0[1]) * w1 + (c2[1] - c1[1]) * w2 + (c7[1] - c2[1]) * w3
        bo = c0[2] + (c1[2] - c0[2]) * w1 + (c2[2] - c1[2]) * w2 + (c7[2] - c2[2]) * w3
        return clamp01(ro), clamp01(go), clamp01(bo)

    return sample


def bake_s5l_bytes(
    rgb_fn: Callable[[float, float, float], tuple[float, float, float]],
    title: str,
    grid_size: int = 17,
) -> bytes:
    """Bake both 0xBEEF 9^3 (ISP Live View) and Direct-YCbCr 17^3 or 33^3 (SOOC JPEG) into an S5L1 container."""
    if grid_size not in (17, 33):
        raise ValueError(f"Unsupported S5L grid_size={grid_size} (must be 17 or 33)")

    # 1. Bake 0xBEEF 9^3 octant block (2,944 B)
    beef_words = [0] * (S5L_BEEF9_SIZE // 2)
    beef_words[0] = 0xBEEF
    beef_words[1] = 1
    for b in range(9):
        bf = b / 8.0
        for g in range(9):
            gf = g / 8.0
            for r in range(9):
                rf = r / 8.0
                ro, go, bo = rgb_fn(rf, gf, bf)
                r6 = max(0, min(63, int(round(clamp01(ro) * 63.0))))
                g6 = max(0, min(63, int(round(clamp01(go) * 63.0))))
                b6 = max(0, min(63, int(round(clamp01(bo) * 63.0))))
                slot = BEEF9_SLOT_OFF[b * 81 + g * 9 + r]
                w0 = (r6 & 0x3F) | ((b6 & 0x3F) << 6) | ((g6 & 0x0F) << 12)
                w1 = (g6 >> 4) & 0x03
                beef_words[2 + slot * 2] = w0
                beef_words[2 + slot * 2 + 1] = w1
    beef_block = struct.pack(f"<{len(beef_words)}H", *beef_words)
    assert len(beef_block) == S5L_BEEF9_SIZE

    # 2. Bake Direct-YCbCr N^3 table (17^3 = 19,652 B or 33^3 = 143,748 B) in full float64 precision!
    # BT.601 Full-Range (matches Panasonic JPEG NV16 pipeline).
    # Grid nodes sit at min(k * step, 255) where step = 16 (17^3) or 8 (33^3); neutral 128 lands on exact node!
    step = 16 if grid_size == 17 else 8
    ycbcr_entries: list[int] = []
    for cr_i in range(grid_size):
        cr = min(cr_i * step, 255) - 128.0
        for cb_i in range(grid_size):
            cb = min(cb_i * step, 255) - 128.0
            for y_i in range(grid_size):
                y = float(min(y_i * step, 255))
                r = (y + 1.402 * cr) / 255.0
                g = (y - 0.344136 * cb - 0.714136 * cr) / 255.0
                b = (y + 1.772 * cb) / 255.0
                ro, go, bo = rgb_fn(clamp01(r), clamp01(g), clamp01(b))
                r255, g255, b255 = clamp01(ro) * 255.0, clamp01(go) * 255.0, clamp01(bo) * 255.0
                yo = clamp_u8(0.299 * r255 + 0.587 * g255 + 0.114 * b255)
                cbo = clamp_s8(-0.168736 * r255 - 0.331264 * g255 + 0.5 * b255) + 128
                cro = clamp_s8(0.5 * r255 - 0.418688 * g255 - 0.081312 * b255) + 128
                ycbcr_entries.append((yo & 0xFF) | ((cbo & 0xFF) << 8) | ((cro & 0xFF) << 16))
    expected_nodes = grid_size ** 3
    assert len(ycbcr_entries) == expected_nodes
    ycbcr_block = struct.pack(f"<{expected_nodes}I", *ycbcr_entries)

    body = beef_block + ycbcr_block
    crc = zlib.crc32(body) & 0xFFFFFFFF
    title_bytes = title.encode("utf-8")[:23]
    title_padded = title_bytes + b"\x00" * (24 - len(title_bytes))
    ycbcr_flag = S5L_FLAG_YCBCR17 if grid_size == 17 else S5L_FLAG_YCBCR33
    hdr = struct.pack(
        "<4I24s24s",
        S5L_MAGIC,
        S5L_VERSION,
        S5L_FLAG_BEEF9 | ycbcr_flag,
        crc,
        title_padded,
        b"\x00" * 24,
    )
    assert len(hdr) == S5L_HEADER_SIZE
    data = hdr + body
    expected_total = S5L_TOTAL_SIZE if grid_size == 17 else S5L33_TOTAL_SIZE
    assert len(data) == expected_total
    return data
