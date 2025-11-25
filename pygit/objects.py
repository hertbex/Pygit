import os
import zlib
import abc
from typing import List, Tuple, Optional
import hashlib
from . import constants


class GitObject(abc.ABC):
    """
    Абстрактный базовый класс для всех типов объектов Git.
    Определяет обязательный интерфейс для сериализации и десериализации
    """
    @abc.abstractmethod
    def serialize(self) -> bytes:
        """
        Преобразует объект в байтовую последовательность для сохранения.

        Returns:
            bytes: Данные объекта.
        """
        pass

    @abc.abstractmethod
    def deserialize(self, data: bytes) -> None:
        """
        Восстанавливает состояние объекта из байтовых данных.

        Args:
            data (bytes): Данные объекта

        Returns:
            None
        """
        pass


class Blob(GitObject):
    """
    Представляет объект Blob (Binary Large Object).
    Хранит только содержимое файла, без имени и прав доступа.
    """

    def __init__(self, data: bytes) -> None:
        self.data: bytes = data

    def serialize(self) -> bytes:
        """
        Возвращает как есть, так как blob -
        это уже преобразованные данные

        Returns:
            bytes: Содержимое файла
        """

        return self.data

    def deserialize(self, data: bytes) -> None:
        """
        Загружает данные в Blob
        Args:
            data (bytes): Содержимое файла

        Returns:
            None
        """
        self.data = data


class Tree(GitObject):
    """
    Представляет объект Tree (дерево директорий).
    Хранит список ссылок на другие Blob или Tree
    """

    def __init__(
            self,
            entry: Optional[List[Tuple[str, str, str]]] = None) -> None:
        self.entries: List[Tuple[str, str, str]] = entry \
            if entry is not None else []

    def serialize(self) -> bytes:
        """
        Преобразует структуру дерева в бинарный формат Git

        Записи сортируются по имени файла. Формат каждой записи:
        "[mode] [path]\0[sha_bytes]"

        Returns:
            bytes: Бинарное представление дерева
        """
        self.entries.sort(key=lambda x: x[1])

        output: bytes = b""
        for mode, path, sha in self.entries:
            sha_bytes = bytes.fromhex(sha)
            entries_str = f"{mode} {path}\0".encode(constants.ENCODING)
            output += entries_str + sha_bytes
        return output

    def deserialize(self, data: bytes) -> None:
        """
        Преобразует бинарный Git Tree обратно в entries

        args:
            data (bytes): содержимое Tree-объекта
        """
        self.entries = []
        pos = 0  # Позиция в байтовой строке
        while pos < len(data):
            # Поиск нулевого байта, где начинается SHA
            null_pos = data.find(b"\0", pos)
            if null_pos == -1:
                break
            # Извлекаем mode и path
            mode_path = data[pos:null_pos].decode(constants.ENCODING)
            mode, path = mode_path.split(" ", 1)

            # Извлекаем sha, известно, что он всегда длиной 20 байт
            sha_start = null_pos + 1
            sha_end = null_pos + 1 + constants.SHA_LEN
            sha = data[sha_start:sha_end].hex()  # Превращаем в хеш

            self.entries.append((mode, path, sha))
            pos = sha_end


class Commit(GitObject):
    """
    Представляет объект Commit.
    Связывает состояние проекта (Tree) с историей (Parent)
    и метаданными (сообщение, автор).
    """

    def __init__(
            self,
            tree_sha: str = "",
            parent_sha: str = "",
            author: str = "",
            message: str = ""
    ) -> None:
        self.tree_sha: str = tree_sha
        self.parent_sha: str = parent_sha
        self.author: str = author
        self.sha: str = ""
        self.message: str = message

    def serialize(self) -> bytes:
        """
        Формирует текстовое представление коммита

        Формат:
        tree [sha]
        parent [sha] (опционально)
        author [author_str]
        [message_str]

        Returns:
            bytes: Закодированная строка коммита
        """
        lines: List[str] = [f"tree {self.tree_sha}"]
        if self.parent_sha:
            lines.append(f"parent {self.parent_sha}")

        lines.append(f"author {self.author}")
        lines.append("")
        lines.append(self.message)

        return "\n".join(lines).encode(constants.ENCODING)

    def deserialize(self, data: bytes) -> None:
        """
        Собирает байты коммита и заполняет поля объекта

        Args:
            data (bytes): Содержимое коммита
        Returns:
            None
        """
        content = data.decode(constants.ENCODING)
        lines = content.split("\n")

        idx = 0
        while idx < len(lines):
            line = lines[idx]
            if not line:
                idx += 1
                break

            if line.startswith("tree "):
                self.tree_sha = line[len("tree "):]
            elif line.startswith("parent "):
                self.parent_sha = line[len("parent "):]
            elif line.startswith("author "):
                self.author = line[len("author "):]
            idx += 1

        self.message = "\n".join(lines[idx:])


def hash_object(data: bytes, obj_type: str) -> str:
    """
    Создает Git-объект: добавляет заголовок, вычисляет хеш, сжимает и сохраняет

    Заголовок имеет формат: "{obj_type} {size}\0".
    Файл сохраняется по пути .pygit/objects/XX/YYYY...

    Args:
        data (bytes): Данные объекта (содержимое файла или дерево)
        obj_type (str): Тип объекта ('blob', 'tree', 'commit')

    Returns:
        str: Вычисленный SHA-1 хеш объекта
    """
    header: bytes = f"{obj_type} {len(data)}\0".encode(constants.ENCODING)
    store: bytes = header + data
    sha1: str = hashlib.sha1(store).hexdigest()
    compressed_data: bytes = zlib.compress(store)
    dir_name: str = sha1[:constants.SHA_SEPARATOR]
    file_name: str = sha1[constants.SHA_SEPARATOR:]
    dir_path: str = os.path.join(
        constants.GIT_DIR,
        constants.OBJECTS_DIR,
        dir_name)
    file_path: str = os.path.join(dir_path, file_name)

    if not os.path.exists(dir_path):
        os.makedirs(dir_path, exist_ok=True)

    with open(file_path, "wb") as f:
        f.write(compressed_data)

    return sha1


def read_object(sha: str) -> Tuple[str, bytes]:
    """
    Читает объект по его хешу

    Функция находит файл, разжимает его с помощью zlib, отделяет заголовок
    от содержимого

    Args:
        sha (str): SHA-1 хеш объекта

    Returns:
        Tuple[str, bytes]: Кортеж (type, data)

    Raises:
        FileNotFoundError: Если объект с таким хешем не найден
    """
    dir_name = sha[:constants.SHA_SEPARATOR]
    file_name: str = sha[constants.SHA_SEPARATOR:]
    path = os.path.join(
        constants.GIT_DIR,
        constants.OBJECTS_DIR,
        dir_name,
        file_name)

    if not os.path.exists(path):
        raise FileNotFoundError

    with open(path, "rb") as f:
        compressed_data: bytes = f.read()

    data = zlib.decompress(compressed_data)
    zero_index = data.find(b"\0")
    header = data[:zero_index].decode(constants.ENCODING)
    content = data[zero_index + 1:]

    obj_type, size = header.split(" ")
    return obj_type, content
