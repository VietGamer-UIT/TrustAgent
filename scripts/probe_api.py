"""Probe a running TrustAgent API and write a JSON report.

Usage: python probe.py <base_url> <out_json> [api_key]
"""

import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")
OUT = sys.argv[2]
KEY = sys.argv[3] if len(sys.argv) > 3 else None

SENTENCES = [
    "Hợp đồng cung cấp dịch vụ phần mềm trị giá 500 triệu VNĐ. Điều khoản phạt vi phạm được ghi là 60 triệu VNĐ.",
    "Hệ thống AI xử lý dữ liệu vân tay của 2000 nhân viên, dữ liệu chưa được mã hóa.",
    "Hệ thống xử lý dữ liệu vân tay nhân viên, đã mã hóa AES-256, đã thiết lập phân quyền truy cập và có sự đồng ý của nhân viên.",
    "Công ty phát hành trái phiếu doanh nghiệp, chưa công bố thông tin sau 5 ngày.",
    "Công ty chậm nộp thuế 10 ngày.",
    "Công ty muốn mở rộng sang Hàn Quốc.",
]


def call(method, path, body=None, headers=None, raw=None, content_type="application/json"):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = {"Content-Type": content_type} if data is not None else {}
    h.update(headers or {})
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode("utf-8", "replace")
            status = r.status
            resp_headers = dict(r.headers)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        status = e.code
        resp_headers = dict(e.headers)
    except Exception as e:  # connection errors
        return {"status": None, "error": type(e).__name__}
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = text[:300]
    return {
        "status": status,
        "body": parsed,
        "headers": {
            k: v
            for k, v in resp_headers.items()
            if k.lower()
            in {
                "access-control-allow-origin",
                "x-content-type-options",
                "x-frame-options",
                "referrer-policy",
                "x-request-id",
            }
        },
    }


def multipart(filename, content, ctype):
    boundary = "----probeboundary"
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode()
        + content
        + f"\r\n--{boundary}--\r\n".encode()
    )
    return body, f"multipart/form-data; boundary={boundary}"


auth = {"X-API-Key": KEY} if KEY else {}
report = {"base": BASE, "audit": [], "probes": {}}
for s in SENTENCES:
    r = call("POST", "/api/v1/audit", {"description": s}, auth)
    b = r.get("body") if isinstance(r.get("body"), dict) else {}
    report["audit"].append(
        {
            "input": s,
            "status": r.get("status"),
            "scenario": b.get("scenario"),
            "z3_status": b.get("z3_status"),
            "is_compliant": b.get("is_compliant"),
            "verdict": b.get("verdict"),
            "violations": [v.get("rule") for v in b.get("violations", [])]
            if isinstance(b.get("violations"), list)
            else None,
            "extraction_mode": b.get("extraction_mode"),
        }
    )

P = report["probes"]
P["health"] = call("GET", "/health")
P["audit_no_key"] = {"status": call("POST", "/api/v1/audit", {"description": SENTENCES[4]})["status"]}
P["audit_wrong_key"] = {
    "status": call("POST", "/api/v1/audit", {"description": SENTENCES[4]}, {"X-API-Key": "wrong"})["status"]
}
P["forensics_verify_no_key"] = {
    "status": call("POST", "/api/v1/forensics/verify", {"user_input": SENTENCES[1]})["status"]
}
lst = call("GET", "/api/v1/forensics/audit")
P["audit_log_list_no_key"] = {
    "status": lst["status"],
    "contains_raw_input": any(s[:30] in json.dumps(lst.get("body"), ensure_ascii=False) for s in SENTENCES),
}
P["tra_cuu_luat_no_key"] = {
    "status": call("POST", "/api/v1/tra-cuu-luat", {"query": "thời hạn thông báo sự cố"})["status"]
}
P["chung_tu_server_path"] = {
    "status": call(
        "POST", "/api/v1/kiem-tra/chung-tu", {"ma_phien": "probe", "duong_dan_chung_tu": ["../../etc/hosts"]}
    )["status"]
}
body, ct = multipart("../../evil.txt", b"hello", "text/plain")
P["upload_traversal_name"] = {
    "status": call("POST", "/api/v1/kiem-tra/upload?ma_phien=..%2F..%2Fx", raw=body, content_type=ct)["status"]
}
body, ct = multipart("big.pdf", b"0" * (6 * 1024 * 1024), "application/pdf")
P["upload_6mb"] = {"status": call("POST", "/api/v1/kiem-tra/upload", raw=body, content_type=ct)["status"]}
P["cors_evil_origin"] = call("GET", "/health", headers={"Origin": "https://evil.example"})["headers"]
big = call("POST", "/api/v1/audit", raw=b'{"description": "' + b"a" * (2 * 1024 * 1024) + b'"}', headers=auth)
P["audit_2mb_body"] = {"status": big["status"]}
P["docs"] = {"status": call("GET", "/docs")["status"]}
P["openapi"] = {"status": call("GET", "/openapi.json")["status"]}
bad = call("POST", "/api/v1/audit", raw=b"{not json", headers=auth)
P["malformed_json"] = {"status": bad["status"]}

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print(
    json.dumps(
        {
            "audit": [(a["status"], a["scenario"], a["z3_status"], a["is_compliant"]) for a in report["audit"]],
            "probes": {k: v.get("status") for k, v in P.items() if isinstance(v, dict)},
        },
        ensure_ascii=False,
    )
)
