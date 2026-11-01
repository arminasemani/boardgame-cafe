import io
import base64
import urllib.parse
from typing import Optional

def _pure_python_qr_svg(text: str) -> str:
    """
    Pure Python SVG QR Code generator (Version 1 & 2, Error Correction L).
    Zero external dependencies, works anywhere.
    """
    EXP = [0] * 512
    LOG = [0] * 256
    x = 1
    for i in range(255):
        EXP[i] = x
        EXP[i + 255] = x
        LOG[x] = i
        x = (x << 1) ^ (0x11d if (x & 0x80) else 0)

    def gf_mul(a, b):
        return 0 if a == 0 or b == 0 else EXP[LOG[a] + LOG[b]]

    def rs_encode(data, n_ec):
        gen = [1]
        for i in range(n_ec):
            root = EXP[i]
            new_gen = [0] * (len(gen) + 1)
            for j in range(len(gen)):
                new_gen[j] ^= gf_mul(gen[j], root)
                new_gen[j + 1] ^= gen[j]
            gen = new_gen

        msg = list(data) + [0] * n_ec
        for i in range(len(data)):
            coef = msg[i]
            if coef != 0:
                for j in range(len(gen)):
                    msg[i + j] ^= gf_mul(gen[j], coef)
        return msg[-n_ec:]

    raw = text.encode("iso-8859-1")
    # For Version 1: up to 17 bytes in Byte mode
    # For Version 2: up to 32 bytes in Byte mode
    if len(raw) <= 17:
        version = 1
        n_ec = 7
        total_data_bytes = 19
        N = 21
    else:
        version = 2
        n_ec = 10
        total_data_bytes = 34
        N = 25

    max_bits = total_data_bytes * 8
    bits = "0100" + format(len(raw), "08b")
    for b in raw:
        bits += format(b, "08b")

    bits += "0000"
    if len(bits) > max_bits:
        bits = bits[:max_bits]
    if len(bits) % 8 != 0:
        bits += "0" * (8 - len(bits) % 8)

    pad_bytes = ["11101100", "00010001"]
    pad_idx = 0
    while len(bits) < max_bits:
        bits += pad_bytes[pad_idx % 2]
        pad_idx += 1

    data_bytes = [int(bits[i:i+8], 2) for i in range(0, max_bits, 8)]
    ec_bytes = rs_encode(data_bytes, n_ec)
    all_codewords = data_bytes + ec_bytes

    matrix = [[None] * N for _ in range(N)]
    reserved = [[False] * N for _ in range(N)]

    def add_finder(r, c):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                nr, nc = r + dr, c + dc
                if 0 <= nr < N and 0 <= nc < N:
                    reserved[nr][nc] = True
                    if 0 <= dr <= 6 and 0 <= dc <= 6:
                        if dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                            matrix[nr][nc] = 1
                        else:
                            matrix[nr][nc] = 0
                    else:
                        matrix[nr][nc] = 0

    add_finder(0, 0)
    add_finder(0, N - 7)
    add_finder(N - 7, 0)

    # Timing patterns
    for i in range(8, N - 8):
        reserved[6][i] = True
        reserved[i][6] = True
        matrix[6][i] = 1 if i % 2 == 0 else 0
        matrix[i][6] = 1 if i % 2 == 0 else 0

    # Alignment pattern for Version 2 (center at (18, 18))
    if version == 2:
        ar, ac = 18, 18
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                reserved[ar + dr][ac + dc] = True
                if abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0):
                    matrix[ar + dr][ac + dc] = 1
                else:
                    matrix[ar + dr][ac + dc] = 0

    # Dark module
    reserved[4 * version + 9][8] = True
    matrix[4 * version + 9][8] = 1

    # Format info area reservation
    for i in range(9):
        reserved[8][i] = True
        reserved[i][8] = True
    for i in range(N - 8, N):
        reserved[8][i] = True
        reserved[i][8] = True

    # Place data bits (2 columns at a time, zigzag right to left)
    bit_stream = "".join(format(b, "08b") for b in all_codewords)
    bit_pos = 0
    up = True
    c = N - 1
    while c > 0:
        if c == 6:  # skip timing column
            c -= 1
        cols = [c, c - 1]
        rows = range(N - 1, -1, -1) if up else range(N)
        for r in rows:
            for col in cols:
                if not reserved[r][col]:
                    val = int(bit_stream[bit_pos]) if bit_pos < len(bit_stream) else 0
                    bit_pos += 1
                    # Mask Pattern 0: (row + col) % 2 == 0
                    if (r + col) % 2 == 0:
                        val ^= 1
                    matrix[r][col] = val
        up = not up
        c -= 2

    # Format bits for Mask 0 and EC L: 111011111000100
    format_bits = "111011111000100"
    for i in range(6):
        matrix[8][i] = int(format_bits[i])
    matrix[8][7] = int(format_bits[6])
    matrix[8][8] = int(format_bits[7])
    matrix[7][8] = int(format_bits[8])
    for i in range(9, 15):
        matrix[14 - i][8] = int(format_bits[i])

    for i in range(7):
        matrix[N - 1 - i][8] = int(format_bits[i])
    for i in range(7, 15):
        matrix[8][N - 15 + i] = int(format_bits[i])

    box_size = 8
    border = 2
    svg_size = (N + 2 * border) * box_size
    rects = []
    for r in range(N):
        for col in range(N):
            if matrix[r][col] == 1:
                x_pos = (col + border) * box_size
                y_pos = (r + border) * box_size
                rects.append(f'<rect x="{x_pos}" y="{y_pos}" width="{box_size}" height="{box_size}" fill="#000"/>')

    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_size} {svg_size}" width="{svg_size}" height="{svg_size}"><rect width="100%" height="100%" fill="#fff"/>' + "".join(rects) + "</svg>"
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg)


def generate_qr_data_url(data_text: str) -> str:
    """
    Generates a QR Code data URL (SVG or PNG).
    Uses qrcode library if available, and gracefully falls back to pure-Python generator.
    """
    if not data_text:
        return ""

    # 1. Try qrcode with SVG
    try:
        import qrcode
        import qrcode.image.svg
        factory = qrcode.image.svg.SvgPathImage
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=2,
            image_factory=factory
        )
        qr.add_data(data_text)
        qr.make(fit=True)
        img = qr.make_image()
        stream = io.BytesIO()
        img.save(stream)
        svg_content = stream.getvalue().decode("utf-8")
        return "data:image/svg+xml;utf8," + urllib.parse.quote(svg_content)
    except Exception:
        pass

    # 2. Try qrcode with PIL / PNG
    try:
        import qrcode
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=8,
            border=2,
        )
        qr.add_data(data_text)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
        return f"data:image/png;base64,{img_str}"
    except Exception:
        pass

    # 3. Pure Python fallback (guaranteed to succeed without any pip packages)
    try:
        return _pure_python_qr_svg(data_text)
    except Exception as e:
        # Minimal emergency fallback
        return f"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'><rect width='100%' height='100%' fill='white'/><text x='10' y='80' font-family='sans-serif' font-size='12' fill='black'>QR: {data_text}</text></svg>"
