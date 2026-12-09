"""The pipeline runs in worker threads (api.deps), so concurrent checks must not corrupt or crash Z3."""

from __future__ import annotations

import subprocess
import sys
import textwrap

from tests.conftest import REPO_ROOT

_SCRIPT = textwrap.dedent(
    """
    import logging, sys, threading
    sys.path[:0] = [sys.argv[1] + "/Backend", sys.argv[1]]
    logging.disable(logging.CRITICAL)
    from forensics.config import Settings
    from forensics.pipeline import AuditPipeline

    pipeline = AuditPipeline(Settings(_env_file=None, trustagent_llm_extraction=False, gemini_api_key=""))
    texts = [
        "Hợp đồng trị giá 500 triệu, phạt vi phạm 60 triệu",
        "Phát hành trái phiếu riêng lẻ 100 tỷ, chưa kiểm toán BCTC",
        "Hệ thống xử lý vân tay nhân viên, chưa mã hóa, không phân quyền",
        "Công ty chậm nộp thuế 10 ngày",
    ]
    expected = [pipeline.run(t).is_compliant for t in texts]
    errors = []

    def worker():
        for _ in range(25):
            for text, want in zip(texts, expected):
                try:
                    if pipeline.run(text).is_compliant != want:
                        errors.append("mismatch")
                except Exception as exc:
                    errors.append(type(exc).__name__)

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print("errors", len(errors), sorted(set(errors)))
    sys.exit(1 if errors else 0)
    """
)


def test_concurrent_pipeline_runs_do_not_crash_or_disagree():
    proc = subprocess.run([sys.executable, "-c", _SCRIPT, str(REPO_ROOT)], capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, (proc.returncode, proc.stdout[-500:], proc.stderr[-500:])
