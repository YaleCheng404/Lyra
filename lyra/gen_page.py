"""Markdown 下载页面生成模块。"""

import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .combo import CombinationCalculator, ModCombination
from .config_loader import load_build_config
from .version import LyraVersion, VersionInfo, VersionRegistry, package_filename


def _github_repo_from_env() -> tuple[str, str]:
    """从 GitHub Actions 环境变量读取当前仓库。"""
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    owner, sep, repo = repository.partition("/")
    if sep:
        return owner, repo
    return "", ""


@dataclass
class DownloadPageConfig:
    """下载页面配置"""

    version: str
    github_owner: str = ""
    github_repo: str = ""
    include_zip: bool = True
    include_apk: bool = True
    mirror_base: str = "https://ghfast.top/https://github.com"
    versions_file: Path | None = None
    version_info: list[VersionInfo] = field(default_factory=list)
    package_version: LyraVersion = field(init=False)

    def __post_init__(self):
        env_owner, env_repo = _github_repo_from_env()
        self.github_owner = self.github_owner or env_owner
        self.github_repo = self.github_repo or env_repo
        if not self.github_owner or not self.github_repo:
            try:
                build_config = load_build_config()
            except Exception:
                pass
            else:
                self.github_owner = self.github_owner or build_config.github_owner
                self.github_repo = self.github_repo or build_config.github_repo

        if not self.github_owner or not self.github_repo:
            raise ValueError(
                "无法确定 GitHub 仓库，请传入 github_owner/github_repo 或设置 GITHUB_REPOSITORY"
            )

        self.package_version = LyraVersion.from_tag(self.version)
        if self.versions_file and not self.version_info:
            self.version_info = list(VersionRegistry.load(self.versions_file))

    @property
    def release_path(self) -> str:
        return f"/{self.github_owner}/{self.github_repo}/releases/download/{self.version}"

    def get_download_url(self, filename: str) -> str:
        return f"https://github.com{self.release_path}/{filename}"

    def get_mirror_url(self, filename: str) -> str:
        return f"{self.mirror_base}{self.release_path}/{filename}"

    def get_filename(self, mod_code: int, ext: str) -> str:
        return package_filename(self.package_version, mod_code, ext)


class DownloadPageGenerator:
    """下载页面生成器"""

    def __init__(
        self,
        config: DownloadPageConfig,
        config_dir: Path | None = None,
    ):
        self.config = config
        self.calculator = CombinationCalculator(config_dir)

    def _generate_row(
        self,
        combination: ModCombination,
        package_types: list[str],
    ) -> list[str]:
        display_name = combination.display_name

        if combination.is_recommended:
            display_name = f"***{display_name}(推荐)***"

        row = [display_name]

        for package_type in package_types:
            filename = self.config.get_filename(combination.code, package_type)
            github_url = self.config.get_download_url(filename)
            mirror_url = self.config.get_mirror_url(filename)
            row.append(f"[Github下载]({github_url}) / [备链]({mirror_url})")

        return row

    def generate_table(self, combinations: list[ModCombination]) -> str:
        """生成 Markdown 下载表格。"""
        package_types = [
            kind for kind, enabled in (
                ("zip", self.config.include_zip), ("apk", self.config.include_apk)
            ) if enabled
        ]
        headers = ["版本选择", *(kind.upper() for kind in package_types)]
        rows = [headers, ["---"] * len(headers)]
        rows.extend(self._generate_row(combination, package_types) for combination in combinations)
        return "\n".join("|" + "|".join(row) + "|" for row in rows)

    def generate(self) -> str:
        """生成下载表格、组合说明与资源版本记录。"""
        combinations = sorted(
            self.calculator.calculate(),
            key=lambda combo: (
                not combo.is_recommended,
                combo.display_name != "基础",
                combo.code,
            ),
        )
        current_time = datetime.now(UTC).isoformat(timespec="seconds")
        lines = [
            "+++",
            f"title = '{self.config.version}'",
            f"date = {current_time}",
            f"slug = 'downloads/{self.config.version}'",
            "+++",
            "",
            "升级前请导出并备份存档。",
            "",
            '选择版本前请阅读 [版本说明]({{< ref "docs" >}})，使用问题见 [疑难解答]({{< ref "troubleshoot" >}})。',
            "",
            "发布文件包含完整游戏和 Mod，不能作为旁加载包导入。汉化、作弊和 CSD 已内置，可在 ModLoader 中启用或禁用。",
            "",
            "## 下载",
            "",
            "基础版包含汉化、作弊和 CSD，其他组合添加对应美化、特写或模型。",
            "",
            self.generate_table(combinations),
        ]
        if self.config.version_info:
            lines.extend(self._generate_version_table())
        lines.extend(
            [
                "",
                "<details>",
                "<summary>组合对照</summary>",
                "",
                "```",
                self.calculator.to_string(),
                "```",
                "",
                "</details>",
            ]
        )
        return "\n".join(lines)

    def _generate_version_table(self) -> list[str]:
        """生成版本信息表格"""
        lines = [
            "",
            "",
            "<details>",
            "",
            "<summary>资源版本信息</summary>",
            "",
            "| 资源 | 版本 | 来源 |",
            "|------|------|------|",
        ]

        for v in self.config.version_info:
            source = v.source or "-"
            if "github.com" in source or "/" in source:
                if "gitgud.io" in source:
                    source_link = f"[{source}](https://{source})"
                elif "/" in source and "http" not in source:
                    source_link = f"[{source}](https://github.com/{source})"
                else:
                    source_link = source
            else:
                source_link = source

            lines.append(f"| {v.name} | `{v.version}` | {source_link} |")

        lines.extend(
            [
                "",
                "</details>",
            ]
        )

        return lines
