import os
from typing import List, Tuple
from . import constants

# Тип данных с записями в индексе (путь, sha, права)
index_entry = Tuple[str, str, str]


def read_index() -> List[index_entry]:
    """
    Читает текущее состояние индекса (.pygit/index)

    Функция открывает файл индекса и разбивает
    каждую строку на компоненты: путь, SHA-1 хеш и права доступа

    Returns:
        List[Tuple[str, str, str]]: Список записей индекса.
        Если индекса нет, то возвращаем пустой список
    """
    index_path = os.path.join(constants.GIT_DIR, constants.INDEX_FILE)
    entries: List[index_entry] = []
    if not os.path.exists(index_path):
        return entries

    with open(index_path, "r", encoding=constants.ENCODING) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) == 3:
                entries.append((parts[0], parts[1], parts[2]))  # path sha mode
    return entries


def write_index(entries: List[index_entry]) -> None:
    """
    Список сортируется по пути файла, затем перезаписывает файл индекса
    переданным списком записей.

    Args:
        entries (List[Tuple[str, str, str]]): Список записей для
        сохранения. Каждая запись должна содержать (path, sha, mode).

    Returns:
        None
    """
    index_path = os.path.join(constants.GIT_DIR, constants.INDEX_FILE)

    entries.sort(key=lambda e: e[0])  # Сортировка индекса по пути файла

    with open(index_path, "w", encoding=constants.ENCODING) as f:
        for path, sha, mode in entries:
            f.write(f"{path} {sha} {mode}\n")


def update_index(path: str, sha: str, mode: str) -> None:
    """
    Обновляет или добавляет запись о файле в индекс.
    Если файл с таким путем уже есть в индексе, старая запись удаляется,
    а новая добавляется.

    Args:
        path (str): Путь к файлу
        sha (str): SHA-1 хеш содержимого файла (blob)
        mode (str): Режим доступа к файлу

    Returns:
        None
    """
    entries = read_index()
    entries = [e for e in entries if e[0] != path]
    entries.append((path, sha, mode))
    write_index(entries)
