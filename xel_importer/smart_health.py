"""Pure interpretation of bounded smartctl JSON, NOT an acquisition adapter.

No source path, executor, live health endpoint, persisted health, or privilege.
"reported-pass" means only an explicit successful SMART health report, not
that the medium is safe to read. A caller must separately prove provenance,
lease, exact attachment, authorization, and command safety before use.
"""
import json

MAX_REPORT=65536


def _unique_pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError("Duplicate JSON field")
        result[key]=value
    return result


def _invalid_constant(value):
    raise ValueError("Nonstandard JSON constant")


def interpret_smart_json(data,returncode):
    """Unknown on incomplete, inconsistent or failed diagnostics.

    smartctl exit status is an eight-bit mask; low three bits are command,
    access/power or transport errors. High five bits are reported warnings.
    See Debian Bookworm smartctl(8), EXIT STATUS.
    """
    if type(data) is not bytes or len(data)>MAX_REPORT or type(returncode) is not int or not 0<=returncode<=255:
        return "unknown"
    try:
        row=json.loads(data.decode("utf-8"),object_pairs_hook=_unique_pairs,parse_constant=_invalid_constant)
        version=row["json_format_version"]
        if (type(version) is not list or len(version)!=2 or
            any(type(n) is not int or n<0 for n in version) or version[0]!=1):
            return "unknown"
        code=row["smartctl"]["exit_status"]
        if type(code) is not int or code!=returncode or code&7:return "unknown"
        if "messages" in row["smartctl"]:
            messages=row["smartctl"]["messages"]
            if type(messages) is not list or any(type(m) is not dict or m.get("severity")!="info" for m in messages):
                return "unknown"
        if "smart_support" in row:
            support=row["smart_support"]
            if type(support) is not dict:return "unknown"
            if any(k in support and support[k] is not True for k in ("available","enabled")):
                return "unknown"
        passed=row["smart_status"]["passed"]
        if type(passed) is not bool or passed==bool(code&8):return "unknown"
        if code&248:return "alert"
        return "reported-pass" if passed else "unknown"
    except (UnicodeError,ValueError,TypeError,KeyError,AttributeError,RecursionError):
        return "unknown"


def image_first(report,*,irreplaceable):
    """Advisory only; this function never starts an acquisition or retries."""
    return irreplaceable is not False or report!="reported-pass"


def unavailable_health():
    """No executable or device access is exposed by the metadata adapter."""
    return {"status":"unknown","available":False,"image_first":image_first("unknown",irreplaceable=True)}
