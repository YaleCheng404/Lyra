"""上游汉化版本检查模块。"""

import re
from datetime import datetime, timedelta, timezone

from requests import HTTPError

from .utils import get_github_release
from .version import LyraVersion

# 上游 tag 格式: v{game}-chs-{chs}，例如 v0.5.10.12-chs-1.0.8a
_ORIGIN_TAG_RE = re.compile(
    r"v(?P<game>\d+(?:\.\d+){3})-chs-(?P<chs>\d+(?:\.\d+){2}[0-9A-Za-z]*)"
)


def check_chs_update(source_repo: str, github_owner: str, github_repo: str) -> dict:
    origin_tag = get_github_release(source_repo).get("tag_name", "")

    # 解析并限制版本号，避免外部 tag 成为工作流脚本内容。
    match = _ORIGIN_TAG_RE.fullmatch(origin_tag)
    if not match:
        raise ValueError(f"无法解析汉化仓库版本: {origin_tag}")
    game_ver, chs_ver = match["game"], match["chs"]

    try:
        lyra_tag = get_github_release(f"{github_owner}/{github_repo}")["tag_name"]
    except HTTPError as error:
        # Other failures cannot establish whether this would be the first release.
        if error.response is None or error.response.status_code != 404:
            raise
        lyra_tag, lyra_game_ver, lyra_chs_ver = "", "", ""
    else:
        current = LyraVersion.from_tag(lyra_tag)
        lyra_game_ver, lyra_chs_ver = current.dol_ver, current.chs_ver

    date = datetime.now(timezone(timedelta(hours=8))).strftime("%m%d")

    return {
        "need_update": (game_ver, chs_ver) != (lyra_game_ver, lyra_chs_ver),
        "origin_tag": origin_tag,
        "game_ver": game_ver,
        "chs_ver": chs_ver,
        "lyra_tag": lyra_tag,
        "lyra_game_ver": lyra_game_ver,
        "lyra_chs_ver": lyra_chs_ver,
        "new_tag": LyraVersion(game_ver, chs_ver, date).tag,
    }
