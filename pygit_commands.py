import os
import sys
import shutil
from typing import Tuple, Dict, List, Callable, Any
from pygit import objects, index, constants  # type: ignore


COMMANDS: Dict[str, Callable[..., Any]] = {}


def command(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    Декоратор для регистрации консольных команд

    Добавляет декорируемую функцию в глобальный словарь COMMANDS

    Args:
        name (str): Имя команды, через которую будет вызываться функция
    """
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        COMMANDS[name] = func
        return func
    return decorator


@command("init")
def init() -> None:
    """
    Инициализирует новый pygit репозиторий

    Создает скрытую директорию .pygit и необходимую структуру поддиректорий:
    objects (для хранения объектов) файл HEAD со ссылкой на refs/heads.

    Returns:
        None
    """
    if not os.path.exists(constants.GIT_DIR):
        os.makedirs(constants.GIT_DIR, exist_ok=True)
        os.system(f'attrib +h "{constants.GIT_DIR}"')
    os.makedirs(
        os.path.join(
            constants.GIT_DIR,
            constants.OBJECTS_DIR),
        exist_ok=True)
    os.makedirs(
        os.path.join(
            constants.GIT_DIR,
            constants.REFS_DIR),
        exist_ok=True)

    head_path = os.path.join(constants.GIT_DIR, constants.HEAD_FILE)
    with open(head_path, "w") as f:
        f.write(constants.DEFAULT_REF + "\n")
    if not os.path.exists(head_path):
        return None

    print(
        f"Инициализирован пустой pygit репозиторий в директории {
            constants.GIT_DIR}\n")


@command("rm")
def rm(path: str) -> None:
    """
    Удаляет файл или директорию с диска и индекса.

    Args:
        path (str): Путь к удаляемому файлу или директории.

    Returns:
        None

    Raises:
        FileNotFoundError: Если путь не существует.
    """
    if not os.path.exists(path):
        raise FileNotFoundError
    # Удаление с диска
    if os.path.isfile(path):
        os.remove(path)
        print(f'Удален файл {path}')
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
        print(f'Удалена директория {path}')
    # Удаление с индекса
    entries = index.read_index()
    new_entries = []
    for p, sha, mode in entries:
        # Переписываем индекс с проверкой на отсутствие директории
        if path not in p:
            new_entries.append((p, sha, mode))
    index.write_index(new_entries)


@command("add")
def add(path: str) -> None:
    """
    Добавляет файл или директорию в индекс (staging),
    Для директорий - рекурсивно добавляет все файлы внутри
    Для файлов - читает содержимое,
    создает объект Blob и сохраняет его, затем обновляет запись в индексе.

    Args:
        path (str): Путь к файлу, который нужно добавить

    Returns:
        None
    """
    if not os.path.exists(path):
        raise FileNotFoundError
    if os.path.isfile(path):
        with open(path, "rb") as f:
            data = f.read()
        blob = objects.Blob(data)
        sha = objects.hash_object(blob.serialize(), "blob")
        index_path = os.path.relpath(path).replace("\\", "/")
        index.update_index(index_path, sha, constants.MODE_FILE)
        print(f'Добавили файл {path} в индекс с SHA-1 {sha}')
    elif os.path.isdir(path):
        for root, dirs, files in os.walk(path):
            for file in files:
                # Получаем полный путь
                path = os.path.join(root, file)
                with open(path, "rb") as f:
                    data = f.read()
                blob = objects.Blob(data)
                sha = objects.hash_object(blob.serialize(), "blob")
                index.update_index(path, sha, constants.MODE_FILE)
                print(f'Добавлен файл {path} в индекс с SHA-1 {sha}')
            print(f'Добавлена директория {root}')


def _build_tree(tree: Dict[str, Any]) -> str:
    """
    Рекурсивная функция, создает Git-обьекты из дочерних директорий
    и файлов Tree.

    Args:
        tree (dict): Словарь со структурой:
        {'папка': {'файл': (sha, mode), 'подпапка': {...}}}

    Returns:
        str: Словарь с Git-объектами
    """
    tree_entries: List[Tuple[str, str, str]] = []
    for name, item in tree.items():
        if isinstance(item, dict):
            sha = _build_tree(item)
            tree_entries.append((constants.MODE_DIR, name, sha))
        else:
            sha, mode = item
            tree_entries.append((mode, name, sha))

    tree_object = objects.Tree(tree_entries)
    return objects.hash_object(tree_object.serialize(), "tree")


@command("write-tree")
def write_tree() -> str:
    """
    Создает дерево объектов (Tree) на основе текущего индекса.

    Преобразует плоский список файлов из индекса в иерархическую структуру
    деревьев, сохраняет их и возвращает хеш корневого дерева.

    Returns:
        str: SHA-1 хеш корневого объекта Tree
    """
    entries = index.read_index()
    if not entries:
        print("Индекс пуст, нечего коммитить")
        return ""

    # {'папка': {'файл': (sha, mode), 'подпапка': {...}}}
    root_tree: Dict[str, Any] = {}
    for path, sha, mode in entries:
        parts = path.split("/")
        current = root_tree
        for part in parts[:-1]:
            if part not in current:
                current[part] = {}
            current = current[part]

        filename = parts[-1]
        current[filename] = (sha, mode)

    root_sha = _build_tree(root_tree)
    index.write_index([])
    print(f'Создано дерево {root_sha}\n')
    return root_sha


def get_head_sha() -> str | None:
    """
    Получает хеш последнего коммита текущей ветки

    Считывает файл HEAD, определяет текущую ветку и читает хеш.

    Returns:
        str | None: Хеш коммита или None, если история пуста
    """
    head_path = os.path.join(constants.GIT_DIR, constants.HEAD_FILE)
    if not os.path.exists(head_path):
        raise FileNotFoundError

    with open(head_path, "r") as f:
        ref_link = f.read().strip()

    if ref_link.startswith("ref: "):
        ref_path = os.path.join(constants.GIT_DIR, ref_link.split(" ")[1])
        if os.path.exists(ref_path):
            with open(ref_path, "r") as f:
                return f.read().strip()

    return None


def update_ref(sha: str) -> None:
    """
    Обновляет ссылку текущей ветки на новый коммит.

    Args:
        sha (str): хеш нового коммита

    Returns:
        None
    """
    head_path = os.path.join(constants.GIT_DIR, constants.HEAD_FILE)
    with open(head_path, "r") as f:
        ref_link = f.read().strip()

    if ref_link.startswith("ref: "):
        ref_path = os.path.join(constants.GIT_DIR, ref_link.split(" ")[1])
        os.makedirs(os.path.dirname(ref_path), exist_ok=True)

        with open(ref_path, "w") as f:
            f.write(sha)


@command("read-object")
def read_object(sha: str) -> None:
    """
    Выводит тип обьекта и его содержимое
    Args:
        sha (str): Хеш объекта
    Returns:
        None
    """
    print(objects.read_object(sha))


@command("commit")
def commit(message: str, author: str = "User") -> None:
    """
    Создает новый коммит, фиксируя текущее состояние индекса.

    1. Создает дерево с помощью write_tree.
    2. Получает родительский коммит (HEAD).
    3. Создает объект Commit и сохраняет его.
    4. Обновляет указатель ветки (HEAD) на новый коммит.

    Args:
        message (str | List[str]): Сообщение коммита.
        author (str): Автор коммита.

    Returns:
        None
    """
    if isinstance(message, list):
        message = " ".join(message)
    tree_sha = write_tree()
    if not tree_sha:
        return

    parent_sha = get_head_sha() or ""
    commit_object = objects.Commit(tree_sha, parent_sha, author, message)
    commit_sha = objects.hash_object(commit_object.serialize(), "commit")

    update_ref(commit_sha)
    print(f"Создан коммит {commit_sha}\n")
    print(f'Сообщение: {message}')


class CommitIterator:
    """
    Итератор для обхода истории коммитов от текущего к родительским.

    Args:
        sha (str): Хеш начального коммита (обычно HEAD).
    """

    def __init__(self, sha: str) -> None:
        self.current_sha = sha

    def __iter__(self) -> 'CommitIterator':
        return self

    def __next__(self) -> objects.Commit:
        """
        Возвращает следующий коммит в истории и переключает указатель
        на родителя.

        Returns:
            objects.Commit: Текущий коммит.

        Raises:
            StopIteration: Если достигнут конец истории (нет родителя).
        """
        if not self.current_sha:
            raise StopIteration

        try:
            obj_type, data = objects.read_object(self.current_sha)
        except FileNotFoundError:
            raise StopIteration

        if obj_type != "commit":
            raise ValueError

        commit_obj = objects.Commit()
        commit_obj.deserialize(data)

        commit_obj.sha = self.current_sha
        self.current_sha = commit_obj.parent_sha

        return commit_obj


@command("log")
def log() -> None:
    """
    Выводит историю коммитов текущей ветки

    Использует CommitIterator для прохода по цепочке родительских коммитов.

    Returns:
        None
    """
    head_sha = get_head_sha()
    if not head_sha:
        print("История пуста")
        return

    iterator = CommitIterator(head_sha)
    for commit_obj in iterator:
        print(f'Коммит {commit_obj.sha}')
        print(f'Автор {commit_obj.author}')
        print(f'\n {commit_obj.message}')


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Гайд: python pygit_commands.py <command> [args] ')
        print(f'Доступные команды: {", ".join(COMMANDS.keys())}')
        sys.exit(1)

    cmd = sys.argv[1]
    args = sys.argv[2:]
    if cmd in COMMANDS:
        func = COMMANDS[cmd]
        try:
            if cmd == "commit" and len(args) >= 2 and args[0] == "-m":
                func(args[1])
            elif cmd == "commit":
                print("Гайд: commit -m 'message'")
            else:
                func(*args)
        except TypeError as e:
            print(f'Неверные аргументы {cmd}: {e}')
            print(f'Args: {args}')
    else:
        print(f'Неизвестная команда: {cmd}')
