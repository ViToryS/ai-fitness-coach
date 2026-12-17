import os
import sys
import pyperclip


def collect_python_code(root_dir, exclude_dirs=None):
    """
    Рекурсивно собирает код из всех .py файлов.

    :param root_dir: корневая директория для обхода
    :param exclude_dirs: список имён папок для исключения (например, venv, __pycache__)
    :return: строка с объединённым кодом
    """
    if exclude_dirs is None:
        exclude_dirs = {'__pycache__', 'venv', '.venv', 'env', '.env',
                        '.git', '.idea', '.vscode', 'node_modules', 'build', 'dist'}

    parts = []
    total_files = 0

    for dirpath, dirnames, filenames in os.walk(root_dir):
        # Фильтруем нежелательные директории (in-place, чтобы os.walk их пропустил)
        dirnames[:] = [d for d in dirnames if d not in exclude_dirs]

        # Сортируем файлы для стабильного порядка
        for filename in sorted(filenames):
            if not filename.endswith('.py'):
                continue

            filepath = os.path.join(dirpath, filename)
            relpath = os.path.relpath(filepath, root_dir)

            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
            except UnicodeDecodeError:
                print(f"⚠️  Пропущен (не UTF-8): {relpath}", file=sys.stderr)
                continue
            except Exception as e:
                print(f"⚠️  Ошибка чтения {relpath}: {e}", file=sys.stderr)
                continue

            header = f"{'=' * 80}\n# ФАЙЛ: {relpath}\n{'=' * 80}\n"
            parts.append(header + content.rstrip() + "\n")
            total_files += 1
            print(f"✅ Добавлен: {relpath}")

    print(f"\n📊 Всего файлов: {total_files}")
    return "\n".join(parts)


def main():
    # Папка — либо аргумент командной строки, либо текущая
    root_dir = sys.argv[1] if len(sys.argv) > 1 else '.'

    if not os.path.isdir(root_dir):
        print(f"❌ Директория не найдена: {root_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"🔍 Обход директории: {os.path.abspath(root_dir)}\n")
    code = collect_python_code(root_dir)

    if not code.strip():
        print("⚠️  Не найдено .py файлов.")
        return

    try:
        pyperclip.copy(code)
    except pyperclip.PyperclipException:
        print("❌ Не удалось скопировать в буфер обмена.\n"
              "Установите: pip install pyperclip\n"
              "На Linux также может понадобиться: sudo apt install xclip",
              file=sys.stderr)
        sys.exit(1)

    print(f"\n📋 Скопировано в буфер обмена: {len(code):,} символов, "
          f"{code.count(chr(10)) + 1:,} строк")


if __name__ == '__main__':
    main()