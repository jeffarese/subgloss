import pytest

from subgloss.config import load


@pytest.fixture
def cfg(tmp_path):
    """Defaults, with data in a temp folder and no model."""
    return load(environ={"SUBGLOSS_DATA_DIR": str(tmp_path / "data"), "SUBGLOSS_LLM__PROVIDER": "none"})


SAMPLE_SRT = """1
00:00:01,000 --> 00:00:02,500
Make fast the line, lads!

2
00:00:03,000 --> 00:00:04,000
The storm bodes ill for us.

3
00:00:05,000 --> 00:00:06,000
Mark my words, it bodes ill.

4
00:30:00,000 --> 00:30:02,000
Aye, it still bodes ill.

5
00:30:03,000 --> 00:30:05,000
All that's left is to wait.
"""


@pytest.fixture
def sample_srt(tmp_path):
    p = tmp_path / "Storm (2026).en.srt"
    p.write_text(SAMPLE_SRT)
    return p
