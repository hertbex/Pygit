import os

# Основные директории и файлы репозитория,
# значения по умолчанию, права доступа и кодировка
GIT_DIR: str = ".pygit"
OBJECTS_DIR: str = "objects"
REFS_DIR: str = os.path.join("refs", "heads")
HEAD_FILE: str = "HEAD"
INDEX_FILE: str = "index"
DEFAULT_REF: str = "ref: refs/heads/main"
MODE_FILE: str = "100644"
MODE_DIR: str = "040000"
SHA_SEPARATOR: int = 2
SHA_LEN: int = 20
ENCODING: str = "utf-8"
