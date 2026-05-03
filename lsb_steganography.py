from PIL import Image
import sys
import os


def string_to_binary(text: str) -> str:
    return ''.join(format(byte, '08b') for byte in text.encode('utf-8'))


def binary_to_string(bits: str) -> str:
    byte_list = [int(bits[i:i+8], 2) for i in range(0, len(bits), 8) if len(bits[i:i+8]) == 8]
    return bytes(byte_list).decode('utf-8', errors='replace')


def build_payload(message: str) -> str:
    data_bits = string_to_binary(message)
    return format(len(data_bits), '032b') + data_bits


def get_pixel_indices(mode: str, width: int, height: int) -> list[int]:
    total = width * height
    if mode == 'sequential':
        return list(range(total))
    elif mode == 'step':
        return list(range(0, total, 3))
    elif mode == 'diagonal':
        return [y * width + (y % width) for y in range(height)]
    else:
        raise ValueError(f"неизвестный режим: {mode}")


def embed(input_path: str, output_path: str, message: str, mode: str) -> None:
    img = Image.open(input_path).convert('RGB')
    pixels = list(img.getdata())
    width, height = img.size

    payload = build_payload(message)
    indices = get_pixel_indices(mode, width, height)
    capacity = len(indices) * 3

    if len(payload) > capacity:
        raise OverflowError(
            f"нужно {len(payload)} бит, доступно {capacity} бит ({capacity // 8} байт)"
        )

    bit_pos = 0
    for px_idx in indices:
        if bit_pos >= len(payload):
            break
        r, g, b = pixels[px_idx]
        channels = [r, g, b]
        for ch in range(3):
            if bit_pos >= len(payload):
                break
            channels[ch] = (channels[ch] & 0xFE) | int(payload[bit_pos])
            bit_pos += 1
        pixels[px_idx] = tuple(channels)

    result = Image.new('RGB', (width, height))
    result.putdata(pixels)
    result.save(output_path)

    print(f"сохранено: {output_path}")
    print(f"использовано: {bit_pos} бит из {capacity}")


def extract(stego_path: str, mode: str) -> str:
    img = Image.open(stego_path).convert('RGB')
    pixels = list(img.getdata())
    width, height = img.size

    indices = get_pixel_indices(mode, width, height)

    def bit_stream():
        for px_idx in indices:
            for ch in pixels[px_idx]:
                yield ch & 1

    stream = bit_stream()

    header = ''.join(str(next(stream)) for _ in range(32))
    msg_length = int(header, 2)

    if msg_length <= 0 or msg_length > len(indices) * 3:
        raise ValueError(f"скрытых данных не найдено (длина={msg_length})")

    data_bits = ''.join(str(next(stream)) for _ in range(msg_length))
    return binary_to_string(data_bits)


def choose_mode() -> str:
    print("режим выбора пикселей:")
    print("  1 - sequential (0, 1, 2, ...)")
    print("  2 - step       (0, 3, 6, ...)")
    print("  3 - diagonal   (x = y mod width)")
    modes = {'1': 'sequential', '2': 'step', '3': 'diagonal'}
    return modes.get(input("выбор [1/2/3]: ").strip(), 'sequential')


def main() -> None:
    print("LSB steganography")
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

            mode = choose_mode()

            base, _ = os.path.splitext(input_path)
            default_out = f"{base}_stego.bmp"
            output_path = input(f"путь для сохранения [{default_out}]: ").strip() or default_out

            try:
                embed(input_path, output_path, message, mode)
            except (OverflowError, ValueError, OSError) as e:
                print(f"ошибка: {e}")

        elif action == '2':
            stego_path = input("стего-изображение: ").strip()
            if not os.path.isfile(stego_path):
                print(f"файл не найден: {stego_path}")
                continue

            mode = choose_mode()

            try:
                message = extract(stego_path, mode)
                print(f"сообщение: {message}")
            except (ValueError, OSError) as e:
                print(f"ошибка: {e}")

        elif action == '0':
            sys.exit(0)

        else:
            print("введите 0, 1 или 2")


if __name__ == '__main__':
    main()
