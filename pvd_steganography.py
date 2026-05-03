from PIL import Image
import sys
import os


# таблица диапазонов Wu & Tsai
RANGE_TABLE = [
    (0,   7,   3),
    (8,   15,  3),
    (16,  31,  4),
    (32,  63,  5),
    (64,  127, 6),
    (128, 255, 7),
]


def string_to_binary(text: str) -> str:
    return ''.join(format(byte, '08b') for byte in text.encode('utf-8'))


def binary_to_string(bits: str) -> str:
    byte_list = [int(bits[i:i+8], 2) for i in range(0, len(bits), 8) if len(bits[i:i+8]) == 8]
    return bytes(byte_list).decode('utf-8', errors='replace')


def build_payload(message: str) -> str:
    data_bits = string_to_binary(message)
    return format(len(data_bits), '032b') + data_bits


def get_range(d: int):
    abs_d = abs(d)
    for low, high, bits in RANGE_TABLE:
        if low <= abs_d <= high:
            return low, high, bits
    return 128, 255, 7


def clamp(value: int) -> int:
    return max(0, min(255, value))


def get_pixel_pairs(width: int, height: int):
    """Горизонтальные пары пикселей (i, i+1) в каждой строке."""
    for row in range(height):
        col = 0
        while col + 1 < width:
            yield row * width + col, row * width + col + 1
            col += 2


def embed(input_path: str, output_path: str, message: str) -> None:
    img = Image.open(input_path).convert('RGB')
    width, height = img.size
    pixels = [list(px) for px in img.getdata()]

    payload = build_payload(message)
    total = len(payload)
    bit_pos = 0

    for idx_a, idx_b in get_pixel_pairs(width, height):
        if bit_pos >= total:
            break

        p1 = pixels[idx_a][0]
        p2 = pixels[idx_b][0]

        d = p2 - p1
        low, high, n_bits = get_range(d)

        take = min(n_bits, total - bit_pos)
        chunk = payload[bit_pos:bit_pos + take].ljust(n_bits, '0')
        b = int(chunk, 2)

        d_new = low + b
        if d < 0:
            d_new = -d_new

        diff = d_new - d
        if diff % 2 == 0:
            p1_new = p1 - diff // 2
            p2_new = p2 + diff // 2
        else:
            p1_new = p1 - diff // 2
            p2_new = p2 + (diff + 1) // 2

        if p1_new < 0:
            shift = -p1_new
            p1_new += shift
            p2_new += shift
        elif p2_new > 255:
            shift = p2_new - 255
            p1_new -= shift
            p2_new -= shift

        pixels[idx_a][0] = clamp(p1_new)
        pixels[idx_b][0] = clamp(p2_new)
        bit_pos += n_bits

    if bit_pos < total:
        raise OverflowError(
            f"внедрено {bit_pos} из {total} бит — изображение слишком мало"
        )

    result = Image.new('RGB', (width, height))
    result.putdata([tuple(px) for px in pixels])
    result.save(output_path)

    pairs_total = sum(1 for _ in get_pixel_pairs(width, height))
    capacity = sum(get_range(pixels[a][0] - pixels[b][0])[2]
                   for a, b in get_pixel_pairs(width, height))

    print(f"сохранено: {output_path}")
    print(f"использовано: {bit_pos} бит из ~{pairs_total * 3} (ёмкость зависит от разностей)")


def extract(stego_path: str) -> str:
    img = Image.open(stego_path).convert('RGB')
    width, height = img.size
    pixels = list(img.getdata())

    extracted = ''
    msg_length = None

    for idx_a, idx_b in get_pixel_pairs(width, height):
        p1 = pixels[idx_a][0]
        p2 = pixels[idx_b][0]

        d = p2 - p1
        low, _, n_bits = get_range(d)
        b = max(0, abs(d) - low)
        extracted += format(b, f'0{n_bits}b')

        if msg_length is None and len(extracted) >= 32:
            msg_length = int(extracted[:32], 2)
            if msg_length <= 0 or msg_length > 10_000_000:
                raise ValueError(f"скрытых данных не найдено (длина={msg_length})")

        if msg_length is not None and len(extracted) >= 32 + msg_length:
            break

    if msg_length is None:
        raise ValueError("не удалось прочитать заголовок длины")

    return binary_to_string(extracted[32:32 + msg_length])


def main() -> None:
    print("PVD steganography")
    print("1 - внедрить сообщение")
    print("2 - извлечь сообщение")
    print("0 - выход")

    while True:
        action = input("\nдействие: ").strip()

        if action == '1':
            input_path = input("исходное изображение (BMP/PNG): ").strip()
            if not os.path.isfile(input_path):
                print(f"файл не найден: {input_path}")
                continue

            img = Image.open(input_path)
            w, h = img.size
            print(f"размер: {w}x{h}, пикселей: {w*h}")

            message = input("сообщение: ").strip()
            if not message:
                print("сообщение пустое")
                continue

            bin_repr = string_to_binary(message)
            print(f"двоичный вид ({len(bin_repr)} бит): {bin_repr[:64]}{'...' if len(bin_repr) > 64 else ''}")

            base, _ = os.path.splitext(input_path)
            default_out = f"{base}_stego.bmp"
            output_path = input(f"путь для сохранения [{default_out}]: ").strip() or default_out

            try:
                embed(input_path, output_path, message)
            except (OverflowError, ValueError, OSError) as e:
                print(f"ошибка: {e}")

        elif action == '2':
            stego_path = input("стего-изображение: ").strip()
            if not os.path.isfile(stego_path):
                print(f"файл не найден: {stego_path}")
                continue

            try:
                message = extract(stego_path)
                print(f"сообщение: {message}")
            except (ValueError, OSError) as e:
                print(f"ошибка: {e}")

        elif action == '0':
            sys.exit(0)

        else:
            print("введите 0, 1 или 2")


if __name__ == '__main__':
    main()
