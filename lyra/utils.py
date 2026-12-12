"""工具函数模块。"""

import hashlib
import logging
import re
import shutil
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import quote

import requests
from packaging.version import Version
from tqdm import tqdm

logger = logging.getLogger(__name__)


def setup_logging(verbose: bool = False):
    """配置日志系统"""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def download_file(
    url: str, dest: Path, quiet: bool = False, expected_sha256: str | None = None,
    force: bool = False,
    expected_size: int | None = None,
    *,
    session: requests.Session | None = None,
) -> Path:
    """下载文件到指定路径。"""
    expected_sha256 = (
        expected_sha256.removeprefix("sha256:").lower() if expected_sha256 else None
    )
    if expected_sha256 and (
        len(expected_sha256) != 64
        or any(char not in "0123456789abcdef" for char in expected_sha256)
    ):
        raise ValueError("expected_sha256 必须是 64 位十六进制字符串")

    if not force and dest.exists() and (
        not expected_sha256 or file_sha256(dest) == expected_sha256
    ):
        logger.debug(f"文件已存在，跳过下载: {dest}")
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)

    logger.info(f"下载: {url}")
    partial = dest.with_name(f"{dest.name}.part")
    get = session.get if session is not None else requests.get
    try:
        with get(url, stream=True, timeout=60) as response:
            response.raise_for_status()
            total_size = int(response.headers.get("content-length", 0))
            with (
                partial.open("wb") as stream,
                tqdm(
                    total=total_size, unit="B", unit_scale=True, desc=dest.name,
                    disable=quiet or total_size == 0,
                ) as progress,
            ):
                for chunk in response.iter_content(chunk_size=8192):
                    stream.write(chunk)
                    progress.update(len(chunk))

        if expected_sha256:
            actual = file_sha256(partial)
            if actual != expected_sha256:
                raise ValueError(
                    f"{dest.name} SHA-256 校验失败: expected={expected_sha256}, actual={actual}"
                )
        if expected_size is not None and partial.stat().st_size != expected_size:
            raise ValueError(f"{dest.name} 附件大小不符")
        partial.replace(dest)
    finally:
        partial.unlink(missing_ok=True)

    return dest


def extract_zip(zip_path: Path, dest_dir: Path) -> Path:
    """解压ZIP文件。"""
    logger.info(f"解压ZIP: {zip_path} -> {dest_dir}")
    dest_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest_dir)

    return dest_dir


def create_zip(source_dir: Path, dest_path: Path) -> Path:
    """创建ZIP压缩包。"""
    logger.info(f"创建ZIP: {source_dir} -> {dest_path}")
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(dest_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in source_dir.rglob("*"):
            if file_path.is_file():
                arc_name = file_path.relative_to(source_dir)
                zf.write(file_path, arc_name)

    return dest_path


def merge_image_tree(source: Path, destination: Path) -> None:
    """合并图片目录，按不区分大小写的名称匹配已有资源。"""
    entries = sorted(source.iterdir())
    destination.mkdir(parents=True, exist_ok=True)
    existing = {entry.name.lower(): entry for entry in destination.iterdir()}
    for entry in entries:
        key = entry.name.lower()
        previous = existing.get(key)
        target = destination / entry.name
        if entry.is_dir():
            if previous is not None:
                if previous.is_dir():
                    target = previous
                else:
                    previous.unlink()
            merge_image_tree(entry, target)
        else:
            if previous is not None:
                if previous.is_dir():
                    shutil.rmtree(previous)
                elif previous.name != entry.name:
                    previous.unlink()
            shutil.copy2(entry, target)
        existing[key] = target


def extract_tar_gz(tar_path: Path, dest_dir: Path, strip_components: int = 0) -> Path:
    """解压tar.gz文件。"""
    logger.info(f"解压tar.gz: {tar_path} -> {dest_dir}")
    dest_dir.mkdir(parents=True, exist_ok=True)

    with tarfile.open(tar_path, "r:gz") as tf:
        for member in tf.getmembers():
            name = _safe_tar_name(member.name, strip_components)
            if name is None:
                continue
            if member.issym() or member.islnk():
                raise ValueError(f"不允许 TAR 链接成员: {member.name}")
            tf.extract(member.replace(name=name), dest_dir, filter="data")

    return dest_dir


def _safe_tar_name(name: str, strip_components: int) -> str | None:
    """校验并裁剪 TAR 内部路径。"""
    if "\\" in name:
        raise ValueError(f"不安全的 TAR 路径: {name}")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"不安全的 TAR 路径: {name}")
    parts = path.parts[strip_components:]
    return str(PurePosixPath(*parts)) if parts else None


def safe_remove(path: Path) -> bool:
    """安全删除文件或目录。"""
    try:
        if path.exists():
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            return True
    except Exception as e:
        logger.warning(f"删除失败 {path}: {e}")
    return False


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def get_github_release(repo: str, tag: str = "latest", *, timeout: int = 30) -> dict:
    endpoint = "latest" if tag == "latest" else f"tags/{quote(tag, safe='')}"
    url = f"https://api.github.com/repos/{repo}/releases/{endpoint}"
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


@dataclass
class GitHubReleaseAsset:
    url: str
    name: str
    version: str


def get_github_release_asset(
    repo: str, asset_pattern: str, tag: str = "latest"
) -> GitHubReleaseAsset | None:
    try:
        release = get_github_release(repo, tag, timeout=10)
        candidates = (
            GitHubReleaseAsset(
                asset["browser_download_url"], asset["name"],
                _extract_version_from_filename(asset["name"]),
            )
            for asset in release.get("assets", [])
            if asset_pattern in asset.get("name", "") and asset.get("browser_download_url")
        )
        return max(
            candidates,
            key=lambda asset: Version("0" if asset.version == "unknown" else asset.version),
            default=None,
        )
    except (requests.RequestException, ValueError) as error:
        logger.warning("获取 %s 的附件失败: %s", repo, error)
        return None


def _extract_version_from_filename(filename: str) -> str:
    """从文件名提取版本号。"""
    match = re.search(r"[_-](v?\d+\.\d+\.\d+[^.]*)\.zip", filename, re.IGNORECASE)
    return match.group(1) if match else "unknown"
