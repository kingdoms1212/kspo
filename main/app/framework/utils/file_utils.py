"""파일 식별과 원자적 저장."""
import hashlib
import json
import os
from pathlib import Path

PART_SUFFIX = '.part'


class FileUtils:
    @staticmethod
    def sha256(path):
        with open(path, 'rb') as source:
            return hashlib.file_digest(source, 'sha256').hexdigest()

    @staticmethod
    def signature(path):
        """파일 교체를 나노초 수정시각과 크기로 식별한다."""
        stat = Path(path).stat()
        return stat.st_mtime_ns, stat.st_size

    @staticmethod
    def part_path(path):
        """완성 전 내용을 쓰는 준비본 경로."""
        path = Path(path)
        return path.with_suffix(path.suffix + PART_SUFFIX)

    @staticmethod
    def read_json(path):
        with Path(path).open('r', encoding='utf-8') as source:
            return json.load(source)

    @staticmethod
    def write_json_atomic(path, value):
        """다른 프로세스가 쓰다 만 JSON을 읽지 않도록 준비본을 완성한 뒤 교체한다."""
        part = FileUtils.part_path(path)
        with part.open('w', encoding='utf-8', newline='\n') as output:
            json.dump(value, output, ensure_ascii=False, indent=2)
            output.write('\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(part, path)
